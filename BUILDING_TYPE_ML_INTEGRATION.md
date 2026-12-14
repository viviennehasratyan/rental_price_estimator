# RentScope building characteristics and currency

## Local database

Use `rentscope_schema_test` in both DB_NAME and POSTGRES_DB. Keep credentials in the ignored local environment. The database service publishes port 5432 on loopback. From the host use DB_HOST=127.0.0.1 and from Compose use DB_HOST=db.

Run `bash scripts/apply_database_integration.sh` after confirming the target and backup space. It verifies a custom format backup, applies the additive migration, fills missing characteristics from listing evidence, and runs the audit. It does not import a CSV. Review audit output and compare listing, history, archive and property identifiers to the pre-migration snapshot.

The raw field preserves source wording. A text-derived construction category must never become a raw label on a later pass. A missing new-build statement stays unknown. The training query takes the latest specified AMD observation for each monthly residential rental. It does not convert historic prices at today's rate.

## Training and serving

With the backend dependency versions and local DB variables set, run `python ml-engine/train.py --source db`. Deploy the joblib artifact and model card together. Rebuild the backend after replacing them. Only load trusted joblib files.

The group signature combines district, rounded area, rooms, floor and building height. This approximates property identity. Changed attributes can split related records and different apartments can share a signature. The same 20% group holdout and five training folds are used for both sets. Preprocessing fits within each fold. The full dataset is used for refitting after evaluation. No price-based outlier thresholds are learned before splitting.

| Extra Trees | CV MAE (AMD) | CV RMSE (AMD) | CV R² | Test MAE (AMD) | Test RMSE (AMD) | Test R² |
|---|---:|---:|---:|---:|---:|---:|
| Base | 89,630 | 148,114 | 0.636 | 89,581 | 156,334 | 0.647 |
| Building features | 87,634 | 145,218 | 0.650 | 87,772 | 152,110 | 0.666 |

The December 14 run included 11,944 development and 3,005 held-out rows. Test coverage of the enhanced 80% interval was 80.4%. Feature importance is the increase in mean absolute log error after permutation. Related building signals share information. These values do not measure causal premiums.

The estimator accepts optional building_type, construction_type, is_new_build and renovation_condition. The combined category supplies material and new-build status when known. Unrecognized building types produce a warning. The risk endpoint restricts matching to the selected category only when at least ten listings remain.

## Currency and verification

Compose refreshes the Central Bank of Armenia USD quote every 900 seconds by default. Set EXCHANGE_RATE_REFRESH_SECONDS and EXCHANGE_RATE_TIMEOUT_SECONDS in the Compose environment to tune the schedule. The backend writes validated quotes atomically to the fx_cache volume. On failure it uses the saved rate within its age limit, then the historical USD reference. Check /api/exchange-rate for status, effective date and fetch time.

Run `docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --no-deps backend web` with the database running. Check /api/health, /api/meta and /api/exchange-rate at http://localhost:8080. Run the backend and ML tests with pytest, using --import-mode=importlib when combining the cleaning and backend suites. Run database tests only on a separate disposable test server. The pipeline and serving environments pin different pandas versions.
