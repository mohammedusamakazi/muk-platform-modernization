#!/usr/bin/env bash
# Dumps cluster state for a failed CI run. Never fails itself.
source "$(dirname "$0")/lib.sh"
set +e

log "pods (all namespaces)"
kubectl get pods -A -o wide
log "recent events in $NS"
kubectl -n "$NS" get events --sort-by=.lastTimestamp | tail -n 60
log "databases"
kubectl -n "$NS" get clusters.postgresql.cnpg.io
log "gateway and routes"
kubectl -n "$NS" get gateway,httproute -o wide
kubectl -n "$NS" describe httproute
for deployment in $(kubectl -n "$NS" get deployments -o name); do
  log "logs: $deployment"
  kubectl -n "$NS" logs "$deployment" --all-containers --tail=200
done
for job in $(kubectl -n "$NS" get jobs -o name); do
  log "logs: $job"
  kubectl -n "$NS" logs "$job" --tail=200
done
exit 0
