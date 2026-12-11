#!/usr/bin/env bash
# Build and (re)start RentScope on one EC2 instance. Run on each instance:
#   cd /opt/rentscope && ./deploy/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo "Create .env first (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_SSLMODE)"; exit 1; }
git pull --ff-only
docker compose -f docker-compose.app.yml up -d --build
docker image prune -f >/dev/null

echo "Waiting for the API…"
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8080/api/health; then echo; exit 0; fi
  sleep 3
done
echo "API did not become healthy; check: docker compose -f docker-compose.app.yml logs backend"
exit 1
