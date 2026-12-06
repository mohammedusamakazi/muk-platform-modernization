# Architecture

The end state of the migration (`phase-4-services`, which is also `main`): what each part owns, how a
request and an order move through the system, where it runs, and what happens when a part fails. How we
got here is in the [phase notes](phases/README.md); the reasons behind each choice are in
[tech-stack.md](tech-stack.md) and the [ADRs](adr/README.md).

![Phase 4 container view](diagrams/architecture.svg)

## 1. Context

```mermaid
flowchart LR
    customer(["Customer"]) -- "HTTPS / JSON" --> store["<b>MUK Goods storefront</b><br/>catalog · inventory · orders · payments"]
    store -- "form-encoded charges" --> lp["<b>LegacyPay</b><br/>third-party card gateway<br/>(not ours, cannot change)"]
    ops(["Platform engineer"]) -. "kubectl · Grafana · Jaeger" .-> store
    style store fill:#121A2B,color:#F6F5F1,stroke:#121A2B
    style lp fill:#F6F5F1,color:#121A2B,stroke:#121A2B,stroke-dasharray:5 4
```

## 2. Who owns what

| Service | Language | Owns (its own PostgreSQL) | Public routes | Publishes | Consumes |
|---|---|---|---|---|---|
| **catalog** | Go | products, prices in cents | `/api/products` | — | — |
| **inventory** | Go | stock, reservations | `/api/stock` | `StockReserved`, `StockRejected` | orders events (place, confirm, cancel) |
| **orders** | Python | orders, order lines; starts and ends the saga | `/api/orders` | `OrderPlaced`, `OrderConfirmed`, `OrderCancelled` | inventory and payments events |
| **payments** | Python | payments, the LegacyPay translation | `/api/payments` | `PaymentCaptured`, `PaymentDeclined` | orders and inventory events |
| LegacyPay | Python (simulated) | — | internal only | — | — |

**Rule:** no service reads another service's tables. Data crosses a boundary only through an HTTP call
(orders asks catalog for prices) or an event. Every event has a JSON Schema in
[`contracts/events`](../contracts/events), and the producers and consumers are tested against them.

## 3. Two kinds of communication

| Path | Used for | Why |
|---|---|---|
| **Synchronous HTTP** through the gateway | every customer request | the customer needs an answer now |
| **Synchronous HTTP** service to service | orders → catalog (prices) | the order must be priced before it is accepted; checkout fails closed if catalog is down |
| **Events** on Redpanda (`orders.events`, `inventory.events`, `payments.events`, 3 partitions, keyed by `order_id`) | the checkout saga | no step waits on another service, and a slow card gateway no longer holds database locks |

Every event is written to an **outbox table in the same transaction** as the change it describes, then
published by a relay. Consumers record each `event_id` they have handled, so a redelivered event changes
nothing. The W3C `traceparent` travels in the outbox row and the Kafka headers, so one order is one trace.

## 4. Checkout, end to end

```mermaid
flowchart TB
    placed(["OrderPlaced"]) --> reserve{"inventory:<br/>reserve every line?"}
    reserve -- yes --> reserved(["StockReserved"]) --> charge{"payments:<br/>LegacyPay approves?"}
    reserve -- no --> rejected(["StockRejected"]) --> cancelled(["OrderCancelled<br/>stock released"])
    charge -- yes --> captured(["PaymentCaptured"]) --> confirmed(["OrderConfirmed<br/>reserved → sold"])
    charge -- no --> declined(["PaymentDeclined"]) --> cancelled
    style confirmed fill:#0E7C6B,color:#F6F5F1,stroke:#0E7C6B
    style cancelled fill:#121A2B,color:#F6F5F1,stroke:#121A2B
```

The customer gets `202 PENDING` immediately and polls the order. Compensation is part of the design: a
declined payment or missing stock cancels the order and releases any reservation.

## 5. Where it runs

```mermaid
flowchart LR
    subgraph kind["kind: laptop or GitHub runner"]
        direction TB
        g1["Envoy Gateway"] --> a1["four services · LegacyPay"]
        a1 --> d1["CloudNativePG<br/>a cluster per service"]
        a1 --> k1["Redpanda"]
        a1 --> o1["OTel Collector → Jaeger<br/>Prometheus → Grafana"]
    end
    subgraph aws["AWS, optional (infra/aws)"]
        direction TB
        g2["Envoy Gateway<br/>behind a load balancer"] --> a2["same images from GHCR"]
        a2 --> d2["RDS PostgreSQL<br/>a database per service"]
        a2 --> k2["Amazon MSK"]
    end
```

The same images and manifests run in both; only the data layer changes (Kustomize overlays
`deploy/overlays/kind` and `deploy/overlays/aws`). Each migration phase is a git tag that deploys the
same way.

## 6. Failure modes

| What fails | What the customer sees | What the system does |
|---|---|---|
| catalog is down | browsing fails; checkout returns `503` | orders refuses to accept unpriced orders (fails closed) |
| Redpanda is down | orders stay `PENDING` longer | events wait in each service's outbox and are published when Kafka is back; nothing is lost |
| A consumer crashes mid-event | nothing | the event is redelivered; the `processed_events` check makes the second delivery a no-op |
| payments sees `StockReserved` before `OrderPlaced` | nothing | it answers "retry later" and the event is retried until the order is known |
| LegacyPay is slow or returns an unknown code | the order takes longer, or is cancelled | the anti-corruption layer maps unknown codes to `provider_error`; stock is released |
| A database is down | that service's routes fail | other services keep working; that is the point of a database per service |

Detailed symptoms and commands are in the [runbook](runbook.md).
