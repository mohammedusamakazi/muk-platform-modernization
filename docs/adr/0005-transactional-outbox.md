# 0005 · Transactional outbox with a polling relay

- **Status:** accepted
- **Date:** 2026-12-01

## Context
After phase 2 a state change (order placed, stock reserved) must be followed by an event. Writing to the
database and then to Kafka is a **dual write**: a crash between the two loses the event or publishes an
event for a change that rolled back.

## Decision
- Handlers write the event into an `outbox` table **in the same transaction** as the state change
  (`add_event` in Python, `messaging.Enqueue` in Go).
- A **relay** in each service polls unpublished rows (`FOR UPDATE SKIP LOCKED`, so replicas cannot collide),
  publishes them to Kafka keyed by `order_id`, then marks them published.
- Delivery is **at-least-once**. Consumers record each `event_id` in `processed_events` in the handler's
  transaction and skip duplicates. Offsets are committed only after that transaction commits.
- The W3C `traceparent` is stored with the outbox row and re-injected as a Kafka header, so one checkout is
  one trace across services.

## Consequences
- No lost or phantom events. Duplicates are possible and harmless.
- The relay adds up to ~0.5 s of latency, visible as `northwind_outbox_pending` in Grafana.
- **Debezium/CDC deferred:** log-based CDC removes polling and latency but adds Kafka Connect to operate.
  The polling relay is about 80 lines per language and easy to explain; CDC is the production upgrade
  ([production notes](../production.md)).
