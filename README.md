# Northwind Goods · monolith to microservices · Phase 0 of 4

> You are on tag **`phase-0-monolith`**. The full write-up (architecture, ADRs, diagrams) lives on the
> `main` branch README. Each phase tag deploys and passes the same end-to-end smoke tests.

## What this phase is

The starting point: one FastAPI monolith owns catalog, inventory, orders and payments, on one shared
PostgreSQL schema. Checkout is a single database transaction that locks stock rows and then calls the
external LegacyPay gateway while still holding those locks.

An Envoy Gateway already sits in front of the monolith as the **strangler facade**. Every route still
goes to the monolith ([`deploy/gateway/routes.yaml`](deploy/gateway/routes.yaml)), but from now on
moving a route is a one-line change.

OpenTelemetry tracing, Prometheus and Grafana are in place before anything moves, so every later phase
can be compared with this baseline.

## Run it

Prerequisites: Docker, kind, kubectl, helm and python3 (versions in [`versions.env`](versions.env)).

```bash
make up      # kind cluster + platform + images + deploy
make smoke   # end-to-end tests through the gateway
make down    # delete the cluster
```

## Next phase

`git checkout phase-1-catalog`: the catalog is extracted into a Go service, and traffic shifts 10% → 50% → 100%.

---

Built by **Mohammed Usama Kazi** · [LinkedIn](https://www.linkedin.com/in/mohammedusamakazi) · [GitHub](https://github.com/mohammedusamakazi)
