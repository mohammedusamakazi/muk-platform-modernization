# Tech stack: what I chose, why, and why not the alternatives

Every choice here was judged on the same four questions:

1. **Does it teach the pattern clearly?** A reviewer should understand the code in minutes.
2. **Does it run on a free GitHub runner?** The whole system deploys in CI on every pull request.
3. **Does it map to a real production service?** Nothing here is a toy that would be thrown away.
4. **Is it vendor-neutral where it matters?** Open standards first (Gateway API, OpenTelemetry, Kafka protocol).

The ADRs in [`docs/adr`](adr) record the decisions formally. This page is the quick comparison.

---

## At a glance

| Layer | Chosen | One-line reason |
|---|---|---|
| Strangler facade | **Envoy Gateway** (Kubernetes Gateway API) | Weighted routes in plain YAML, portable standard |
| Read-heavy services | **Go 1.26** | Small static binaries, fast cold start, cheap to scale |
| Workflow services | **Python 3.12 + FastAPI** | Readable business logic, same stack as the monolith |
| Databases | **PostgreSQL 16**, one per service | Strong transactions for the outbox, boring and reliable |
| Postgres on Kubernetes | **CloudNativePG** | Real operator, creates the credentials secret for us |
| Event bus | **Redpanda** (Kafka API) | Kafka semantics in one light binary, swaps to Amazon MSK |
| Reliable publishing | **Transactional outbox + polling relay** | No lost or phantom events, about 80 lines per language |
| Cross-service workflow | **Choreographed saga** | No central coordinator to build or operate |
| Contract tests | **JSON Schema** in the repo | Works the same in Go and Python, no extra infrastructure |
| Tracing | **OpenTelemetry → Collector → Jaeger** | Vendor-neutral, one trace across HTTP and Kafka |
| Metrics | **Prometheus + Grafana** (kube-prometheus-stack) | The default in the Kubernetes world |
| Packaging | **Kustomize** overlays | Same base for kind and AWS, no templating language |
| Local / CI cluster | **kind** | Runs inside Docker on a GitHub runner, starts in about a minute |
| CI | **GitHub Actions** | Where the code lives, free for public repos |
| Supply chain | **Trivy + Syft (SPDX SBOM)** | Scan and bill of materials for every image |
| Cloud (optional) | **AWS: EKS, RDS, MSK** via **Terraform** | Managed equivalents of every in-cluster piece |

---

## Strangler facade: Envoy Gateway on the Gateway API

| Option | Verdict | Why |
|---|---|---|
| **Envoy Gateway (Gateway API)** ✅ | chosen | `HTTPRoute` weights are part of the standard, so `90/10 → 50/50 → 0/100` is a three-line diff a reviewer can read. Envoy is the proxy behind most modern gateways. |
| Ingress-NGINX | not chosen | Canary splitting relies on implementation-specific annotations; the Ingress API itself cannot express weights. |
| Istio / Linkerd service mesh | not chosen | A mesh solves east-west traffic, mTLS and retries. Here we only need north-south routing; a mesh would double the moving parts. |
| Kong / Traefik | fine alternatives | Both support Gateway API. Envoy Gateway is the CNCF reference implementation with the fewest extras. |
| AWS API Gateway / ALB rules | not chosen | Ties the migration to one cloud and cannot run in kind. On AWS, Envoy Gateway simply sits behind a load balancer. |

## Languages: Go for some services, Python for others

| Option | Verdict | Why |
|---|---|---|
| **Go** for catalog and inventory ✅ | chosen | Catalog is the hot read path and inventory runs concurrent reservations with a long-lived Kafka consumer. Go gives a 15 MB distroless image and predictable latency. |
| **Python + FastAPI** for orders and payments ✅ | chosen | Workflow logic where readability matters most. It is also the monolith's language, so moving code out is cheap; that is how real migrations usually start. |
| One language everywhere | not chosen | Simpler, but it hides the point: once services are independent, each can use the right tool. |
| Java / Spring Boot | fine alternative | Very common in enterprises, with excellent Kafka support. Heavier images and slower start, and more code to read for a reviewer. |
| Node.js | fine alternative | Good for I/O-heavy APIs. No advantage over FastAPI for this domain. |

## Data: PostgreSQL, one database per service, run by CloudNativePG

| Option | Verdict | Why |
|---|---|---|
| **PostgreSQL** ✅ | chosen | The outbox needs real ACID transactions plus `FOR UPDATE SKIP LOCKED`. Postgres does both and is what most monoliths already run. |
| **CloudNativePG operator** ✅ | chosen | One `Cluster` YAML per service; it writes a `<name>-app` secret with the connection URI, which the apps read directly. On AWS the same secret name is filled from RDS. |
| Bitnami / plain StatefulSet | not chosen | Hand-written StatefulSets skip what an operator gives (failover, credentials, backups), and Bitnami's free images changed their distribution in 2025. |
| One shared database, schema per service | not chosen | Cheaper, but it keeps the coupling we are trying to remove: nothing stops a cross-schema join. |
| MongoDB / DynamoDB | not chosen | The domain is relational (orders, lines, reservations) and the outbox depends on multi-row transactions. |

## Event bus: Redpanda (Kafka protocol)

