# Northwind Goods · monolith to microservices · Phase 1 of 4

> You are on tag **`phase-1-catalog`**. The full write-up (architecture, ADRs, diagrams) lives on the
> `main` branch README. Each phase tag deploys and passes the same end-to-end smoke tests.

## What this phase is

The **catalog** is the first area to leave the monolith. It is read-heavy, has no write path in the
storefront and other areas only need prices from it, so it is the lowest-risk first move.

- `services/catalog`: a Go service with its **own PostgreSQL cluster** and an integer-cents money model.
- `catalog-backfill` Job: copies products out of the monolith's table, converting `NUMERIC` dollars
  to cents. It is idempotent and read-only against the monolith.
- `monolith/app/catalog_acl.py`: an **anti-corruption layer**. The monolith now asks the catalog
  service for products and translates them back into its legacy decimal model. Its own `products` table
  is frozen (kept only for rollback) and the foreign keys into it are gone.
- The gateway moved `/api/products` in three commits: **10% → 50% → 100%**. Read-only traffic is safe to
  split by weight. See `git log -p deploy/gateway/routes.yaml`.

## Run it

Prerequisites: Docker, kind, kubectl, helm and python3 (versions in [`versions.env`](versions.env)).

```bash
make up      # kind cluster + platform + images + deploy
make smoke   # end-to-end tests through the gateway
make down    # delete the cluster
```

## Next phase

`git checkout phase-2-inventory`: inventory moves out and Redpanda events with a transactional outbox replace the shared transaction.

---

Built by **Mohammed Usama Kazi** · [LinkedIn](https://www.linkedin.com/in/mohammedusamakazi) · [GitHub](https://github.com/mohammedusamakazi)
