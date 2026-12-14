"""Runtime settings, read from environment variables only (no secrets in code)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Make the shared ML package importable in local runs; Docker sets PYTHONPATH.
ML_ENGINE_PATH = Path(os.getenv("ML_ENGINE_PATH", REPO_ROOT / "ml-engine"))
if str(ML_ENGINE_PATH) not in sys.path:
    sys.path.insert(0, str(ML_ENGINE_PATH))

MODEL_DIR = Path(os.getenv("MODEL_DIR", ML_ENGINE_PATH / "models"))

# Where the market dataset comes from: "postgres" (default) or "csv". The CSV
# path lets the API run against the committed cleaned dataset when no database
# is reachable - local checks, CI and the Docker image's smoke test.
MARKET_DATA_SOURCE = os.getenv("MARKET_DATA_SOURCE", "postgres").strip().lower()
MARKET_CSV = Path(os.getenv("MARKET_CSV", REPO_ROOT / "data" / "processed" / "yerevan_rentals_modeling.csv"))

# Seconds to keep the market dataset in memory before reloading from PostgreSQL.
MARKET_CACHE_SECONDS = int(os.getenv("MARKET_CACHE_SECONDS", "600"))

# Districts with fewer listings than this show an "insufficient data" state.
MIN_DISTRICT_RECORDS = int(os.getenv("MIN_DISTRICT_RECORDS", "15"))

# Links to original listings are shown only when the team confirms the
# sources allow it.
SHOW_LISTING_LINKS = os.getenv("SHOW_LISTING_LINKS", "false").lower() == "true"

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ---------------------------------------------------------------- currency
# Reference AMD/USD rate, kept in step with cleaning/pipeline.py. It is used
# only when the dataset itself carries no USD-priced listings to derive a rate
# from, so that currency conversion never silently stops working.
REFERENCE_AMD_PER_USD = float(os.getenv("REFERENCE_AMD_PER_USD", "359.84"))
REFERENCE_RATE_DATE = os.getenv("REFERENCE_RATE_DATE", "2026-12-04")

# A rate derived from the data is only trusted inside this band; anything
# outside it means a corrupt exchange_rate value rather than a real rate.
PLAUSIBLE_USD_RATE_AMD = (100.0, 1000.0)

# ---------------------------------------------------------------- price limits
# Monthly rent bounds live with the model, so the API, the predictor and any
# analysis script validate against the same numbers. See
# ml-engine/rentscope_ml/limits.py for how they were derived from the dataset.
from rentscope_ml.limits import (  # noqa: E402
    RENT_MAX_AMD,
    RENT_MIN_AMD,
    RENT_TYPICAL_MAX_AMD,
    RENT_TYPICAL_MIN_AMD,
)
