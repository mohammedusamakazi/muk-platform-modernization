# MUK Goods · Monolith to microservices, one phase at a time

[![e2e (kind)](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/e2e-kind.yml/badge.svg)](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/e2e-kind.yml)
[![phase matrix](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/phase-matrix.yml/badge.svg)](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/phase-matrix.yml)
[![terraform](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/terraform.yml/badge.svg)](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/terraform.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-121A2B.svg)](LICENSE)

A strangler-fig migration of a small e-commerce monolith into four services, done the way you would
do it in production: behind a gateway, one capability at a time, without changing the public API.
Each step is a **git tag** that deploys to a throwaway Kubernetes cluster and passes the same
end-to-end tests in CI.

![From one monolith with a shared database to four services with their own databases, connected by events](docs/diagrams/hero.svg)

```bash
git checkout phase-0-monolith   # ...through to phase-4-services, and watch the architecture change
```

**New to these ideas?** Start with [the concepts in plain English](docs/concepts.md): six short
explanations with analogies and diagrams.

## In 60 seconds

1. **The starting point:** one big program (a *monolith*) runs the whole store on one database.
   It works, but every change is risky and nothing can scale or ship on its own.
2. **The approach:** put a *gateway* in front, then move one feature at a time into its own service
   with its own database. Users never notice; the public API never changes.
3. **The hard part:** checkout spans several services, so it becomes a chain of *events* with "undo"
   steps (a *saga*), and every event is saved reliably first (an *outbox*).
4. **The proof:** every step is a git tag, and GitHub Actions deploys each one to a fresh Kubernetes
   cluster and tests it end to end: orders, stock, payments, routing and tracing.

---

## Why this exists

**MUK Goods** (a made-up online store) runs one Python monolith on one PostgreSQL schema.
It works, but:

- **Every release ships everything.** A catalog copy change waits for the payments team's fix.
- **Checkout holds locks while it waits on a third party.** One transaction locks stock rows, calls the
  LegacyPay card gateway (about 150 ms, sometimes far more) and only then commits. A slow gateway slows
  every checkout for the same products.
- **Catalog reads (about 90% of traffic) cannot scale independently** of the write-heavy checkout.
- **One shared schema couples every team.** Foreign keys run from orders and stock into products.

A rewrite would freeze the business for months. Instead, this repository strangles the monolith: put a
facade in front, move one capability out, shift its traffic, repeat, then delete what is left.

## Architecture (end state)

![Phase 4 container view](docs/diagrams/architecture.svg)

| Service | Stack | Owns | Talks to |
|---|---|---|---|
| **catalog** | Go 1.26, net/http, pgx | products, prices (cents) | nobody (read API) |
| **inventory** | Go 1.26, franz-go | stock, reservations | events in/out |
| **orders** | Python 3.12, FastAPI | orders, the saga's start and end | catalog (prices, HTTP), events |
| **payments** | Python 3.12, FastAPI | payments | LegacyPay through an anti-corruption layer, events |
| LegacyPay | Python (simulated third party) | — | — |

Platform: Envoy Gateway (Gateway API) · CloudNativePG (a cluster per service) · Redpanda (Kafka API) ·
OpenTelemetry Collector → Jaeger · Prometheus → Grafana. On AWS: EKS · RDS · MSK (optional, Terraform in
[`infra/aws`](infra/aws)).

Who owns which data, the two kinds of communication, checkout end to end, where it runs and what
happens when each part fails: **[docs/architecture.md](docs/architecture.md)**.

## Tech stack, and why

