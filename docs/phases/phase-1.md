# Phase 1 · Catalog (`phase-1-catalog`)

**What changes**
- `services/catalog` (Go) with its own `catalog-db`; money in integer cents.
- `catalog-backfill` Job copies products out of the monolith (`NUMERIC` → cents; idempotent upsert).
- The monolith reads products through `catalog_acl.py` instead of its own table. The `products` table is
  frozen and the foreign keys into it are dropped.
- Gateway: `/api/products` gets **10%**, then **50%**, then **100%** (three commits; see `git log -p
  deploy/gateway/routes.yaml`).

**Why a weighted shift is safe here:** reads only, and the monolith's catalog endpoints are themselves
backed by the catalog service, so both paths return the same data.

**Rollback:** set the weights back. The monolith endpoints stay until phase 4.

**Verify:** the smoke test makes 20 product requests and accepts `monolith` or `catalog` during the
canary, then only `catalog`. Grafana's "who serves each route" panel shows the shift.
