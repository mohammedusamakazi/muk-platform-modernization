# 0007 · Redpanda (Kafka API) as the event bus

- **Status:** accepted
- **Date:** 2026-12-01

## Context
We need ordered, durable, replayable events per order; consumer groups; and something that runs on a
GitHub runner next to everything else.

## Decision
Use **Redpanda** in dev-container mode on kind: a single binary with the Kafka protocol, no ZooKeeper or
KRaft quorum to manage. Clients are standard Kafka clients (`confluent-kafka` in Python, `franz-go` in Go),
so the same code runs against **Amazon MSK** on AWS.

- Topics: `orders.events`, `inventory.events`, `payments.events` (3 partitions), keyed by `order_id`, so the
  events for one order stay in order.
- Consumer groups are named after the capability, not the process (`payments.orders-events`). That is what
  lets the payments service **inherit the monolith's offsets** in phase 4.

## Consequences
- Fast and light enough for CI.
- A single node with `emptyDir` storage is a demo setup; production needs replication factor 3, TLS and
  authentication.

## Alternatives considered
- **Apache Kafka:** same API, heavier to run on a runner.
- **RabbitMQ:** great for work queues, but replay and per-key ordering are not its model.
- **NATS JetStream:** light and capable, but less familiar to most reviewers.
