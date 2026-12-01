# The migration, phase by phase

Each phase is a git tag. Each tag deploys to kind and passes the same smoke tests; only
[`tests/smoke/expected.json`](../../tests/smoke/expected.json) changes, to record which backend serves each
route and which services appear in a checkout trace.

| Tag | What moved | Gateway change | Data move | New patterns |
|---|---|---|---|---|
| [`phase-0-monolith`](phase-0.md) | nothing | facade added, 100% monolith | none | gateway, telemetry baseline |
| [`phase-1-catalog`](phase-1.md) | catalog → Go | `/api/products` 10% → 50% → 100% | `catalog backfill` | database per service, ACL |
| [`phase-2-inventory`](phase-2.md) | inventory → Go | `/api/stock` cut-over | `inventory backfill` | events, outbox, saga, contracts |
| [`phase-3-orders`](phase-3.md) | orders → Python | `/api/orders` cut-over | `orders backfill` | provider ACL, `RetryLater` |
| [`phase-4-services`](phase-4.md) | payments → Python, monolith retired | `/api/payments` cut-over | `payments backfill`, then seed snapshots | consumer-group hand-over |

```bash
git log --oneline --decorate phase-0-monolith..phase-4-services
git diff phase-0-monolith phase-4-services -- deploy/gateway/routes.yaml
```
