#!/usr/bin/env bash
# Creates the event topics (idempotent). Three partitions each; messages are keyed by order_id.
source "$(dirname "$0")/lib.sh"

for topic in orders.events inventory.events payments.events; do
  if kubectl -n "$NS" exec redpanda-0 -- rpk topic describe "$topic" >/dev/null 2>&1; then
    echo "topic $topic exists"
  else
    kubectl -n "$NS" exec redpanda-0 -- rpk topic create "$topic" --partitions 3 --replicas 1
  fi
done
kubectl -n "$NS" exec redpanda-0 -- rpk topic list
