# Shared helpers for the scripts in this folder. Source it, don't run it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# versions.env holds only KEY=value lines and comments, so it can be sourced directly
# (process substitution would silently load nothing in the bash 3.2 that macOS ships).
set -a
# shellcheck disable=SC1091
source "$ROOT/versions.env"
set +a

NS=muk
CLUSTER="${CLUSTER:-muk}"
PF_PIDS=()

log() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# Name of the Service that Envoy Gateway created for the `muk` Gateway.
gateway_service() {
  kubectl -n envoy-gateway-system get svc \
    -l "gateway.envoyproxy.io/owning-gateway-name=muk,gateway.envoyproxy.io/owning-gateway-namespace=$NS" \
    -o jsonpath='{.items[0].metadata.name}'
}

# port_forward <namespace> <service> <local-port> <remote-port>
port_forward() {
  kubectl -n "$1" port-forward "svc/$2" "$3:$4" >"${TMPDIR:-/tmp}/port-forward-$2.log" 2>&1 &
  PF_PIDS+=("$!")
}

stop_port_forwards() {
  if ((${#PF_PIDS[@]})); then kill "${PF_PIDS[@]}" 2>/dev/null || true; fi
}

# wait_http <url> [attempts]
wait_http() {
  local attempts="${2:-60}"
  for _ in $(seq 1 "$attempts"); do
    if curl -fsS -o /dev/null "$1"; then return 0; fi
    sleep 2
  done
  echo "timed out waiting for $1" >&2
  return 1
}
