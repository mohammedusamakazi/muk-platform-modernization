# 0010 · OpenTelemetry, Prometheus and Grafana from phase 0

- **Status:** accepted
- **Date:** 2026-12-01

## Context
A migration claims to improve things: shorter lock times, independent scaling, contained failures. Without
a baseline taken *before* the first extraction, none of that can be shown.

## Decision
- Instrument the monolith in phase 0: OpenTelemetry traces (FastAPI, SQLAlchemy, httpx) to an
  **OTel Collector**, then **Jaeger**; Prometheus metrics with the same names in every service
  (`http_requests_total`, `http_request_duration_seconds`, `northwind_orders_total`,
  `northwind_outbox_pending`, `northwind_events_consumed_total`) scraped by a PodMonitor into **Grafana**.
- Every response carries `x-served-by`.
- Trace context crosses Kafka (stored in the outbox, sent as headers), so one checkout is one trace in
  every phase.
- The smoke tests query Jaeger and assert which services appear in a checkout trace per phase (`tests/smoke/expected.json`).

## Consequences
- Each phase can be compared with phase 0 on the same dashboard ("Northwind · Service overview").
- Services export to the Collector, never to a backend, so swapping Jaeger for Tempo or a vendor changes
  one config file.
