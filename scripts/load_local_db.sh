#!/usr/bin/env bash
# Load the team's cleaned dataset into the LOCAL PostgreSQL container
# (docker-compose.yml "db" service). Not for RDS: the database teammate
# manages the production database.
#
# Needs: docker compose, Python 3 with psycopg, and
#        data/processed/yerevan_rentals_modeling.csv
set -euo pipefail
cd "$(dirname "$0")/.."

CSV=data/processed/yerevan_rentals_modeling.csv
[ -f "$CSV" ] || { echo "Missing $CSV (ask the cleaning owner for it)"; exit 1; }
set -a; source .env; set +a

[[ "$POSTGRES_DB" == rentscope_schema_test ]] || exit 1
docker compose up -d db
echo "Waiting for the database…"
until docker compose exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; do sleep 2; done

psql_db() { docker compose exec -T db psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"; }

if [ "$(psql_db -Atc "select to_regclass('public.listings') is not null")" != "t" ]; then
  echo "Applying database/schema_corrected.sql"
  psql_db < database/schema_corrected.sql
fi

# schema_corrected.sql now seeds these itself; kept for databases created
# before that, where it is a no-op.
psql_db <<'SQL'
INSERT INTO sources (name, base_url) VALUES
  ('List.am', 'https://www.list.am'),
  ('Kvartal.am', 'https://kvartal.am'),
  ('WSE.am', 'https://wse.am')
ON CONFLICT (name) DO NOTHING;
INSERT INTO currencies (currency_code, name, symbol) VALUES ('RUB', 'Russian Ruble', '₽')
ON CONFLICT (currency_code) DO NOTHING;
SQL

# Bring an older local database up to the current schema.
psql_db < database/migrations/001_price_history_and_rent_limits.sql

psql_db < database/migrations/20261213_building_features_and_ml_view.sql
if [ "$(psql_db -Atc "select count(*) from listings")" = "0" ]; then
  echo "Importing listings with cleaning/import_to_db.py"
  DB_NAME="$POSTGRES_DB" DB_USER="$POSTGRES_USER" DB_PASSWORD="$POSTGRES_PASSWORD" DB_HOST=127.0.0.1 python3 cleaning/import_to_db.py --apply
else
  echo "Listings already present; skipping import."
fi
psql_db -Atc "select 'listings: ' || count(*) || ', with area: ' || count(area_sqm) from listings l join properties p using (property_id)"
