# Rental Price Estimator

An algorithmic rental housing marketplace and fair-price estimation platform focused initially on the Armenian real estate market.

## Project Overview

The platform aims to connect property owners with renters while providing data-driven insights into rental market prices.

Our system will collect publicly available rental listing information from permitted sources, clean and analyze the data, calculate neighborhood price indexes, and identify potentially overpriced or suspicious listings.

## Core Features

- Rental property marketplace
- Interactive Yerevan map
- Property search and filtering
- Owner and renter accounts
- Reviews, ratings and messaging
- Automated rental listing collection
- Data cleaning and anomaly detection
- Algorithmic fair-price estimation
- Neighborhood rental price analytics

## Technology Stack

| Component        | Technologies        |
| ---------------- | ------------------- |
| Frontend         | React, TypeScript   |
| Backend          | Python, FastAPI     |
| Database         | PostgreSQL, PostGIS |
| Data Collection  | Scrapy, Playwright  |
| Data Processing  | Pandas, NumPy       |
| Machine Learning | Scikit-learn        |
| Containerization | Docker              |
| Infrastructure   | AWS, Terraform      |
| CI/CD            | GitHub Actions      |

## Repository Structure

```text
frontend/             # Web application
backend/              # REST API
data-pipeline/        # Scraping and data processing
ml-engine/            # Price estimation and anomaly detection
database/             # Database migrations and seeds
infrastructure/       # Terraform and cloud infrastructure
docs/                 # Technical documentation
```

## Development Workflow

- `main`: stable production branch
- `dev`: integration branch
- `feature/*`: individual development tasks

All feature changes should be submitted through Pull Requests.

## Project Status

Currently in the initial project setup and architecture phase.

## Team

Developed by a team of five university students.


## Building type and PostgreSQL-backed model training

The estimator uses one ML-facing categorical feature, `building_type`. It combines
explicit new-build and construction evidence without assuming that the categories
are mutually exclusive. Examples include `New Build`, `Stone Building`,
`Monolithic Building`, and `New Build - Stone Building`. The separate
`renovation_condition` feature remains because apartment condition is not a building
type.

The source construction label is preserved in `properties.construction_type_raw`;
`construction_type` and `is_new_build` remain as supporting evidence fields.
Original Armenian listing text is not overwritten. Absence of `նորակառույց` does
not mean an old building, and `քարե` alone does not establish a construction era.

### Database schema and existing-database migration

- `database/schema.sql` is the consolidated schema for a fresh database.
- `database/schema_pre_building_features.sql` is retained as the pre-feature reference.
- For the existing `rental_estimator` database, do **not** recreate the database or
  apply the full schema. Back up the database, review
  `database/migrations/20261213_building_features_and_ml_view.sql`, and apply
  that additive migration only after confirming it matches the live schema.
- The migration and `python -m cleaning.backfill_building_features` are not run
  automatically by the test runner. The backfill fills feature fields only; it
  does not import listings or prices.

### Audit and train

Run `python analysis/audit_building_features.py` to inspect feature coverage.
Install dependencies with `pip install -r ml-engine/requirements.txt`, then set
`MODEL_DATA_SOURCE=postgres` and the existing database connection variables.
Run `python analysis/validate_best_model.py` to train and evaluate Extra Trees
from `ml_rental_training_data`. Verify the generated feature-importance report
and held-out metrics before selecting a model.

The model learns associations from historical records; no fixed premium is
hardcoded for any building category.


## Tests

From the project root, run `python run_all_tests.py`. The runner executes cleaning,
scraping, and data-pipeline tests separately. Install `data-pipeline/requirements.txt`
to enable the Scrapy spider/pipeline tests; without Scrapy, dependency-free data-pipeline
validator tests still run and the runner reports the skipped portion.


## Processing the bundled raw datasets

The project includes the original raw CSV/JSONL exports under `data/raw/` for
Bnakaran, Estate.am, List.am, Kvartal, and WSE. Cleaning reads these files without
modifying them. Bnakaran and Estate.am CSV rows are enriched from their matching
JSONL records; mixed-source List.am rows in the Kvartal handoff are retained and
routed to the List.am adapter.

Create/update the normalized outputs with:

```bash
python -m pip install -r requirements.txt
python -m cleaning.main
```

The run writes the master, clean, review, duplicate-candidate, photo, amenity,
and normalization-issue CSVs to `data/processed/`. It does not write to PostgreSQL
or start a scraper. Review and duplicate records remain in the master output and
are not silently deleted. See `DATA_RAW_INTEGRATION_REPORT.md` for the source
counts, extracted feature coverage, and current validation results.

## Building type in rental-price estimation

The model uses `building_type`, `construction_type`, and `is_new_build` as separate categorical inputs. A record marked `is_new_build = TRUE` is assigned a `New Build` category; if its material is known, both facts are retained (for example, `New Build - Stone Building`). Unknown building information stays `Unknown` and is never guessed.

After `python -m cleaning.main`, generate the latest AMD-normalized monthly-rent model dataset with:

```bash
python -m cleaning.prepare_modeling_dataset
python -m cleaning.import_to_db  # safe dry-run validation only
```

See `BUILDING_TYPE_ML_INTEGRATION.md` for the existing-database backup, additive migration, text backfill, import, and training workflow. PostgreSQL writes require `python -m cleaning.import_to_db --apply` after migration and review.

A trained Extra Trees model is saved at `models/extra_trees.joblib`. The prediction helper is `ml-engine/predict.py`; it maps `is_new_build=True` to a New Build category and preserves known construction material in combined categories. The current backend `backend/app/main.py` is empty, so this package does not yet expose the model through an HTTP API.

For the existing local PostgreSQL instance, the guarded one-command integration is `bash scripts/apply_database_integration.sh`. It creates a database backup and requires you to type `APPLY` before migration/backfill/import writes begin.
## RentScope application

The web application (React frontend, FastAPI backend, fair-rent model) lives in
`frontend/`, `backend/` and `ml-engine/`.

- Setup, local run, training and API: [docs/rentscope-app.md](docs/rentscope-app.md)
- Model evaluation: [docs/model-evaluation.md](docs/model-evaluation.md)
- AWS deployment: [deploy/AWS_DEPLOYMENT.md](deploy/AWS_DEPLOYMENT.md)
