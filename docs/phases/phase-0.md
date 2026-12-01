# Phase 0 · The monolith behind a facade (`phase-0-monolith`)

**State:** one FastAPI process owns catalog, inventory, orders and payments on one PostgreSQL schema.
Checkout locks stock rows, calls LegacyPay (about 150 ms) and commits, all in one transaction.

**What changes in this phase**
- Envoy Gateway is put in front, with one `HTTPRoute` rule per capability, all pointing at the monolith.
  Clients now depend on the gateway, not on the monolith.
- Telemetry baseline: traces, RED metrics, the Grafana dashboard and the `x-served-by` header.
- CI deploys everything to kind and runs the smoke tests. These tests become the public contract every
  later phase must keep.

**Risk and rollback:** no behaviour change. Rolling back means routing the client straight to the
monolith Service again.

**Look at:** `monolith/app/orders.py` (the shared transaction) and the `checkout-phase0` sequence diagram.
