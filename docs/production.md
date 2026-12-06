# What I'd do in production

This repository optimises for being **cloneable, deployable in CI and readable in an hour**. A real
migration would change the following.

## Delivery and runtime
- **GitOps:** Argo CD with promotion by pull request and Argo Rollouts canaries gated on Prometheus
  analysis. This is the follow-up project, [muk-delivery-platform](https://github.com/mohammedusamakazi/muk-delivery-platform).
- **Supply chain:** sign images (cosign), verify signatures at admission (Kyverno), pin base images by digest
  and keep the SBOMs that CI already produces.
- **Several replicas** with PodDisruptionBudgets, HPA on RED metrics, topology spread and resource requests
  tuned from load tests.
- **Schema migrations** with Alembic (Python) / versioned SQL (Go, already in place) run as pre-deploy jobs,
  using expand → migrate → contract for zero-downtime changes. Today the Python services use `create_all`.

## Data
- A **separate RDS/Aurora instance per critical service** (payments, orders), each with its own
  credentials via IAM database authentication, plus PITR backups and Multi-AZ.
- **Reverse sync during cut-over windows**, so write paths can roll back without data loss (today a
  write-path rollback means fixing forward).
- **CDC (Debezium)** for the outbox instead of polling: lower latency and no polling load.
- **Archive and drop** the monolith's frozen tables after a retention period.

## Events
- Kafka/MSK with replication factor 3, `min.insync.replicas=2`, TLS and SASL/IAM auth, and ACLs per service.
- A **schema registry** (Avro or Protobuf) with backward-compatibility rules instead of JSON Schema in the
  repo. With separate repos, add consumer-driven contracts (Pact) or registry compatibility checks.
- **Dead-letter topics** for poison messages, with alerting, instead of retrying forever.
- An **orchestrated saga** (Temporal or a state machine) if checkout grows beyond a few steps, for explicit
  timeouts such as "cancel if payment does not answer in 10 minutes".

## Payments
- A real PSP behind the existing ACL, with idempotency keys, webhooks for asynchronous outcomes,
  reconciliation jobs and PCI scope kept out of these services.

## Security
- NetworkPolicies (default deny; only the gateway reaches the services; only the owning service reaches each database).
- mTLS between services (service mesh or Gateway API backend TLS).
- Secrets from AWS Secrets Manager via External Secrets Operator. Grafana signs in through SSO instead of its generated admin password.
- Review and fix the checkov findings that CI reports as information.

## Observability
- Tempo or a managed tracing backend with retention and tail-based sampling; Loki for logs, with trace ids
  in every log line.
- SLOs per route (e.g. checkout p95 and success ratio) with burn-rate alerts. Saga-level alerts for orders
  in `PENDING` longer than N minutes and for consumer lag.

## CI
- A manual, OIDC-authenticated `aws-e2e` workflow: `terraform apply` → deploy `overlays/aws` → smoke →
  `terraform destroy` (always).
- Remote Terraform state (S3 with native locking) and a committed provider lock file.
