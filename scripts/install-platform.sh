#!/usr/bin/env bash
# Installs the shared platform: Envoy Gateway, CloudNativePG, Prometheus + Grafana, Jaeger and the OTel Collector.
source "$(dirname "$0")/lib.sh"

log "Envoy Gateway $ENVOY_GATEWAY_VERSION"
helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm \
  --version "$ENVOY_GATEWAY_VERSION" \
  --namespace envoy-gateway-system --create-namespace \
  --wait --timeout 5m

if [[ "${SKIP_CNPG:-0}" != "1" ]]; then # on AWS, RDS replaces the in-cluster operator
  log "CloudNativePG chart $CNPG_CHART_VERSION"
  helm repo add cnpg https://cloudnative-pg.github.io/charts --force-update >/dev/null
  helm upgrade --install cnpg cnpg/cloudnative-pg \
    --version "$CNPG_CHART_VERSION" \
    --namespace cnpg-system --create-namespace \
    --wait --timeout 5m
fi

log "kube-prometheus-stack chart $KPS_CHART_VERSION"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update >/dev/null
helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --version "$KPS_CHART_VERSION" \
  --namespace monitoring --create-namespace \
  --values "$ROOT/deploy/platform/kube-prometheus-stack.values.yaml" \
  --wait --timeout 10m

log "Jaeger + OpenTelemetry Collector"
kubectl apply -k "$ROOT/deploy/platform/observability"
kubectl -n observability rollout status deployment/jaeger --timeout=5m
kubectl -n observability rollout status deployment/otel-collector --timeout=5m