| Layer | Chosen | Why this | Why not the usual alternative |
|---|---|---|---|
| Facade | **Envoy Gateway** (Gateway API) | traffic weights are standard YAML: `90/10 → 50/50 → 100` | Ingress-NGINX needs vendor annotations; a service mesh is too much for edge routing |
| Services | **Go** (catalog, inventory) · **Python/FastAPI** (orders, payments) | Go for hot reads and concurrency; Python for readable workflows in the monolith's own language | one language for everything hides the point of independent services |
| Data | **PostgreSQL**, one per service, via **CloudNativePG** | real transactions for the outbox; the operator creates the credentials | a shared database keeps the coupling we are removing |
| Events | **Redpanda** (Kafka API) → **Amazon MSK** on AWS | per-order ordering and replay; the same client code on both | RabbitMQ lacks replay and keyed ordering; SNS/SQS cannot run in kind |
| Consistency | **Outbox + idempotent consumers + saga** | no lost or duplicate side effects without distributed transactions | two-phase commit blocks and is unsupported here; Debezium is the production upgrade |
| Observability | **OpenTelemetry → Jaeger**, **Prometheus → Grafana** | vendor-neutral; one trace across HTTP and Kafka | X-Ray or Datadog lock you in, and all of them accept OTLP later anyway |
| Delivery | **Kustomize**, **kind** in **GitHub Actions**, **Terraform** for AWS | the same manifests on a laptop, in CI and on EKS | Docker Compose cannot show Gateway API or operators |

The full comparison, layer by layer, is in **[docs/tech-stack.md](docs/tech-stack.md)**. Real-world use
cases, the AWS mapping and *when not to do this* are in **[docs/use-cases.md](docs/use-cases.md)**.

<details>
<summary><b>Checkout, before and after</b> (sequence diagrams)</summary>

Phase 0: one transaction across four domains.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as Monolith
    participant DB as Shared PostgreSQL
    participant LP as LegacyPay
    C->>M: POST /api/orders
    M->>DB: BEGIN · lock stock rows
    M->>LP: charge (rows still locked)
    LP-->>M: "00" / "51"
    M->>DB: write payment + order · COMMIT
    M-->>C: 202 CONFIRMED | CANCELLED
```

Phase 4: a choreographed saga. Each step is a local transaction plus an event from the outbox.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant O as orders
    participant K as Redpanda
    participant I as inventory
    participant P as payments
    participant LP as LegacyPay
    C->>O: POST /api/orders
    O->>O: order PENDING + OrderPlaced (outbox, one tx)
    O-->>C: 202 PENDING
    O--)K: OrderPlaced
    K--)I: reserve all lines → StockReserved
    K--)P: StockReserved
    P->>LP: charge via ACL
    P--)K: PaymentCaptured
    K--)O: order CONFIRMED → OrderConfirmed
    K--)I: reserved → sold
```

More in [`docs/diagrams`](docs/diagrams): context, migration flow, saga with compensation, deployment, CI.
</details>

## The migration in five tags

```mermaid
flowchart LR
    p0["<b>phase-0-monolith</b><br/>facade in front<br/>100% monolith"] --> p1["<b>phase-1-catalog</b><br/>Go catalog · backfill · ACL<br/>10% → 50% → 100%"]
    p1 --> p2["<b>phase-2-inventory</b><br/>Go inventory · Redpanda<br/>outbox · saga · contracts"]
    p2 --> p3["<b>phase-3-orders</b><br/>Python orders<br/>monolith = payments"]
    p3 --> p4["<b>phase-4-services</b><br/>Python payments · ACL<br/>monolith deleted"]
```

| Tag | What changes | Details |
|---|---|---|
| `phase-0-monolith` | Gateway facade and telemetry baseline; nothing moves | [phase 0](docs/phases/phase-0.md) |
| `phase-1-catalog` | Catalog → Go service with its own DB; traffic shifted by weight in three commits | [phase 1](docs/phases/phase-1.md) |
| `phase-2-inventory` | Inventory → Go; checkout becomes an event-driven saga (outbox, idempotent consumers) | [phase 2](docs/phases/phase-2.md) |
| `phase-3-orders` | Orders → Python service; the monolith shrinks to payments | [phase 3](docs/phases/phase-3.md) |
| `phase-4-services` | Payments → Python with a LegacyPay ACL; consumer-group hand-over; monolith deleted | [phase 4](docs/phases/phase-4.md) |

## On AWS (optional)

![Optional AWS deployment: EKS, RDS, MSK](docs/diagrams/aws.svg)

