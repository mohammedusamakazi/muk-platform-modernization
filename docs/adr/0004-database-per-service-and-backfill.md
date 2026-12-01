# 0004 · Database per service, with backfill jobs

- **Status:** accepted
- **Date:** 2026-12-01

## Context
A shared schema is the strongest coupling in the monolith: foreign keys from `order_lines` and `stock` into
`products` mean no module can change its tables alone.

## Decision
- Every service owns a **separate PostgreSQL database** (a CloudNativePG cluster per service on kind, a
  database per service on RDS on AWS). No service reads another's tables.
- Data moves with an **idempotent backfill job** per phase (`catalog backfill`, `inventory backfill`,
  `python -m app.backfill`). Each job is read-only against the monolith, upserts by key, converts the
  legacy model (NUMERIC dollars → integer cents) and can be re-run right before a cut-over.
- The monolith's old tables are **frozen, not dropped**: they stay as the backfill source and the
  rollback path, and disappear with the monolith in phase 4.
- After the monolith is gone, fresh environments load the migrated data from a snapshot embedded in the
  images (`catalog seed`, `inventory seed`).

## Consequences
- Cross-capability queries become API calls (orders asks catalog for prices) or events.
- Each phase needs a data-ownership hand-over moment; the backfill plus single cut-over makes it explicit.
- On AWS one RDS instance hosts four databases to keep the demo cheap. In production, critical services
  (payments, orders) would get their own instances, credentials and IAM auth.
