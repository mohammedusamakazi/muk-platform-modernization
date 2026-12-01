#!/usr/bin/env bash
# After `terraform apply` in infra/aws: creates one database per service on RDS,
# stores each connection URI as the `<service>-db-app` secret the apps expect
# (the same name CloudNativePG uses on kind), and records the MSK brokers.
# Requires: aws CLI, jq, kubectl pointed at the EKS cluster.
source "$(dirname "$0")/lib.sh"

tf() { terraform -chdir="$ROOT/infra/aws" output -raw "$1"; }
region="$(tf region)"
host="$(tf rds_endpoint)"
secret_arn="$(tf rds_master_secret_arn)"
brokers="$(tf msk_bootstrap_brokers)"

creds="$(aws secretsmanager get-secret-value --region "$region" --secret-id "$secret_arn" \
  --query SecretString --output text)"
user="$(jq -r .username <<<"$creds")"
password="$(jq -r .password <<<"$creds")"
encoded="$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$password")"

kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
for db in catalog inventory orders payments; do
  log "database $db"
  kubectl -n "$NS" run "create-db-$db" --rm -i --restart=Never --image=postgres:16.16 \
    --env="PGPASSWORD=$password" -- \
    psql "host=$host user=$user dbname=postgres sslmode=require" \
    -c "CREATE DATABASE $db" || echo "(database $db already exists)"
  kubectl -n "$NS" create secret generic "$db-db-app" \
    --from-literal=uri="postgresql://$user:$encoded@$host:5432/$db?sslmode=require" \
    --dry-run=client -o yaml | kubectl apply -f -
done

log "MSK brokers -> deploy/overlays/aws/msk.local.env"
echo "KAFKA_BOOTSTRAP_SERVERS=$brokers" >"$ROOT/deploy/overlays/aws/msk.local.env"
echo "Next: SKIP_CNPG=1 make platform && kubectl apply -k deploy/overlays/aws"
