# Phase 3 · Orders (`phase-3-orders`)

**What changes**
- `services/orders` (Python) with `orders-db`: order API, outbox, and the saga reactions
  (`StockRejected`, `PaymentCaptured`, `PaymentDeclined`).
- `orders-backfill` copies order history (dollars → cents) so pre-cut-over orders remain readable.
- The monolith becomes a payments-only process: it consumes `OrderPlaced` and `StockReserved` and
  publishes `PaymentCaptured` / `PaymentDeclined`.
- `payment_events.py` (an ACL) maps LegacyPay codes to domain decline reasons before anything is published.
- `StockReserved` can overtake `OrderPlaced` across topics, so the handler raises `RetryLater`.
- Gateway: `/api/orders` cut over.

**Verify:** the trace test expects `orders, catalog, inventory, monolith, legacypay`. The monolith is now
just one participant in the saga.
