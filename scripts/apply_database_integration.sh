#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DB_CONTAINER="${DB_CONTAINER:-rental-estimator-db}"
DB_NAME="${DB_NAME:-rental_estimator}"
DB_USER="${DB_USER:-rental_user}"
BACKUP_DIR="$ROOT/backups"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="$BACKUP_DIR/rentscope_before_building_features_${TIMESTAMP}.dump"
MIGRATION="$ROOT/database/migrations/20261213_building_features_and_ml_view.sql"

if ! docker inspect "$DB_CONTAINER" >/dev/null 2>&1; then
  echo "ERROR: PostgreSQL container '$DB_CONTAINER' was not found."
  exit 1
fi
if [[ "$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER")" != "true" ]]; then
  echo "ERROR: PostgreSQL container '$DB_CONTAINER' is not running."
  exit 1
fi
if [[ ! -f "$MIGRATION" ]]; then
  echo "ERROR: Migration file not found: $MIGRATION"
  exit 1
fi

# Rebuild derived CSVs from the already-bundled raw data. This does not scrape.
python3 -m cleaning.main
python3 -m cleaning.prepare_modeling_dataset
python3 -m cleaning.import_to_db

cat <<EOF

This will now:
  1. Back up database '$DB_NAME' to:
     $BACKUP_FILE
  2. Apply an additive building-feature migration.
  3. Backfill building features from existing listing fields and URLs.
  4. Import the prepared monthly-rent dataset (15,368 rows in this build).

No table is dropped and no existing property/listing/price row is intentionally deleted.
EOF
read -r -p "Type APPLY to continue: " CONFIRM
if [[ "$CONFIRM" != "APPLY" ]]; then
  echo "Cancelled. No database changes were made."
  exit 0
fi

mkdir -p "$BACKUP_DIR"
echo "Creating PostgreSQL backup..."
docker exec "$DB_CONTAINER" pg_dump -Fc -U "$DB_USER" -d "$DB_NAME" > "$BACKUP_FILE"

if [[ ! -s "$BACKUP_FILE" ]]; then
  echo "ERROR: Backup file is empty. Migration/import stopped."
  exit 1
fi

echo "Applying additive migration..."
docker exec -i "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" < "$MIGRATION"

echo "Backfilling building features..."
DB_CONTAINER="$DB_CONTAINER" DB_NAME="$DB_NAME" DB_USER="$DB_USER" \
  python -m cleaning.backfill_building_features

echo "Importing prepared listings and price observations..."
DB_CONTAINER="$DB_CONTAINER" DB_NAME="$DB_NAME" DB_USER="$DB_USER" \
  python -m cleaning.import_to_db --apply

echo "Running read-only database audit..."
docker exec -i "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" < "$ROOT/database_readiness_audit_corrected.sql"

echo "\nIntegration steps completed. Backup: $BACKUP_FILE"
