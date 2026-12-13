# RentScope building-type and ML integration

## Feature contract

The model uses all of these separate signals:

- `building_type`: combined ML-facing category. If `is_new_build` is true and a material is known, values include `New Build - Stone Building` and `New Build - Monolithic Building`. If the material is unknown, the value is `New Build`.
- `construction_type`: standardized material/type (`Stone`, `Monolithic`, `Panel`, `Brick`, `Mixed`, or `Other`).
- `is_new_build`: tri-state boolean; unknown remains unknown, not false.
- `renovation_condition`: normalized condition where explicit evidence exists.

The original Armenian/source value is retained in `construction_type_raw` and the raw source files are not modified.

## Rebuild the processed/model datasets (no scraping)

```bash
python -m cleaning.main
python -m cleaning.prepare_modeling_dataset
python -m cleaning.import_to_db
```

The last command is a dry run by default. It validates the generated modeling file and does not connect to PostgreSQL.

The modeling builder uses the project's existing AMD reference-rate table dated `2026-12-04`. Those are the package's configured rates; replace them only when a newly verified CBA rate table is available.

## Existing PostgreSQL database

1. Back up the database first.
2. Apply the additive migration:

```bash
docker exec -i rental-estimator-db psql -U rental_user -d rental_estimator < database/migrations/20261213_building_features_and_ml_view.sql
```

3. Backfill features using listing title, description, URL slug, and existing structured construction type:

```bash
python -m cleaning.backfill_building_features
```

4. Run the read-only database audit and inspect building-type coverage.
5. Only after reviewing the audit, import the prepared dataset:

```bash
python -m cleaning.import_to_db --apply
```

The importer checks that the building-feature migration exists before making any writes. It uses the unique `(source_id, external_id)` listing key and `(listing_id, observed_at)` price key to avoid duplicate listing/price observations on reruns. It does not delete existing records.

## Train/evaluate the model

The analysis scripts now read `data/processed/yerevan_rentals_modeling.csv`, whose target is normalized to AMD. Set `MODEL_DATA_SOURCE=postgres` only after the migration and import have completed; the PostgreSQL view exposes the same feature set and AMD target.

The model's categorical preprocessing one-hot encodes `building_type`, `construction_type`, `is_new_build`, and `renovation_condition`. The model learns price relationships from observed records; no fixed premium is assigned to any building type.

## Inference helper

`ml-engine/predict.py` provides `predict_monthly_rent(payload)`. It accepts the construction type and new-build status, derives the combined `building_type`, and returns the predicted monthly rent in AMD. For example, `construction_type="քարե շենք"` and `is_new_build=True` become `New Build - Stone Building`.

The helper loads `models/extra_trees.joblib`. It is a prediction helper, not an HTTP endpoint; the backend API in this package is currently empty and needs a separate API integration before the website can call it.

## One-command local database integration

After installing `requirements.txt`, the following script rebuilds the processed files from bundled raw data (without scraping), validates the import file, asks for explicit `APPLY` confirmation, creates a PostgreSQL custom-format backup, applies the migration, backfills existing properties, imports the 15,368 monthly-rent rows, and runs the read-only audit:

```bash
bash scripts/apply_database_integration.sh
```

Defaults match the verified local setup (`rental-estimator-db`, database `rental_estimator`, user `rental_user`). Override with `DB_CONTAINER`, `DB_NAME`, and `DB_USER` if those values differ. The script stops if the backup fails or the container is unavailable.
