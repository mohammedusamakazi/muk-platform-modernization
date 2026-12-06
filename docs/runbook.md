# Runbook

## Deploy and verify (kind)

```bash
make up        # cluster + platform + images + deploy (about 8 to 12 minutes)
make smoke     # end-to-end tests through the gateway
make load      # 30 s k6 run inside the cluster, fails on p95 > 500 ms or > 1% errors
make down
```

Open the UIs (each in its own terminal):

```bash
kubectl -n monitoring port-forward svc/kps-grafana 3000:80          # user admin, password below
kubectl -n monitoring get secret kps-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
kubectl -n observability port-forward svc/jaeger 16686:16686
kubectl -n envoy-gateway-system port-forward \
  "svc/$(kubectl -n envoy-gateway-system get svc -l gateway.envoyproxy.io/owning-gateway-name=muk -o name | cut -d/ -f2)" 8080:80
```

Try a checkout:

```bash
curl -s -X POST localhost:8080/api/orders -H 'content-type: application/json' \
  -d '{"customer_id":"demo","items":[{"sku":"NW-1001","quantity":1}]}'
curl -s localhost:8080/api/orders/<order_id>
```

## Cut-over procedure (used for each write-path phase)

1. Deploy the new service **dark**: no route, consumers running with their own group ids.
2. Run the backfill; re-run it just before the switch (it is idempotent).
3. For payments: stop the monolith's consumers first, so the service inherits their consumer-group offsets.
4. Change the route in `deploy/gateway/routes.yaml`, apply, and watch the Grafana "who serves each route"
   panel plus the error-ratio panel for 15 minutes.
5. Freeze the old tables; delete them only when the monolith is retired.

## Rollback

| Phase | Rollback |
|---|---|
| 1 | Restore weights in `routes.yaml`. Instant and lossless (read-only). |
| 2–4 | Route back **and** re-sync the data written since the cut-over (reverse backfill). Without that, prefer fixing forward. |

## Fault injection (release-safety drills)

The catalog service has one deliberate failure switch, off by default:

| Setting | Effect |
|---|---|
| `FAULT_ERROR_RATE` (0 to 1, unset = 0) | That share of `/api/` requests returns HTTP 500. `/healthz` and `/metrics` are never affected, so probes keep passing and the errors show up in `http_requests_total{status="500"}`. |

It exists so a release pipeline can prove that a bad version is caught and rolled back on real
metrics. The follow-up project, [muk-delivery-platform](https://github.com/mohammedusamakazi/muk-delivery-platform),
sets it on a canary and checks that the canary is aborted automatically. The service logs a warning
at startup whenever it is on.

## Troubleshooting

| Symptom | Check | Likely cause / fix |
|---|---|---|
| Orders stuck in `PENDING` | `muk_outbox_pending` panel; `kubectl logs deploy/<svc>` for "relay pass failed" | Kafka unreachable. The relay retries by itself, and events are kept in the outbox. |
| Same, outbox empty | `kubectl -n muk exec redpanda-0 -- rpk group list` and `rpk group describe <group>` | Consumer lag, or a message retrying in a loop: look for "retrying" in the consumer's logs. |
| `RetryLater` in payments logs for a long time | Is `OrderPlaced` for that order in `orders.events`? | The orders relay is behind or down. |
| 503 `catalog unavailable` | `kubectl -n muk get pods -l app.kubernetes.io/name=catalog` | Catalog down. Orders cannot be priced, so checkout fails closed. |
| Pods `CreateContainerConfigError` | `kubectl -n muk get secrets` | The CNPG cluster is not ready yet, so the `<svc>-db-app` secret does not exist. |
| Smoke trace test fails, others pass | Jaeger UI, search by tag `order.id=<id>` | Spans dropped (collector restarting) or a header not propagated. Check `otel-collector` logs. |
| CI failed | the "Diagnose" step of the run | It prints pods, events, routes and the logs of every workload and job. |
