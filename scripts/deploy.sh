#!/usr/bin/env bash
# Applies the kind overlay and waits until every database, job and workload is ready.
source "$(dirname "$0")/lib.sh"

log "apply deploy/overlays/kind"
kubectl apply -k "$ROOT/deploy/overlays/kind"

log "wait for databases"
kubectl -n "$NS" wait --for=condition=Ready clusters.postgresql.cnpg.io --all --timeout=10m

if kubectl -n "$NS" get statefulset redpanda >/dev/null 2>&1; then
  log "wait for Redpanda and create topics"
  kubectl -n "$NS" rollout status statefulset/redpanda --timeout=5m
  "$ROOT/scripts/create-topics.sh"
fi

log "wait for workloads"
for deployment in $(kubectl -n "$NS" get deployments -o name); do
  kubectl -n "$NS" rollout status "$deployment" --timeout=10m
done

for job in $(kubectl -n "$NS" get jobs -o name); do
  log "wait for $job"
  kubectl -n "$NS" wait --for=condition=complete "$job" --timeout=10m
done

log "wait for the gateway"
# kind has no cloud load balancer, so the Gateway never gets an external address
# (Programmed stays False). Accepted + a ready Envoy proxy is what the tests need.
kubectl -n "$NS" wait --for=condition=Accepted gateway/northwind --timeout=5m
kubectl -n envoy-gateway-system wait --for=condition=Available deployment \
  -l "gateway.envoyproxy.io/owning-gateway-name=northwind" --timeout=5m
kubectl -n "$NS" get pods
