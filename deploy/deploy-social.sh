#!/usr/bin/env bash
# Runs on the EC2 server. Usage: deploy-social.sh <image>
set -euo pipefail
export HOME=/root
IMAGE="$1"
cd /opt/recallmind

[ -f social.env ] || { echo "Missing /opt/recallmind/social.env"; exit 1; }

# lets Docker pull from ECR with the server's IAM role
if ! command -v docker-credential-ecr-login >/dev/null; then
  apt-get update && apt-get install -y amazon-ecr-credential-helper
fi
mkdir -p /root/.docker
echo "{\"credHelpers\":{\"${IMAGE%%/*}\":\"ecr-login\"}}" > /root/.docker/config.json

rm -f previous.yml
[ -f docker-compose.override.yml ] && cp docker-compose.override.yml previous.yml
cat > docker-compose.override.yml <<YML
services:
  social:
    image: $IMAGE
    env_file: ./social.env
YML

if docker compose up -d --wait --wait-timeout 120 social; then
  echo "Deployed $IMAGE"
else
  echo "Deployment failed, rolling back"
  docker compose logs --tail=30 social
  if [ -f previous.yml ]; then cp previous.yml docker-compose.override.yml; else rm docker-compose.override.yml; fi
  docker compose up -d social
  exit 1
fi
