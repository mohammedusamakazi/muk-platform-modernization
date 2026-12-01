// Package platform holds the cross-cutting plumbing every Northwind service shares:
// OpenTelemetry tracing, Prometheus metrics and the x-served-by header.
// It is deliberately copied per service rather than shared as a library (see ADR 0012).
package platform

import (
	"context"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"
	"go.opentelemetry.io/contrib/instrumentation/net/http/otelhttp"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracegrpc"
	"go.opentelemetry.io/otel/propagation"
	"go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
)

var (
	httpRequests = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "http_requests_total",
		Help: "HTTP requests served",
	}, []string{"service", "method", "route", "status"})
	httpLatency = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "http_request_duration_seconds",
		Help:    "HTTP request latency",
		Buckets: prometheus.DefBuckets,
	}, []string{"service", "method", "route"})

	// OutboxPending is the number of outbox rows not yet published to Kafka.
	OutboxPending = prometheus.NewGaugeVec(prometheus.GaugeOpts{
		Name: "northwind_outbox_pending",
		Help: "Outbox rows not yet published to Kafka",
	}, []string{"service"})
	// EventsConsumed counts events handled (after deduplication).
	EventsConsumed = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "northwind_events_consumed_total",
		Help: "Events handled (deduplicated)",
	}, []string{"service", "event_type"})
)

func init() {
	prometheus.MustRegister(httpRequests, httpLatency, OutboxPending, EventsConsumed)
}

// SetupTracing installs a global tracer provider. Spans are exported over OTLP
// only when OTEL_EXPORTER_OTLP_ENDPOINT is set, so tests run without a collector.
func SetupTracing(ctx context.Context, service string) (func(context.Context) error, error) {
	opts := []sdktrace.TracerProviderOption{
		sdktrace.WithResource(resource.NewSchemaless(attribute.String("service.name", service))),
	}
	if os.Getenv("OTEL_EXPORTER_OTLP_ENDPOINT") != "" {
		exporter, err := otlptracegrpc.New(ctx)
		if err != nil {
			return nil, err
		}
		opts = append(opts, sdktrace.WithBatcher(exporter))
	}
	provider := sdktrace.NewTracerProvider(opts...)
	otel.SetTracerProvider(provider)
	otel.SetTextMapPropagator(propagation.NewCompositeTextMapPropagator(
		propagation.TraceContext{}, propagation.Baggage{},
	))
	return provider.Shutdown, nil
}

// RegisterOps adds the health and metrics endpoints.
func RegisterOps(mux *http.ServeMux) {
	mux.Handle("GET /metrics", promhttp.Handler())
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	})
}

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

// Wrap adds tracing, RED metrics and the x-served-by header around a mux.
func Wrap(service string, mux *http.ServeMux) http.Handler {
	inner := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("x-served-by", service)
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		started := time.Now()
		mux.ServeHTTP(rec, r)

		route := r.Pattern // set by ServeMux, e.g. "GET /api/products/{sku}"
		if i := strings.IndexByte(route, ' '); i >= 0 {
			route = route[i+1:]
		}
		if route == "" {
			route = "unmatched"
		}
		if route == "/metrics" || route == "/healthz" {
			return
		}
		httpRequests.WithLabelValues(service, r.Method, route, strconv.Itoa(rec.status)).Inc()
		httpLatency.WithLabelValues(service, r.Method, route).Observe(time.Since(started).Seconds())
	})
	return otelhttp.NewHandler(inner, service,
		otelhttp.WithFilter(func(r *http.Request) bool {
			return r.URL.Path != "/healthz" && r.URL.Path != "/metrics"
		}),
		otelhttp.WithSpanNameFormatter(func(_ string, r *http.Request) string {
			return r.Method + " " + r.URL.Path
		}),
	)
}
