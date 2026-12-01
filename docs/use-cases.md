# Where this applies in the real world

Northwind Goods is made up, but its problems are common. The same playbook (facade, one
capability at a time, database per service, events with an outbox, sagas, anti-corruption layers)
applies whenever a working system has become too coupled to change safely.

## Typical situations

| Situation | Pain today | What from this repo helps |
|---|---|---|
| **Retail and e-commerce peak events** (sales, holidays) | Product browsing and checkout scale together, and one slow dependency stalls everything. | Extract the read-heavy catalog first and scale it alone (phase 1). Checkout no longer holds locks while waiting on payments (phase 2). |
| **Payments and fintech: changing provider** | Provider codes and formats are spread across the codebase, so a switch is a rewrite. | An anti-corruption layer keeps every provider detail in one module (`acl/legacypay.py`). |
| **Teams blocking each other** | Every release ships every team's changes together, so one bug delays everyone. | Separate services, pipelines and databases: each team deploys on its own schedule. |
| **Compliance and data isolation** (PCI, PII) | Sensitive data sits in a shared database every module can read. | Database per service puts payment data in one place with its own access rules, which narrows audit scope. |
| **Cloud migration** | Lift-and-shift copies the same coupling into the cloud. | Kustomize overlays: the same services run on kind and on AWS (EKS, RDS, MSK) with only the data layer swapped. |
| **Legacy system with a vendor dependency** | The old system talks to an external party you cannot change. | The phase-4 approach: wrap it, translate it, and hand over consumer groups without double-processing. |

## How the same design maps to AWS

| Concern | In this repo (kind) | On AWS |
|---|---|---|
| Kubernetes | kind | **Amazon EKS** |
| Strangler facade | Envoy Gateway | Envoy Gateway behind a **Network/Application Load Balancer** |
| Service databases | CloudNativePG | **Amazon RDS for PostgreSQL** (or Aurora) |
| Event bus | Redpanda | **Amazon MSK** (managed Kafka) |
| Images | built in CI | **GHCR** (or Amazon ECR) |
| Secrets | operator-generated | **AWS Secrets Manager** (RDS master secret today; External Secrets in production) |
| Tracing and metrics | Jaeger, Prometheus, Grafana | the same, or **AWS X-Ray / Amazon Managed Prometheus / Amazon Managed Grafana** through the same OpenTelemetry Collector |

See [aws.md](aws.md) for the Terraform and the deployment steps.

## When **not** to do this

Microservices are a cost, not a goal. Stay with a (well-structured) monolith when:

- **One small team** owns the whole product. The coordination problem microservices solve doesn't exist yet.
- **The domain is still changing fast.** Service boundaries drawn too early are expensive to move.
  Start with a modular monolith and clear module boundaries.
- **You don't have the platform basics:** CI/CD, observability, on-call. Distributed systems fail in
  distributed ways, and you need tracing (as this repo has from phase 0) before you split anything.
- **Strong consistency across everything is a hard requirement.** Sagas give *eventual* consistency;
  some domains (e.g. a ledger's core) are better kept in one transactional database.

The strangler approach is useful even when you stop halfway: extracting only the one or two parts
that need independent scaling or release cycles is a perfectly good outcome.
