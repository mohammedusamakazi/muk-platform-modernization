# Northwind Goods · monolith to microservices · Phase 2 of 4

> You are on tag **`phase-2-inventory`**. The full write-up (architecture, ADRs, diagrams) lives on the
> `main` branch README. Each phase tag deploys and passes the same end-to-end smoke tests.

## What this phase is

**Inventory** leaves the monolith. Stock is written during checkout, so the old single database
transaction (lock stock, charge the card, commit) cannot cross a service boundary. Checkout becomes a
**choreographed saga** over events:

```
monolith:  POST /api/orders -> order PENDING + OrderPlaced (outbox, same transaction) -> 202
inventory: OrderPlaced      -> reserve every line or none -> StockReserved | StockRejected
monolith:  StockReserved    -> charge LegacyPay -> OrderConfirmed | OrderCancelled(payment_declined)
inventory: OrderCancelled   -> release the reservation (compensation)
```

- `services/inventory`: a Go service with its own PostgreSQL cluster, a backfill job and the reservation logic
  (`internal/saga`).
- **Redpanda** (Kafka API) carries the events. Messages are keyed by `order_id`, so the events for one order
  stay in order.
- **Transactional outbox** on both sides: a state change and its event commit together, and a relay
  publishes them. Consumers record `event_id`s, so redelivered events are processed once.
- `contracts/events`: JSON Schemas for every event. Producers validate what they emit and consumers parse the
  canonical examples, in CI.
- The gateway cuts `/api/stock` over to inventory in **one step**. Unlike catalog reads, stock has one writer,
  so it cannot be split by weight.
- The public API does not change. `POST /api/orders` already returned `202` plus a status that clients poll.

## Run it

Prerequisites: Docker, kind, kubectl, helm and python3 (versions in [`versions.env`](versions.env)).

```bash
make up      # kind cluster + platform + images + deploy
make smoke   # end-to-end tests through the gateway
make down    # delete the cluster
```

## Next phase

`git checkout phase-3-orders`: orders becomes its own service and the monolith shrinks to payments only.

---

Built by **Mohammed Usama Kazi** · [LinkedIn](https://www.linkedin.com/in/mohammedusamakazi) · [GitHub](https://github.com/mohammedusamakazi)
