#!/usr/bin/env bash
# Deploy:    bash scripts/deploy.sh <image-tag>
# Roll back: bash scripts/deploy.sh <older-tag>   (images only, never the database)
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:?Usage: deploy.sh <image-tag>}"
REG=137474889564.dkr.ecr.ap-southeast-1.amazonaws.com
export PATH="$PATH:/snap/bin"

write_override() {
  cat > compose.override.yaml <<YML
services:
  accounts-service: { image: "$REG/recallmind-accounts:$1" }
  content-service: { image: "$REG/recallmind-content:$1" }
  progress-api: { image: "$REG/recallmind-progress:$1" }
  social-service: { image: "$REG/recallmind-social:$1" }
YML
}

release() {
  docker compose pull accounts-service content-service progress-api social-service &&
  docker compose --profile gateway up -d --no-build --wait --wait-timeout 180 &&
  docker compose --profile gateway restart apisix &&
  healthy
}

healthy() {
  sleep 15
  for s in accounts content progress social; do
    curl -fsS -o /dev/null "http://localhost:9080/$s/health" || { echo "$s is unhealthy"; return 1; }
  done
}

aws ecr get-login-password --region ap-southeast-1 | docker login -u AWS --password-stdin "$REG"
[ -f compose.override.yaml ] && cp compose.override.yaml compose.override.previous.yaml
write_override "$TAG"

if release; then
  echo "Deployed $TAG"
else
  echo "Deployment of $TAG failed"
  if [ -f compose.override.previous.yaml ]; then
    cp compose.override.previous.yaml compose.override.yaml
    release && echo "Rolled back to the previous images"
  fi
  exit 1
fi