| Option | Verdict | Why |
|---|---|---|
| **Redpanda** ✅ | chosen | Speaks the Kafka protocol, so clients are standard Kafka libraries. A single binary with no ZooKeeper, light enough for a CI runner. |
| Apache Kafka | equivalent in production | Same protocol. On AWS we use **Amazon MSK**, which is managed Kafka, with no code change. |
| RabbitMQ | not chosen | Excellent for work queues, but replaying history and strict per-key ordering are not its model. The saga depends on "all events for one order, in order". |
| AWS SNS + SQS | not chosen | Cloud-only (cannot run in kind), and FIFO queues limit throughput. A good fit for simpler fan-out cases. |
| Amazon Kinesis | not chosen | Cloud-only, and its client model is different from Kafka's. MSK keeps the code portable. |
| NATS JetStream | fine alternative | Light and fast, but less familiar to most reviewers and interviewers. |

## Reliability patterns

| Problem | Chosen | Not chosen, and why |
|---|---|---|
| "Save the order **and** publish the event" | **Transactional outbox** plus a polling relay | *Write to DB then Kafka:* a crash between the two loses or invents events. *Debezium CDC:* the best production answer, but it needs Kafka Connect to operate; noted as the upgrade path. |
| Kafka delivers some messages twice | **Idempotent consumers** (`processed_events` table) | *Exactly-once Kafka transactions:* only cover Kafka-to-Kafka, not the database write. |
| Checkout spans three databases | **Choreographed saga** with compensation | *Two-phase commit:* not supported across these systems, and it blocks. *Orchestrator (Temporal, Step Functions):* explicit and great for long flows, but one more system to run. Choreography is enough for 3–4 steps. |
| Foreign models leaking in | **Anti-corruption layers** | *Sharing the legacy model:* every new service would inherit LegacyPay's `"51"` codes and dollar decimals. |

## Contract testing: JSON Schema

| Option | Verdict | Why |
|---|---|---|
| **JSON Schema + canonical examples** ✅ | chosen | Producers validate what they emit; consumers parse the examples. Identical in Go and Python, with no broker or native libraries, and it runs in milliseconds in CI. |
| Pact (consumer-driven contracts) | planned, deferred | The gold standard for HTTP contracts across repos. For **event** contracts it needs the Pact FFI native library in every CI job. Worth it once services live in separate repositories. |
| Schema registry (Avro / Protobuf) | production upgrade | Enforces compatibility at publish time. It needs a registry service, which is overkill for one repository. |

## Observability: OpenTelemetry, Jaeger, Prometheus, Grafana

| Option | Verdict | Why |
|---|---|---|
| **OpenTelemetry SDKs + Collector** ✅ | chosen | One vendor-neutral standard for Go and Python. Services only know "send OTLP to the collector", so the backend can change without touching code. |
| **Jaeger** ✅ | chosen | The simplest trace UI to run, and its API lets the smoke tests check that one checkout produced one trace across all services. |
| Grafana Tempo | fine alternative | Better at scale and object-store backed; more setup. |
| AWS X-Ray / Datadog / New Relic | not chosen | Vendor lock-in and accounts needed. All of them accept OTLP, so switching later is a collector config change. |
| **Prometheus + Grafana** ✅ | chosen | The Kubernetes default. A `PodMonitor` picks up every service, and one dashboard shows "who serves each route" moving phase by phase. |

## Packaging and delivery

| Option | Verdict | Why |
|---|---|---|
| **Kustomize** for our apps ✅ | chosen | Plain YAML plus overlays (`kind`, `aws`). Reviewers read real manifests, not templates. It is also the input to Argo CD in the follow-up project. |
| **Helm** for third-party platform pieces ✅ | chosen | Envoy Gateway, CloudNativePG and kube-prometheus-stack ship official charts; pinned chart versions live in `versions.env`. |
| Helm for our own apps | not chosen | Templates add indirection for five small services with two environments. |

## Where it runs

| Option | Verdict | Why |
|---|---|---|
| **kind** in GitHub Actions ✅ | chosen | Real Kubernetes inside Docker, created and destroyed per CI run at no cost, and the same commands work on any laptop. |
| k3d / minikube | fine alternatives | Similar. kind is the tool Kubernetes itself uses for its own CI. |
| Docker Compose | not chosen | No Gateway API, no operators, no Kubernetes manifests to show. |
| **AWS EKS + RDS + MSK** (optional) ✅ | chosen | Managed versions of each in-cluster piece: CloudNativePG → RDS, Redpanda → MSK. Same images, a different overlay. |
| AWS ECS / Fargate | fine alternative | Simpler to operate than EKS, but the gateway, operators and manifests would not carry over from kind. |
| **Terraform** ✅ | chosen | The most widely used IaC tool, with mature community modules for VPC and EKS. |
| AWS CDK / Pulumi | fine alternatives | Real programming languages for infrastructure; Terraform is more common in platform teams. |

## CI and supply chain

| Option | Verdict | Why |
|---|---|---|
| **GitHub Actions** ✅ | chosen | Lives next to the code, free runners for public repos, and reusable workflows keep five service pipelines down to one definition. |
| **Trivy** ✅ | chosen | Fast image scanning with no account; fails the build on fixable HIGH/CRITICAL issues. |
| **Syft SBOM (SPDX)** ✅ | chosen | Every image ships with a bill of materials, increasingly required by customers and regulators. |
| Jenkins / GitLab CI | not chosen | Would need hosting (Jenkins) or a second platform (GitLab) for a GitHub-hosted project. |
