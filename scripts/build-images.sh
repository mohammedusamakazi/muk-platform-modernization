#!/usr/bin/env bash
# Builds every image in the repo and loads it into the kind cluster (no registry needed).
source "$(dirname "$0")/lib.sh"

for dir in monolith legacypay services/*; do
  [[ -f "$ROOT/$dir/Dockerfile" ]] || continue
  name="$(basename "$dir")"
  image="$IMAGE_PREFIX-$name:$IMAGE_TAG"
  log "build $image"
  docker build --tag "$image" "$ROOT/$dir"
  kind load docker-image "$image" --name "$CLUSTER"
done
