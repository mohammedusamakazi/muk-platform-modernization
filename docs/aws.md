# Optional: deploy to AWS

![Optional AWS deployment](diagrams/aws.svg)

CI never applies this. It costs real money (EKS control plane, NAT gateway, RDS, MSK: very roughly
**$0.60–0.80 per hour** in `ap-south-1`). **Destroy it when you are done.**

## Prerequisites
Terraform ≥ 1.9, AWS CLI v2 with credentials, kubectl, helm, jq, python3. Images are pulled from
GHCR (`release-images.yml` publishes them for the `phase-4-services` tag).

## Steps

```bash
cd infra/aws
cp terraform.tfvars.example terraform.tfvars        # adjust region / sizes
terraform init && terraform apply                   # EKS + RDS + MSK take 20-30 minutes
$(terraform output -raw configure_kubectl)
cd ../..

SKIP_CNPG=1 make platform                           # gateway + observability (no Postgres operator)
./scripts/aws-bootstrap.sh                          # per-service databases, secrets, MSK brokers
# MSK does not auto-create topics: create them once with rpk from a throwaway pod
kubectl -n northwind run create-topics --rm -i --restart=Never \
  --image=docker.redpanda.com/redpandadata/redpanda:v25.3.17 --command -- \
  rpk topic create orders.events inventory.events payments.events -p 3 -r 2 \
  -X brokers="$(terraform -chdir=infra/aws output -raw msk_bootstrap_brokers)"
kubectl apply -k deploy/overlays/aws
```

The gateway gets an AWS load balancer:

```bash
kubectl -n envoy-gateway-system get svc -l gateway.envoyproxy.io/owning-gateway-name=northwind
BASE_URL=http://<elb-hostname> .venv-smoke/bin/pytest tests/smoke -v
```

## Tear down

```bash
kubectl delete -k deploy/overlays/aws    # releases the load balancer first
cd infra/aws && terraform destroy
```

## Differences from kind

| | kind | AWS |
|---|---|---|
| Databases | CloudNativePG cluster per service | one RDS instance, one database per service |
| Events | Redpanda (single node) | Amazon MSK (2 brokers) |
| Images | built and loaded locally | `ghcr.io/mohammedusamakazi/northwind-*:phase-4-services` |
| Secrets `<svc>-db-app` | created by CloudNativePG | created by `scripts/aws-bootstrap.sh` |
