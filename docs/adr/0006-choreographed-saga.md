# 0006 · A choreographed saga for checkout

- **Status:** accepted
- **Date:** 2026-12-01

## Context
Checkout spans orders, inventory and payments, each with its own database. There is no distributed
transaction, so consistency has to come from a sequence of local transactions plus compensation.

## Decision
Use a **choreographed saga**: each service reacts to events and emits its own. Nobody orchestrates.

| Event | Producer | Reaction |
|---|---|---|
| `OrderPlaced` | orders | inventory reserves all lines or none; payments records the amount |
| `StockReserved` | inventory | payments charges |
| `StockRejected` | inventory | orders cancels (`out_of_stock`); payments voids |
| `PaymentCaptured` | payments | orders confirms → `OrderConfirmed` → inventory marks the units sold |
| `PaymentDeclined` | payments | orders cancels → `OrderCancelled` → **inventory releases stock** (compensation) |

Rules that keep it correct:
- Only `PENDING` orders and payments change state, so late or duplicate events are no-ops.
- Inventory reserves lines in SKU order inside one transaction with a savepoint: all or nothing, no deadlocks.
- `StockReserved` may arrive before `OrderPlaced` (different topics). Payments raises `RetryLater` and the
  consumer retries with backoff.
- LegacyPay is idempotent per reference (`order_id`), so a retried charge cannot double-charge.

## Consequences
- Services stay loosely coupled; adding a reaction (e.g. a notification service) needs no change elsewhere.
- The flow is implicit across services. It is documented in [`docs/diagrams/saga.mmd`](../diagrams/saga.mmd)
  and made visible by end-to-end traces and the smoke test that asserts every service appears in one trace.

## Alternatives considered
- **Orchestration (a saga coordinator, or Temporal):** explicit state machine and easier to change for long
  flows, but one more component and a central point of coupling. A reasonable choice past ~5 steps.