Same images and manifests; only the data layer changes (RDS instead of CloudNativePG, MSK instead of
Redpanda). CI validates the Terraform but never applies it. Steps and costs are in [docs/aws.md](docs/aws.md).

## Quick start

**Prerequisites** (pinned in [`versions.env`](versions.env)): Docker, kind `v0.31.0`, kubectl `v1.34`,
helm `v3.22`, python3 ≥ 3.12, make. About 6 GB of free memory for the cluster.

```bash
git clone https://github.com/mohammedusamakazi/muk-platform-modernization.git
cd muk-platform-modernization

make up      # kind cluster → platform → build and load images → deploy   (~10 min)
make smoke   # end-to-end tests through the gateway
make load    # 30 s k6 load test inside the cluster
make down    # delete everything
```

To deploy an earlier phase: `git checkout phase-2-inventory && make up && make smoke`.
Grafana, Jaeger and curl examples are in the [runbook](docs/runbook.md).

**No local cluster?** You don't need one: every pull request runs exactly these steps in
[GitHub Actions](.github/workflows/e2e-kind.yml), and a [weekly matrix](.github/workflows/phase-matrix.yml)
re-deploys every phase tag.

## What to look at

| If you have… | Look at |
|---|---|
| 2 minutes | `git diff phase-0-monolith phase-4-services -- deploy/gateway/routes.yaml`: the whole migration as routing changes |
| 5 minutes | the transactional outbox: [`services/orders/app/messaging/outbox.py`](services/orders/app/messaging/outbox.py), [`services/inventory/internal/messaging/outbox.go`](services/inventory/internal/messaging/outbox.go) |
| 5 minutes | reservations with a savepoint and SKU-ordered locks: [`services/inventory/internal/saga/saga.go`](services/inventory/internal/saga/saga.go) |
| 5 minutes | anti-corruption layers: [`services/payments/app/acl/legacypay.py`](services/payments/app/acl/legacypay.py), and `git show phase-1-catalog:monolith/app/catalog_acl.py` |
| 5 minutes | the consumer-group hand-over that prevents double charges: [`services/payments/app/main.py`](services/payments/app/main.py) and [phase 4](docs/phases/phase-4.md) |
| 10 minutes | phase-aware smoke tests (routing, saga, compensation, one trace across services): [`tests/smoke`](tests/smoke) |
| 10 minutes | event contracts and their tests: [`contracts/events`](contracts/events) |
| a running cluster | Grafana "MUK · Service overview" (the "who serves each route" panel) and Jaeger traces tagged `order.id` |

## Design decisions

| # | Decision |
|---|---|
| [0001](docs/adr/0001-strangler-fig-over-big-bang.md) | Strangler fig instead of a big-bang rewrite |
| [0002](docs/adr/0002-gateway-api-as-strangler-facade.md) | Gateway API (Envoy Gateway) as the facade; weights for reads, cut-overs for writes |
| [0003](docs/adr/0003-extraction-order.md) | Extraction order: catalog → inventory → orders → payments |
| [0004](docs/adr/0004-database-per-service-and-backfill.md) | Database per service, idempotent backfills, frozen legacy tables |
| [0005](docs/adr/0005-transactional-outbox.md) | Transactional outbox with a polling relay (CDC deferred) |
| [0006](docs/adr/0006-choreographed-saga.md) | Choreographed saga with compensation |
| [0007](docs/adr/0007-redpanda-event-bus.md) | Redpanda (Kafka API); MSK on AWS |
| [0008](docs/adr/0008-anti-corruption-layers.md) | Anti-corruption layers at every model boundary |
| [0009](docs/adr/0009-contract-tests-json-schema.md) | Contract tests with JSON Schema in the repo |
| [0010](docs/adr/0010-opentelemetry-from-phase-0.md) | OpenTelemetry and metrics from phase 0 |
| [0011](docs/adr/0011-kind-in-ci-eks-optional.md) | kind in CI as the source of truth; EKS optional |
| [0012](docs/adr/0012-languages-and-shared-code.md) | Go and Python; copy plumbing, don't share it |

