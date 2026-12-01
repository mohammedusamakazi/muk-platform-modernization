# Architecture decision records

| # | Decision |
|---|---|
| [0001](0001-strangler-fig-over-big-bang.md) | Strangler fig instead of a big-bang rewrite |
| [0002](0002-gateway-api-as-strangler-facade.md) | Gateway API (Envoy Gateway) with weighted routes as the facade |
| [0003](0003-extraction-order.md) | Order of extraction: catalog → inventory → orders → payments |
| [0004](0004-database-per-service-and-backfill.md) | Database per service, with backfill jobs |
| [0005](0005-transactional-outbox.md) | Transactional outbox with a polling relay |
| [0006](0006-choreographed-saga.md) | A choreographed saga for checkout |
| [0007](0007-redpanda-event-bus.md) | Redpanda (Kafka API) as the event bus |
| [0008](0008-anti-corruption-layers.md) | Anti-corruption layers |
| [0009](0009-contract-tests-json-schema.md) | Contract tests with JSON Schema in the repository |
| [0010](0010-opentelemetry-from-phase-0.md) | OpenTelemetry, Prometheus and Grafana from phase 0 |
| [0011](0011-kind-in-ci-eks-optional.md) | kind in CI as the source of truth; AWS optional |
| [0012](0012-languages-and-shared-code.md) | Go and Python, and copying plumbing instead of sharing it |
