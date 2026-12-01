# 0003 · Order of extraction: catalog → inventory → orders → payments

- **Status:** accepted
- **Date:** 2026-12-01

## Context
The first extraction should teach the most for the least risk. Later ones depend on the patterns built
earlier (backfill, ACL, events).

## Decision
1. **Catalog:** read-heavy, no write path in the storefront, consumed by others only for prices. Builds the
   gateway shift, database per service, backfill and the first ACL, with almost no risk.
2. **Inventory:** the first capability on the checkout write path. Forces the saga, outbox, events and
   contract tests.
3. **Orders:** moves the saga's coordinator role; the monolith shrinks to payments.
4. **Payments:** last, because it talks to an external system we cannot change and needs the most care
   (never charge twice). By then every pattern it needs exists.

## Consequences
- Risk grows with experience: by the time money moves, the outbox, idempotency and contract tests are
  proven in two earlier phases.
- Phase 2 is the biggest step (it introduces the event bus). That is unavoidable, because it is the first
  phase where a transaction would otherwise span two databases.
