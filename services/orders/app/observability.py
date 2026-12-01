"""Tracing (OpenTelemetry) and metrics (Prometheus) wiring.

Every service in this repository exposes the same metric names and the same
``x-served-by`` response header, so dashboards and smoke tests work unchanged
in every migration phase.
"""

import os
import time

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "http_requests_total", "HTTP requests served", ["service", "method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency", ["service", "method", "route"]
)
ORDERS = Counter("northwind_orders_total", "Orders by final status", ["service", "status"])
OUTBOX_PENDING = Gauge(
    "northwind_outbox_pending", "Outbox rows not yet published to Kafka", ["service"]
)
EVENTS_CONSUMED = Counter(
    "northwind_events_consumed_total", "Events handled (deduplicated)", ["service", "event_type"]
)

_SKIP = {"/metrics", "/healthz"}


def setup_tracing(service: str) -> None:
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()


def instrument_app(app: FastAPI, service: str) -> None:
    FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz,metrics")

    @app.middleware("http")
    async def _metrics(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        template = getattr(route, "path", "unmatched")
        if template not in _SKIP:
            HTTP_REQUESTS.labels(service, request.method, template, response.status_code).inc()
            HTTP_LATENCY.labels(service, request.method, template).observe(
                time.perf_counter() - started
            )
        response.headers["x-served-by"] = service
        return response

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
