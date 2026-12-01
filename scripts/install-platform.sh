#!/usr/bin/env bash
# Installs the shared platform: Envoy Gateway, CloudNativePG, Prometheus + Grafana, Jaeger and the OTel Collector.
source "$(dirname "$0")/lib.sh"

# Chart downloads occasionally fail on CI runners; try each install up to 3 times.
retry() {
  local n
  for n in 1 2 3; do
    "$@" && return 0
    echo "attempt $n failed: $*" >&2
    sleep $((n * 10))
  done
  return 1
}

log "Envoy Gateway $ENVOY_GATEWAY_VERSION"
retry helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm \
  --version "$ENVOY_GATEWAY_VERSION" \
  --namespace envoy-gateway-system --create-namespace \
  --wait --timeout 5m

if [[ "${SKIP_CNPG:-0}" != "1" ]]; then # on AWS, RDS replaces the in-cluster operator
  log "CloudNativePG chart $CNPG_CHART_VERSION"
  retry helm repo add cnpg https://cloudnative-pg.github.io/charts --force-update >/dev/null
  retry helm upgrade --install cnpg cnpg/cloudnative-pg \
    --version "$CNPG_CHART_VERSION" \
    --namespace cnpg-system --create-namespace \
    --wait --timeout 5m
fi

log "kube-prometheus-stack chart $KPS_CHART_VERSION"
retry helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update >/dev/null
retry helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --version "$KPS_CHART_VERSION" \
  --namespace monitoring --create-namespace \
  --values "$ROOT/deploy/platform/kube-prometheus-stack.values.yaml" \
  --wait --timeout 10m

log "Jaeger + OpenTelemetry Collector"
kubectl apply -k "$ROOT/deploy/platform/observability"
kubectl -n observability rollout status deployment/jaeger --timeout=5m
kubectl -n observability rollout status deployment/otel-collector --timeout=5m
