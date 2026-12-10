"""Unit tests that need no database. Run from the repository root:

    python -m pytest backend/tests -q

The small frames below are hand-made test fixtures, never shown in the app.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml-engine"))

from app.market import comparables, detect_anomalies, summary  # noqa: E402
from rentscope_ml.data import prepare_market_frame  # noqa: E402
from rentscope_ml.features import make_features  # noqa: E402


def fixture_frame(n=40):
    rng = np.random.default_rng(0)
    area = rng.integers(40, 100, n).astype(float)
    df = pd.DataFrame({
        "listing_id": range(1, n + 1),
        "source": "List.am",
        "transaction_type": "rent",
        "rental_period": "monthly",
        "property_type": "APARTMENT",
        "district": "Arabkir",
        "rooms": 2.0,
        "area_sqm": area,
        "floor": 3.0,
        "total_floors": 9.0,
        "price_amd": area * 5000,
        "currency_original": "AMD",
        "price_original": area * 5000,
        "exchange_rate": 1.0,
        "listing_url": "https://example.test/x",
        "published_at": None,
        "first_seen_at": None,
    })
    return df


def test_prepare_drops_unusable_rows():
    df = fixture_frame()
    df.loc[0, "price_amd"] = 0
    df.loc[1, "floor"], df.loc[1, "total_floors"] = 10, 5
    df.loc[2, "transaction_type"] = "sale"
    out = prepare_market_frame(df)
    assert len(out) == len(df) - 3
    assert (out["price_per_sqm"] > 0).all()
    assert out["property_key"].notna().all()


def test_make_features_floor_ratio():
    X = make_features(pd.DataFrame([{"district": "Kentron", "area_sqm": 70, "rooms": 2, "floor": 3, "total_floors": 12}]))
    assert X.loc[0, "floor_ratio"] == pytest.approx(0.25)
    X2 = make_features(pd.DataFrame([{"district": "Kentron", "area_sqm": 70, "rooms": None, "floor": None, "total_floors": None}]))
    assert np.isnan(X2.loc[0, "floor_ratio"])


def test_anomalies_flag_price_outlier_only_within_group():
    df = prepare_market_frame(fixture_frame())
    df.loc[5, "price_amd"] = df.loc[5, "area_sqm"] * 50000
    df["price_per_sqm"] = df["price_amd"] / df["area_sqm"]
    flagged = detect_anomalies(df)
    high = flagged[flagged["category"] == "unusually_high_price"]
    assert list(high["listing_id"]) == [df.loc[5, "listing_id"]]


def test_comparables_one_per_apartment_and_same_district():
    df = prepare_market_frame(fixture_frame())
    records, considered = comparables(df, "Arabkir", 70, 2, 3, 9, limit=5)
    assert considered > 0 and len(records) <= 5
    assert all(r["district"] == "Arabkir" for r in records)
    assert records[0]["listing_url"] is None  # links off by default


def test_summary_empty():
    assert summary(pd.DataFrame(columns=["price_amd"])) == {"listings": 0}


@pytest.mark.skipif(not (ROOT / "ml-engine/models/model_card.json").exists(), reason="model not trained")
def test_predictor_refuses_out_of_range_and_thin_districts():
    from rentscope_ml.predictor import Predictor

    p = Predictor(ROOT / "ml-engine/models")
    _, refusal = p.check_inputs("Kentron", 5000, 2, 3, 9)
    assert refusal and "outside the range" in refusal
    thin = [d for d, c in p.card["district_counts"].items() if c < p.card["min_district_records"]]
    if thin:
        _, refusal = p.check_inputs(thin[0], 70, 2, 3, 9)
        assert refusal
    est = p.predict("Kentron", 70, 2, 3, 9)
    assert est.low_amd < est.estimate_amd < est.high_amd


def test_estimate_input_rejects_floor_above_building():
    from pydantic import ValidationError
    from app.main import EstimateIn

    with pytest.raises(ValidationError):
        EstimateIn(district="Kentron", area_sqm=70, floor=10, total_floors=5)
    with pytest.raises(ValidationError):
        EstimateIn(district="Kentron", area_sqm=-5)
