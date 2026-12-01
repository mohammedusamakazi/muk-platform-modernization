# 0002 · Gateway API (Envoy Gateway) with weighted routes as the strangler facade

- **Status:** accepted
- **Date:** 2026-12-01

## Context
The facade must route by path, split traffic by weight, be declarative (reviewable in a PR), and not
lock us into one vendor.

## Decision
Use the Kubernetes **Gateway API** (`Gateway` + `HTTPRoute`) implemented by **Envoy Gateway**.
[`deploy/gateway/routes.yaml`](../../deploy/gateway/routes.yaml) has one rule per capability, so moving a
route is a one-line diff:

```yaml
- matches: [{ path: { type: PathPrefix, value: /api/products } }]
  backendRefs:
    - { name: monolith, port: 8000, weight: 90 }
    - { name: catalog, port: 8080, weight: 10 }
```

**How each route moves depends on who writes the data:**

| Route | How it moved | Why |
|---|---|---|
| `/api/products` | 10% → 50% → 100% (three commits) | Read-only, and both backends read from the same owner (the monolith via its ACL), so a split is safe. |
| `/api/stock`, `/api/orders`, `/api/payments` | single cut-over | One writer per record. Splitting writes between two owners would split the data. |

## Consequences
- Every backend sets `x-served-by`, so smoke tests and the Grafana "who serves each route" panel prove
  where traffic went.
- Gateway API is portable: the same routes work with other conformant implementations.
- A header-based canary for write paths (`x-canary: orders`) is possible but needs both sides to share
  ownership through branch by abstraction. See [production notes](../production.md).

## Alternatives considered
- **Ingress-NGINX canary annotations:** annotation-driven and implementation-specific.
- **A service mesh (Istio/Linkerd):** more capability than needed for north-south routing.
- **Routing inside the monolith (proxying):** couples the facade to the thing being replaced.
