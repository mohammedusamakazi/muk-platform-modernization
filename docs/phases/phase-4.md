# Phase 4 · Payments, and retiring the monolith (`phase-4-services`)

Two commits.

**4a: extract payments**
- `services/payments` (Python) with `payments-db`. LegacyPay sits behind `app/acl/legacypay.py`; the saga
  only sees `ChargeOutcome`.
- **Consumer-group hand-over:** the payments service uses the same group ids the monolith's payment module
  used (`payments.orders-events`, `payments.inventory-events`), so it continues from the monolith's
  committed offsets. Nothing is replayed (no double charges) and nothing is skipped.
- The monolith stops consuming and only drains its outbox. `payments-backfill` copies payments, including
  in-flight `PENDING` ones, whose `StockReserved` will now be handled by the new service.
- Gateway: `/api/payments` cut over. No route reaches the monolith.

**4b: retire the monolith**
- Delete `monolith/`, `monolith-db`, every backfill Job and the monolith CI.
- Fresh environments load the migrated catalog and stock from snapshots embedded in the images
  (`catalog seed`, `inventory seed`).

**Verify:** the trace test expects `orders, catalog, inventory, payments, legacypay`. Compare
`git show phase-0-monolith:deploy/gateway/routes.yaml` with the current file.
