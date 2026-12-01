package messaging

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/twmb/franz-go/pkg/kgo"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/trace"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/platform"
)

var tracer = otel.Tracer("github.com/mohammedusamakazi/northwind/inventory/messaging")

// Enqueue stages an event in the caller's transaction (transactional outbox).
// The current trace context is stored with it so the trace continues after Kafka.
func Enqueue(ctx context.Context, tx pgx.Tx, topic, key string, event Envelope) error {
	payload, err := json.Marshal(event)
	if err != nil {
		return err
	}
	carrier := headerCarrier{}
	otel.GetTextMapPropagator().Inject(ctx, carrier)
	traceHeaders, err := json.Marshal(carrier)
	if err != nil {
		return err
	}
	_, err = tx.Exec(ctx, `
		INSERT INTO outbox (event_id, topic, message_key, event_type, payload, trace_headers)
		VALUES ($1, $2, $3, $4, $5, $6)`,
		event.EventID, topic, key, event.EventType, string(payload), string(traceHeaders))
	return err
}

// Relay publishes unpublished outbox rows to Kafka, oldest first. Rows are
// claimed with FOR UPDATE SKIP LOCKED, so several replicas can run it safely.
type Relay struct {
	Pool    *pgxpool.Pool
	Client  *kgo.Client
	Service string
}

// Run loops until ctx is cancelled.
func (r *Relay) Run(ctx context.Context) {
	for ctx.Err() == nil {
		sent, err := r.publishBatch(ctx)
		if err != nil && ctx.Err() == nil {
			slog.Error("outbox relay pass failed", "err", err)
		}
		r.reportBacklog(ctx)
		if sent == 0 || err != nil {
			select {
			case <-ctx.Done():
			case <-time.After(500 * time.Millisecond):
			}
		}
	}
}

type outboxRow struct {
	id           int64
	topic        string
	key          string
	eventType    string
	payload      []byte
	traceHeaders map[string]string
}

func (r *Relay) publishBatch(ctx context.Context) (int, error) {
	sent := 0
	err := pgx.BeginFunc(ctx, r.Pool, func(tx pgx.Tx) error {
		rows, err := tx.Query(ctx, `
			SELECT id, topic, message_key, event_type, payload, trace_headers
			FROM outbox WHERE published_at IS NULL
			ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED`)
		if err != nil {
			return err
		}
		var batch []outboxRow
		for rows.Next() {
			var row outboxRow
			if err := rows.Scan(&row.id, &row.topic, &row.key, &row.eventType, &row.payload, &row.traceHeaders); err != nil {
				return err
			}
			batch = append(batch, row)
		}
		if err := rows.Err(); err != nil {
			return err
		}
		if len(batch) == 0 {
			return nil
		}

		records := make([]*kgo.Record, 0, len(batch))
		spans := make([]trace.Span, 0, len(batch))
		ids := make([]int64, 0, len(batch))
		for _, row := range batch {
			parent := otel.GetTextMapPropagator().Extract(ctx, headerCarrier(row.traceHeaders))
			spanCtx, span := tracer.Start(parent, "publish "+row.eventType,
				trace.WithSpanKind(trace.SpanKindProducer),
				trace.WithAttributes(
					attribute.String("messaging.destination.name", row.topic),
					attribute.String("order.id", row.key),
				))
			carrier := headerCarrier{}
			otel.GetTextMapPropagator().Inject(spanCtx, carrier)
			record := &kgo.Record{Topic: row.topic, Key: []byte(row.key), Value: row.payload}
			for k, v := range carrier {
				record.Headers = append(record.Headers, kgo.RecordHeader{Key: k, Value: []byte(v)})
			}
			records = append(records, record)
			ids = append(ids, row.id)
			spans = append(spans, span)
		}
		produceErr := r.Client.ProduceSync(ctx, records...).FirstErr()
		for _, span := range spans {
			if produceErr != nil {
				span.RecordError(produceErr)
			}
			span.End()
		}
		if produceErr != nil {
			return fmt.Errorf("produce: %w", produceErr)
		}
		if _, err := tx.Exec(ctx, `UPDATE outbox SET published_at = now() WHERE id = ANY($1)`, ids); err != nil {
			return err
		}
		sent = len(batch)
		return nil
	})
	return sent, err
}

func (r *Relay) reportBacklog(ctx context.Context) {
	var pending int64
	if err := r.Pool.QueryRow(ctx, `SELECT count(*) FROM outbox WHERE published_at IS NULL`).Scan(&pending); err == nil {
		platform.OutboxPending.WithLabelValues(r.Service).Set(float64(pending))
	}
}
