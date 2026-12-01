# Northwind Goods · monolith to microservices · Phase 3 of 4

> You are on tag **`phase-3-orders`**. The full write-up (architecture, ADRs, diagrams) lives on the
> `main` branch README. Each phase tag deploys and passes the same end-to-end smoke tests.

## What this phase is

**Orders** leaves the monolith. Order handling moves to `services/orders`, a Python service with its
own database and integer-cents money. The orders service runs the saga from now on.

- `orders-backfill` Job: copies order history out of the monolith (dollars → cents), so orders placed
  before the cut-over can still be read. Idempotent and read-only against the monolith.
- The monolith now only takes **payments**. It consumes `OrderPlaced` (to learn the amount) and
  `StockReserved` (to charge), and publishes `PaymentCaptured` / `PaymentDeclined`.
- `monolith/app/payment_events.py` is an **anti-corruption layer**: LegacyPay's `"51"` becomes
  `decline_reason: insufficient_funds` before anything is published. No provider code leaves the monolith.
- `StockReserved` can arrive before `OrderPlaced` (different topics), so the payment handler raises
  `RetryLater` and the consumer retries with backoff.
- The gateway cuts `/api/orders` over in **one step**: one owner per order. A header-based canary would
  need both sides to share order ownership (see the ADRs on `main`).

## Run it

Prerequisites: Docker, kind, kubectl, helm and python3 (versions in [`versions.env`](versions.env)).

```bash
make up      # kind cluster + platform + images + deploy
make smoke   # end-to-end tests through the gateway
make down    # delete the cluster
```

## Next phase

`git checkout phase-4-services`: payments is extracted and the monolith is retired.

---

Built by **Mohammed Usama Kazi** · [LinkedIn](https://www.linkedin.com/in/mohammedusamakazi) · [GitHub](https://github.com/mohammedusamakazi)
