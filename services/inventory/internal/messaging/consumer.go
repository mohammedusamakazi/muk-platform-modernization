package messaging

import (
	"context"
	"encoding/json"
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

// Handler processes one event inside the consumer's transaction. Any events it
// enqueues are committed atomically with its state changes.
type Handler func(ctx context.Context, tx pgx.Tx, event Envelope) error

// Consumer reads one consumer group and handles each event exactly once:
// the event_id is recorded in processed_events in the same transaction as the
// handler, and offsets are committed only after that transaction commits.
type Consumer struct {
	Pool     *pgxpool.Pool
	Client   *kgo.Client // created with kgo.ConsumerGroup, kgo.ConsumeTopics and kgo.DisableAutoCommit
	Handlers map[string]Handler
	Service  string
}

// Run polls until ctx is cancelled. A failing record is retried in place with
// backoff, which preserves per-order ordering on its partition.
func (c *Consumer) Run(ctx context.Context) {
	for ctx.Err() == nil {
		fetches := c.Client.PollFetches(ctx)
		if fetches.IsClientClosed() || ctx.Err() != nil {
			return
		}
		fetches.EachError(func(topic string, partition int32, err error) {
			slog.Warn("fetch error", "topic", topic, "partition", partition, "err", err)
		})
		fetches.EachRecord(func(record *kgo.Record) {
			c.processWithRetry(ctx, record)
		})
		if ctx.Err() != nil {
			return // do not commit records that may not have been processed
		}
		if err := c.Client.CommitUncommittedOffsets(ctx); err != nil {
			slog.Warn("offset commit failed; events may be redelivered (deduplicated)", "err", err)
		}
	}
}

func (c *Consumer) processWithRetry(ctx context.Context, record *kgo.Record) {
	delay := 500 * time.Millisecond
	for ctx.Err() == nil {
		err := c.Process(ctx, record)
		if err == nil {
			return
		}
		slog.Error("failed to handle event; retrying", "topic", record.Topic, "offset", record.Offset, "err", err)
		select {
		case <-ctx.Done():
		case <-time.After(delay):
		}
		delay = min(delay*2, 10*time.Second)
	}
}

// Process handles one Kafka record (exported for tests).
func (c *Consumer) Process(ctx context.Context, record *kgo.Record) error {
	var event Envelope
	if err := json.Unmarshal(record.Value, &event); err != nil {
		slog.Error("skipping malformed event", "topic", record.Topic, "offset", record.Offset, "err", err)
		return nil
	}
	carrier := headerCarrier{}
	for _, h := range record.Headers {
		carrier[h.Key] = string(h.Value)
	}
	parent := otel.GetTextMapPropagator().Extract(ctx, carrier)
	ctx, span := tracer.Start(parent, "consume "+event.EventType,
		trace.WithSpanKind(trace.SpanKindConsumer),
		trace.WithAttributes(
			attribute.String("messaging.destination.name", record.Topic),
			attribute.String("order.id", string(record.Key)),
		))
	defer span.End()

	err := HandleOnce(ctx, c.Pool, c.Handlers, event)
	if err != nil {
		span.RecordError(err)
		return err
	}
	platform.EventsConsumed.WithLabelValues(c.Service, event.EventType).Inc()
	return nil
}

// HandleOnce runs the handler for event unless it was processed before.
func HandleOnce(ctx context.Context, pool *pgxpool.Pool, handlers map[string]Handler, event Envelope) error {
	handler, ok := handlers[event.EventType]
	if !ok {
		return nil // not an event this service cares about
	}
	return pgx.BeginFunc(ctx, pool, func(tx pgx.Tx) error {
		tag, err := tx.Exec(ctx,
			`INSERT INTO processed_events (event_id) VALUES ($1) ON CONFLICT DO NOTHING`, event.EventID)
		if err != nil {
			return err
		}
		if tag.RowsAffected() == 0 {
			return nil // duplicate delivery
		}
		return handler(ctx, tx, event)
	})
}