## Proven in CI

Every change deploys the whole system to a fresh Kubernetes cluster on GitHub's runners and tests it
through the gateway, exactly as a customer would. From the `e2e (kind)` run on `main` on 6 December 2026:

| Check | Result |
|---|---|
| Deploy | gateway, 4 services, LegacyPay, 4 PostgreSQL clusters, Redpanda and the observability stack up on a fresh kind cluster |
| End-to-end tests | **7 of 7 passed**: routing per phase, product detail and 404, checkout confirms and takes stock, out-of-stock cancels, a declined payment cancels and releases stock, unknown SKU rejected, one trace across all services |
| Load test (k6, in-cluster, 30 s) | **4,410 requests, 0% errors, p95 2.4 ms** |
| Every migration phase | the phase matrix deploys and tests all five tags, `phase-0-monolith` to `phase-4-services` |
| Each service | lint, unit and contract tests, image build, Trivy scan, SPDX SBOM |

The latest results are always in the [`e2e (kind)` runs](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/e2e-kind.yml)
and the [phase matrix](https://github.com/mohammedusamakazi/muk-platform-modernization/actions/workflows/phase-matrix.yml).

## CI

| Workflow | Trigger | What it proves |
|---|---|---|
| `ci / <service>` | changes to that service or to `contracts/` | lint, unit and contract tests (against real PostgreSQL), image build, Trivy scan (fails on fixable HIGH/CRITICAL), SPDX SBOM |
| `e2e (kind)` | every PR and push to `main` | the whole system deploys, and checkout, compensation, routing and tracing work through the gateway |
| `phase matrix` | weekly, manual | every phase tag still deploys and passes |
| `terraform` | changes to `infra/` | `fmt`, `validate`, `tflint`, `checkov` (no AWS account needed, nothing applied) |
| `diagrams` | changes to `docs/diagrams/` | Mermaid sources render |
| `release images` | `main` and phase tags | images published to GHCR for the optional AWS deployment |

## What I'd do in production

The short version (the full list is in [docs/production.md](docs/production.md)):
- GitOps with Argo CD and automated canary analysis (next project: [muk-delivery-platform](https://github.com/mohammedusamakazi/muk-delivery-platform)).
- Per-service RDS instances with IAM auth; Debezium CDC instead of a polling relay; a reverse sync so
  write-path cut-overs can roll back without losing data.
- MSK with replication, TLS and IAM; a schema registry with compatibility rules; dead-letter topics.
- Signed images and admission policies, NetworkPolicies, mTLS, and secrets from Secrets Manager.
- SLOs and burn-rate alerts per route; alerts on orders stuck in `PENDING` and on consumer lag.

## Repository layout

```
├── services/            catalog (Go) · inventory (Go) · orders (Python) · payments (Python)
├── legacypay/           simulated third-party card gateway
├── contracts/events/    JSON Schemas + canonical examples for every event
├── deploy/
│   ├── apps/ data/      Kustomize bases: workloads, CNPG clusters, Redpanda
│   ├── gateway/         Gateway + HTTPRoute: the strangler dial
│   ├── monitoring/      PodMonitor + Grafana dashboard
│   ├── overlays/        kind (CI and local) · aws (optional)
│   └── platform/        Helm values, Jaeger, OTel Collector
├── infra/aws/           Terraform: VPC, EKS, RDS, MSK (optional, validated in CI)
├── tests/smoke/ load/   phase-aware end-to-end tests, k6
├── docs/                architecture, concepts, tech stack, use cases, ADRs, phases, runbook, production, AWS, diagrams
└── scripts/ Makefile    one command per step
```

---

Built by **Mohammed Usama Kazi** · Forward Deployed Engineer (AI) · DevOps and platform engineering ·
[LinkedIn](https://www.linkedin.com/in/mohammedusamakazi) · [GitHub](https://github.com/mohammedusamakazi)

Released under the [MIT License](LICENSE).
