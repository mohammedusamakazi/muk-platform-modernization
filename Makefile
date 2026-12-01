# Northwind Goods: monolith-to-microservices migration.
# Prerequisites: Docker, kind, kubectl, helm, python3 (versions pinned in versions.env).

include versions.env
export

CLUSTER ?= northwind

.PHONY: help up cluster platform images deploy smoke load diagnose down

help: ## Show the available targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

up: cluster platform images deploy ## Create the kind cluster and deploy everything

cluster: ## Create a local kind cluster
	kind create cluster --name $(CLUSTER) --image $(KIND_NODE_IMAGE) --config deploy/kind/cluster.yaml --wait 120s

platform: ## Install gateway, Postgres operator and observability
	./scripts/install-platform.sh

images: ## Build all images and load them into kind
	./scripts/build-images.sh

deploy: ## Apply the kind overlay and wait for readiness
	./scripts/deploy.sh

smoke: ## Run end-to-end smoke tests through the gateway
	./scripts/smoke.sh

load: ## Run a short k6 load test inside the cluster
	./scripts/load.sh

diagnose: ## Print pods, events and logs (used by CI on failure)
	./scripts/diagnose.sh

down: ## Delete the kind cluster
	kind delete cluster --name $(CLUSTER)
