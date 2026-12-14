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
