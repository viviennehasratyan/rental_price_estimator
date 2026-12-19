# RentScope Armenia: application guide

The web application (frontend, API and model) built on the team's cleaned data,
PostgreSQL schema and AWS design.

## What is where

| Path | What it is |
|---|---|
| `frontend/` | React + TypeScript (Vite), Tailwind CSS, Leaflet map, Recharts charts; served by nginx on port 8080 |
| `frontend/public/data/yerevan-districts.geojson` | Official boundaries of the 12 districts (Yerevan Municipality GIS) |
| `backend/app/` | FastAPI REST API; reads the existing PostgreSQL schema, never writes to it |
| `ml-engine/rentscope_ml/` | Data loading, features and prediction code shared by training and the API |
| `ml-engine/train.py` | Training, evaluation and model selection |
| `ml-engine/models/` | Saved model (`rentscope_model.joblib`) and `model_card.json` (version, metrics, ranges) |
| `docs/model-evaluation.md` | Model evaluation report |
| `docker-compose.app.yml` | `backend` + `web` containers |
| `deploy/` | AWS deployment guide, EC2 user data, deploy script |
| `scripts/load_local_db.sh` | Loads the cleaned CSV into the local PostgreSQL container |

## Run locally (Docker)

Needs Docker with Compose, Python 3 with `psycopg[binary]`, and
`data/processed/yerevan_rentals_modeling.csv` (gitignored; get it from the cleaning owner).

```bash
cp .env.example .env                       # team's file: POSTGRES_* settings
grep -E '^(DB_|SHOW_|LOG_)' app.env.example >> .env
# in .env set DB_PASSWORD to the same value as POSTGRES_PASSWORD, keep DB_HOST=db

./scripts/load_local_db.sh                 # schema + reference rows + import (first run only)
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build
```

Open http://localhost:8080. API docs: http://localhost:8080/api/docs.
Stop with `docker compose -f docker-compose.yml -f docker-compose.app.yml down`.

## Run locally without Docker (development)

```bash
pip install -r backend/requirements.txt
cd backend && DB_HOST=127.0.0.1 DB_NAME=rental_estimator DB_USER=rental_user DB_PASSWORD=... \
  uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev   # http://localhost:5173, /api proxied to :8000
```

## Train or reload the model

```bash
pip install -r ml-engine/requirements.txt
# from the database (DB_* variables set)
python ml-engine/train.py --source db
# or from the CSV
python ml-engine/train.py --source csv --csv data/processed/yerevan_rentals_modeling.csv
```

Training compares ridge regression, random forest, extra trees and gradient
boosting with grouped cross-validation, keeps the best by MAE, reports it on a
held-out 20% of apartments, calibrates an 80% interval, and writes both files to
`ml-engine/models/`. Rebuild the backend image afterwards. The API loads the
model at start-up; `GET /api/health` shows the loaded version.

## Environment variables (backend)

| Variable | Meaning | Default |
|---|---|---|
| `DATABASE_URL` | Full libpq connection string (alternative to the DB_* set) | – |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL connection | port 5432 |
| `DB_SSLMODE` | `require` for RDS | `prefer` |
| `MODEL_DIR` | Folder with the model files | `ml-engine/models` |
| `MARKET_CACHE_SECONDS` | How long market data is cached in memory | 600 |
| `MIN_DISTRICT_RECORDS` | Below this, a district shows "insufficient data" | 15 |
| `SHOW_LISTING_LINKS` | Show links to original listings | false |
| `CORS_ORIGINS` | Comma-separated origins, only if the frontend is served elsewhere | – |

## API

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Database and model status |
| `GET /api/meta` | Districts with listing counts, USD rate from the data, model card |
| `GET /api/model` | Model card |
| `GET /api/market/overview` | City totals and medians |
| `GET /api/market/districts?rooms=&min_area=&max_area=` | Per-district statistics (map and table) |
| `GET /api/market/districts/{district}` | One district with histograms and room breakdown |
| `GET /api/market/distribution?district=` | Rent and rent-per-m² histograms |
| `GET /api/market/trends` | Monthly trend, or the reason it is unavailable |
| `POST /api/estimate` | Fair-rent estimate, range, price comparison, comparables |
| `GET /api/listings/comparable` | Similar listings |
| `GET /api/listings/anomalies?category=&district=` | Flagged listings |
| `POST /api/listings/analyze` | Check one asking price against its group |

Interactive schemas: `/api/docs`.

## Tests

```bash
pip install pytest
python -m pytest backend/tests -q
```
