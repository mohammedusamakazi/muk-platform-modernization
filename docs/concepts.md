# The ideas behind this project, in plain English

You don't need to know microservices to follow this repository. These are the six ideas it is built
on. Each has a one-line definition, an everyday analogy, a small diagram and a link to where it lives
in the code.

---

## 1. Strangler fig: replace a system piece by piece

> **Definition:** put a router in front of the old system, then move one feature at a time to new
> code, until nothing is left of the old one.
>
> **Analogy:** renovating a house room by room while the family keeps living in it.

The name comes from the strangler fig tree, which grows around an old tree until it replaces it.

```mermaid
flowchart LR
    U([Users]) --> G[Gateway]
    G -- "/api/products" --> N1[New catalog service]
    G -- "everything else" --> M[Old monolith]
    style N1 fill:#0E7C6B,color:#F6F5F1,stroke:#0E7C6B
    style M fill:#FFFFFF,color:#121A2B,stroke:#121A2B
    style G fill:#121A2B,color:#F6F5F1,stroke:#121A2B
```

**In this repo:** the gateway rules in [`deploy/gateway/routes.yaml`](../deploy/gateway/routes.yaml),
changed once per phase. ADR [0001](adr/0001-strangler-fig-over-big-bang.md).

---

## 2. Gradual traffic shifting: test with a few users first

> **Definition:** send a small share of real traffic (10%) to the new code, watch it, then increase.
>
> **Analogy:** opening one new checkout lane at a supermarket before closing the old ones.

```mermaid
flowchart LR
    A["90% monolith<br/>10% catalog"] --> B["50% / 50%"] --> C["0% / 100%"]
    style C fill:#0E7C6B,color:#F6F5F1,stroke:#0E7C6B
```

This is only safe for **reads**. For data that gets **written** (stock, orders, payments), two systems
writing the same records would disagree, so those routes switch over in one step after the data is copied.

**In this repo:** three commits in phase 1. Every response carries an `x-served-by` header, so tests
and dashboards can prove which side answered. ADR [0002](adr/0002-gateway-api-as-strangler-facade.md).

---

## 3. Database per service: each team owns its own data

> **Definition:** every service has its own database, and nobody else may read its tables directly.
>
> **Analogy:** each department keeps its own filing cabinet. To get information you ask the
> department, you don't open its drawers.

```mermaid
flowchart TB
    subgraph Before
        M1[Monolith] --> DB1[(One shared database)]
    end
    subgraph After
        C[catalog] --> D1[(catalog-db)]
        I[inventory] --> D2[(inventory-db)]
        O[orders] --> D3[(orders-db)]
        P[payments] --> D4[(payments-db)]
    end
```

Moving data is done by **backfill jobs**: small programs that copy rows from the old tables into the
new database. They are safe to run more than once.

**In this repo:** `services/*/…/backfill`. ADR [0004](adr/0004-database-per-service-and-backfill.md).

---

## 4. Events and the outbox: never lose a message

> **Definition:** when something happens (an order is placed), a service records an **event**, and
> other services react to it. The **outbox** makes sure the change and its event are saved together.
>
> **Analogy:** writing a letter into the same notebook as the receipt, so you can't have one without
> the other. A courier (the relay) later posts every letter that hasn't been sent yet.

```mermaid
sequenceDiagram
    participant S as orders service
    participant DB as orders-db
    participant R as relay
    participant K as Redpanda (Kafka)
    S->>DB: save order + save "OrderPlaced" in outbox (one transaction)
    R->>DB: any unsent events?
    R->>K: publish OrderPlaced
    R->>DB: mark as sent
```

If Kafka is down, events wait safely in the outbox. If an event is delivered twice, the receiver
recognises its ID and ignores the copy (**idempotency**).

**In this repo:** `messaging/outbox.py`, `messaging/outbox.go`. ADR [0005](adr/0005-transactional-outbox.md).

---

## 5. Saga: a transaction across several services

> **Definition:** a business process split into local steps, each with an "undo" step
> (**compensation**) if something later fails.
>
> **Analogy:** booking a trip. You reserve the hotel, then pay for the flight. If the flight payment
> fails, you cancel the hotel. There is no single "book everything at once" button.

```mermaid
flowchart LR
    A([Order placed]) --> B{Stock<br/>reserved?}
    B -- no --> X([Order cancelled])
    B -- yes --> C{Payment<br/>approved?}
    C -- yes --> D([Order confirmed])
    C -- no --> E([Order cancelled]) --> F([Stock released ↩])
    style D fill:#0E7C6B,color:#F6F5F1,stroke:#0E7C6B
    style F fill:#121A2B,color:#F6F5F1,stroke:#121A2B
```

**In this repo:** `services/inventory/internal/saga`, `services/orders/app/saga.py`,
`services/payments/app/saga.py`. ADR [0006](adr/0006-choreographed-saga.md).

---

## 6. Anti-corruption layer: a translator at the border

> **Definition:** a small module that converts an external or legacy system's language into yours,
> so its quirks never spread into your code.
>
> **Analogy:** an interpreter at a meeting. Everyone else keeps speaking their own language.

```mermaid
flowchart LR
    P[payments saga] -- "charge 74700 cents" --> A[ACL]
    A -- "AMT=747.00, REF=…" --> L[LegacyPay]
    L -- "RESULT 51" --> A
    A -- "declined: insufficient_funds" --> P
    style A fill:#0E7C6B,color:#F6F5F1,stroke:#0E7C6B
```

**In this repo:** [`services/payments/app/acl/legacypay.py`](../services/payments/app/acl/legacypay.py).
ADR [0008](adr/0008-anti-corruption-layers.md).

---

## Bonus: one trace per order

Every request carries a **trace ID**, even across Kafka, so one customer's checkout appears as a single
timeline in Jaeger across every service. The smoke tests check that this works in every phase.
ADR [0010](adr/0010-opentelemetry-from-phase-0.md).
