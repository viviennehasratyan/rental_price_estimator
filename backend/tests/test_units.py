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

from app.currency import REFERENCE, Rate, resolve as resolve_rate  # noqa: E402
from app.market import comparables, detect_anomalies, summary  # noqa: E402
from rentscope_ml import limits  # noqa: E402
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


# ---------------------------------------------------------------- currency
def test_rate_comes_from_the_usd_listings_in_the_data():
    df = fixture_frame()
    df.loc[:4, "currency_original"] = "USD"
    df.loc[:4, "exchange_rate"] = 360.0
    rate = resolve_rate(prepare_market_frame(df))
    assert rate.amd_per_usd == pytest.approx(360.0)
    assert "USD-priced listings" in rate.source


def test_rate_falls_back_to_the_reference_when_no_usd_listings():
    """Sources converted to AMD upstream leave no USD rows. USD must still work."""
    rate = resolve_rate(prepare_market_frame(fixture_frame()))
    assert rate.amd_per_usd == REFERENCE.amd_per_usd
    assert rate.amd_per_usd > 0


def test_corrupt_exchange_rates_do_not_poison_the_rate():
    df = fixture_frame()
    df.loc[:4, "currency_original"] = "USD"
    df.loc[:4, "exchange_rate"] = [0.0, -5.0, 1e9, float("nan"), 0.0027]
    assert resolve_rate(prepare_market_frame(df)).amd_per_usd == REFERENCE.amd_per_usd


def test_conversion_is_reversible_and_amd_is_untouched():
    rate = Rate(400.0, "test", "2026-12-04")
    assert rate.to_amd(1000, "USD") == 400_000
    assert rate.from_amd(400_000, "USD") == 1000
    assert rate.to_amd(400_000, "AMD") == 400_000
    assert rate.from_amd(400_000, "AMD") == 400_000
    assert rate.from_amd(rate.to_amd(1234.5, "USD"), "USD") == pytest.approx(1234.5)


def test_unknown_currency_is_rejected():
    with pytest.raises(ValueError):
        Rate(400.0, "test", "2026-12-04").to_amd(100, "EUR")


# ---------------------------------------------------------------- rent limits
@pytest.mark.parametrize("amount", [0.0, 1.0, 500.0, limits.RENT_MIN_AMD - 1])
def test_rent_below_the_floor_is_rejected(amount):
    assert limits.rejection(amount) is not None


@pytest.mark.parametrize("amount", [limits.RENT_MAX_AMD + 1, 4.5e8, 1e12])
def test_rent_above_the_ceiling_is_rejected(amount):
    assert limits.rejection(amount) is not None


@pytest.mark.parametrize("amount", [45_000.0, 180_000.0, 450_000.0, 3_598_400.0])
def test_every_rent_the_dataset_holds_is_accepted(amount):
    """The bounds must not reject anything the collected data contains."""
    assert limits.rejection(amount) is None


def test_unusual_but_possible_rent_is_flagged_not_rejected():
    assert limits.rejection(2_000_000.0) is None
    assert limits.warning(2_000_000.0) is not None
    assert limits.warning(450_000.0) is None


def test_no_limit_without_an_amount():
    assert limits.rejection(None) is None and limits.warning(None) is None


def test_clamp_keeps_values_inside_the_band():
    assert limits.clamp(10.0) == limits.RENT_MIN_AMD
    assert limits.clamp(1e12) == limits.RENT_MAX_AMD
    assert limits.clamp(450_000.0) == 450_000.0


# ------------------------------------------------- predictions inside the band
class _StubPipeline:
    def __init__(self, amd):
        self.amd = amd

    def predict(self, _X):
        return np.array([np.log(self.amd)])


def _predictor_with(amd):
    from rentscope_ml.predictor import Predictor

    p = object.__new__(Predictor)
    p.pipeline = _StubPipeline(amd)
    p.card = {"model_version": "test", "interval": {"level": 0.8, "log_residual_low": -0.27,
                                                    "log_residual_high": 0.29}}
    p.version = "test"
    return p


def test_prediction_outside_the_band_is_refused():
    est = _predictor_with(50_000_000).predict("Kentron", 70, 2, 3, 9)
    assert est.refusal and "No estimate is shown" in est.refusal


def test_prediction_interval_is_cut_at_the_limits():
    est = _predictor_with(limits.RENT_MAX_AMD - 1).predict("Kentron", 500, 8, 3, 9)
    assert est.refusal is None
    assert est.high_amd == limits.RENT_MAX_AMD
    assert any("plausible rent limits" in w for w in est.warnings)


def test_an_ordinary_prediction_passes_untouched():
    est = _predictor_with(450_000).predict("Kentron", 70, 2, 3, 9)
    assert est.refusal is None and est.warnings == []
    assert est.low_amd < est.estimate_amd < est.high_amd


# ------------------------------------------------- repeated price observations
def test_repeated_price_observation_is_recognised():
    sys.path.insert(0, str(ROOT / "cleaning"))
    from import_to_db import price_unchanged

    from decimal import Decimal
    stored = {"price_status": "specified", "amount": Decimal("450000.00"),
              "currency_code": "AMD", "amount_amd": Decimal("450000.00")}

    same = {"price_status": "specified", "amount": Decimal("450000"),
            "currency_code": "AMD", "amount_amd": Decimal("450000.0000")}
    assert price_unchanged(stored, same)

    changed = {**same, "amount": Decimal("480000"), "amount_amd": Decimal("480000")}
    assert not price_unchanged(stored, changed)

    other_currency = {**same, "currency_code": "USD"}
    assert not price_unchanged(stored, other_currency)

    assert not price_unchanged(None, same)  # a listing with no history yet
