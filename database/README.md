# Database files

- `schema.sql`: consolidated fresh-install schema, including the building-feature columns.
- `schema_corrected.sql`: source copy of the corrected schema from the building-feature update.
- `schema_pre_building_features.sql`: original integration schema retained for reference.
- `migrations/20261213_building_features_and_ml_view.sql`: additive migration for an existing database.
- `../database_readiness_audit_corrected.sql`: read-only readiness audit.

For the existing PostgreSQL database, do not rerun the fresh-install schema. Review and
apply the additive migration only after backup and schema verification. No database
migration or import is executed by `run_all_tests.py`.
