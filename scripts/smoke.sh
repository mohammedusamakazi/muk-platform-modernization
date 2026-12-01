#!/usr/bin/env bash
# Runs the end-to-end smoke tests through the gateway, exactly as a client would.
source "$(dirname "$0")/lib.sh"
trap stop_port_forwards EXIT

venv="$ROOT/.venv-smoke"
if [[ ! -x "$venv/bin/pytest" ]]; then
  log "create smoke-test virtualenv"
  python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet -r "$ROOT/tests/smoke/requirements.txt"
fi

port_forward envoy-gateway-system "$(gateway_service)" 8080 80
port_forward observability jaeger 16686 16686
wait_http http://localhost:8080/api/products
wait_http http://localhost:16686/

log "smoke tests"
BASE_URL=http://localhost:8080 JAEGER_URL=http://localhost:16686 \
  "$venv/bin/pytest" "$ROOT/tests/smoke" -v
