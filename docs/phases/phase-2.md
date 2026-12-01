# Phase 2 · Inventory and the event-driven saga (`phase-2-inventory`)

**Why this phase is the big one:** stock is written during checkout. Once it lives in another database,
the phase-0 transaction cannot exist any more. Checkout becomes a saga over events.

**What changes**
- `services/inventory` (Go) with `inventory-db`, `inventory-backfill`, and all-or-nothing reservations
  (savepoint, SKU-ordered locking).
- Redpanda plus three topics keyed by `order_id`.
- Transactional outbox and relay in both the monolith and inventory; consumers deduplicate by `event_id`.
- `POST /api/orders` now returns `PENDING`. Clients already polled `GET /api/orders/{id}`, so the public
  contract holds.
- `contracts/events/*.schema.json`, validated by producers and consumers in CI.
- Gateway: `/api/stock` cut over in one step (a single writer cannot be split by weight).

**Rollback:** route `/api/stock` back and redeploy the phase-1 monolith. The frozen `stock` table is
stale by then, so a real rollback would need a reverse sync. This is why cut-overs happen in a quiet
window after a fresh backfill (see the [runbook](../runbook.md)).

**Verify:** the declined-payment smoke test checks that reserved stock is **released**, which proves
the compensation path. The trace test expects `monolith, catalog, inventory, legacypay` in one trace.
