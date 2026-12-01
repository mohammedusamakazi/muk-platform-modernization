#!/usr/bin/env bash
# Runs a short k6 load test as a Job inside the cluster, against the gateway.
source "$(dirname "$0")/lib.sh"

target="http://$(gateway_service).envoy-gateway-system.svc.cluster.local"
kubectl -n "$NS" delete job k6-load --ignore-not-found
kubectl -n "$NS" create configmap k6-script \
  --from-file="$ROOT/tests/load/browse.js" --dry-run=client -o yaml | kubectl apply -f -

log "k6 $K6_VERSION against $target"
kubectl -n "$NS" apply -f - <<YAML
apiVersion: batch/v1
kind: Job
metadata:
  name: k6-load
spec:
  backoffLimit: 0
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: k6
          image: grafana/k6:$K6_VERSION
          args: ["run", "/scripts/browse.js"]
          env:
            - { name: BASE_URL, value: "$target" }
          volumeMounts:
            - { name: scripts, mountPath: /scripts }
      volumes:
        - name: scripts
          configMap: { name: k6-script }
YAML

for _ in $(seq 1 90); do
  succeeded="$(kubectl -n "$NS" get job k6-load -o jsonpath='{.status.succeeded}')"
  failed="$(kubectl -n "$NS" get job k6-load -o jsonpath='{.status.failed}')"
  [[ "$succeeded" == "1" || "$failed" == "1" ]] && break
  sleep 2
done
kubectl -n "$NS" logs job/k6-load
[[ "$succeeded" == "1" ]] || { echo "k6 thresholds failed" >&2; exit 1; }
