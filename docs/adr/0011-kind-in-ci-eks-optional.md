# 0011 · kind in CI is the source of truth; AWS EKS is optional

- **Status:** accepted
- **Date:** 2026-12-01

## Context
Anyone (an interviewer, a reviewer) should be able to see the system work without an AWS account, and
nothing should depend on the author's laptop.

## Decision
- **GitHub Actions** creates a kind cluster on the runner for every PR, installs the platform, builds and
  loads the images, deploys, runs smoke and k6 tests through the gateway, and deletes the cluster.
  A weekly matrix does the same for every phase tag.
- The same `make up && make smoke` works locally for anyone with Docker and kind.
- **AWS** (`infra/aws`: VPC, EKS, RDS, MSK) is optional. CI runs `fmt`, `validate`, `tflint` and `checkov`
  on it but never applies it, so there are no cloud costs or credentials in CI.

## Consequences
- A green badge means the whole system was deployed and exercised, not just unit-tested.
- The AWS path is validated statically, not end to end. A manual, OIDC-authenticated apply-test-destroy
  workflow is the natural next step ([production notes](../production.md)).
