#!/usr/bin/env bash
set -euo pipefail

image=$1
container=$(docker run --detach --publish 127.0.0.1::8000 --env REQUIRE_MONGO=false "$image")
trap 'docker rm -f "$container" >/dev/null' EXIT
endpoint="http://$(docker port "$container" 8000/tcp)"

for attempt in {1..20}; do
    if curl --fail --silent --max-time 2 "$endpoint/health" >/dev/null; then
        curl --fail --silent --show-error "$endpoint/openapi.json" >/dev/null
        exit 0
    fi
    sleep 1
done
docker logs "$container" >&2
exit 1
