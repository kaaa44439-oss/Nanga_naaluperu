#!/usr/bin/env bash
# Creates or updates the APISIX routes. Run from anywhere in the repo on the server.
set -euo pipefail
cd "$(dirname "$0")/.."

KEY=$(grep '^ADMIN_KEY=' .env | cut -d= -f2-)
[ -n "$KEY" ] || { echo "ADMIN_KEY is empty in .env"; exit 1; }
APISIX=$(docker compose --profile gateway ps -q apisix)
[ -n "$APISIX" ] || { echo "APISIX is not running"; exit 1; }

i=1
for route in accounts:accounts-service:8000 content:content-service:4002 \
             progress:progress-api:8000 social:social-service:3004; do
  IFS=: read -r name host port <<< "$route"
  # curl runs in a temporary container sharing APISIX's network (its image has no curl)
  docker run --rm --network "container:$APISIX" curlimages/curl:8.11.1 \
    --fail-with-body -sS -o /dev/null -w "$name: %{http_code}\n" \
    -X PUT "http://127.0.0.1:9180/apisix/admin/routes/$i" \
    -H "X-API-KEY: $KEY" \
    -d "{\"uri\":\"/$name/*\",\"enable_websocket\":true,\"plugins\":{\"proxy-rewrite\":{\"regex_uri\":[\"^/$name/(.*)\",\"/\$1\"]}},\"upstream\":{\"type\":\"roundrobin\",\"nodes\":{\"$host:$port\":1}}}"
  i=$((i+1))
done
