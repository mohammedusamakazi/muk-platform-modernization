# Event contracts

Every event that crosses a service boundary has a JSON Schema here, plus a
canonical example. They are the **only** coupling between services.

| Event | Topic | Producer | Consumers |
|---|---|---|---|
| `OrderPlaced` | `orders.events` | orders (monolith before phase 3) | inventory, payments |
| `OrderConfirmed` | `orders.events` | orders | inventory |
| `OrderCancelled` | `orders.events` | orders | inventory (releases stock) |
| `StockReserved` | `inventory.events` | inventory | payments (monolith before phase 4) |
| `StockRejected` | `inventory.events` | inventory | orders |
| `PaymentCaptured` | `payments.events` | payments (monolith before phase 4) | orders |
| `PaymentDeclined` | `payments.events` | payments (monolith before phase 4) | orders |

All events share one envelope: `event_id`, `event_type`, `event_version`,
`occurred_at`, `producer`, `data`. Messages are keyed by `order_id`, so every
event for one order lands on the same partition, in order. W3C `traceparent`
travels in Kafka headers, so a checkout is a single trace across services.

## How the contract tests work

- **Producers** validate the events they actually build against the schema
  (e.g. `services/inventory/internal/saga/contract_test.go`).
- **Consumers** prove they can handle the canonical example in `examples/`.

A breaking change to a schema fails the CI of every producer and consumer that
depends on it, before anything is deployed. See ADR 0009.
