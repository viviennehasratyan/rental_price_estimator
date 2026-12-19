"""Building characteristics from the form through to the fitted model.

The small frames below are hand-made test fixtures, never shown in the app.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml-engine"))

from rentscope_ml import limits  # noqa: E402
from rentscope_ml.features import (BUILDING_FEATURES, UNKNOWN, boolean_label,  # noqa: E402
                                   category_label, feature_columns, make_features,
                                   split_building_type)
from rentscope_ml.data import prepare_market_frame  # noqa: E402

MODEL_DIR = ROOT / "ml-engine" / "models"


# ---------------------------------------------------------------- categories
def test_building_feature_order_is_fixed():
    assert BUILDING_FEATURES == ["building_type", "construction_type", "is_new_build", "renovation_condition"]


@pytest.mark.parametrize("label,material,new_build", [
    ("New Build - Stone Building", "Stone", "True"),
    ("New Build - Monolithic Building", "Monolithic", "True"),
    ("New Build", UNKNOWN, "True"),
    ("Stone Building", "Stone", UNKNOWN),
    ("Panel Building", "Panel", UNKNOWN),
    (None, UNKNOWN, UNKNOWN),
    ("", UNKNOWN, UNKNOWN),
])
def test_one_dropdown_answer_fills_the_columns_training_saw(label, material, new_build):
    assert split_building_type(label) == (material, new_build)


def test_absent_new_build_wording_is_unknown_never_false():
    """A listing that does not say "new build" is not evidence of an old one."""
    assert split_building_type("Stone Building")[1] == UNKNOWN
    assert boolean_label(None) == UNKNOWN
    assert boolean_label(float("nan")) == UNKNOWN
    assert boolean_label(False) == "False"
    assert boolean_label(True) == "True"


@pytest.mark.parametrize("value", [None, float("nan"), "", "  ", "nan", "Unknown", "Not specified"])
def test_blank_categories_become_the_unknown_label(value):
    assert category_label(value) == UNKNOWN


# ------------------------------------------------------------- feature matrix
def frame(**overrides):
    row = {"district": "Kentron", "area_sqm": 60.0, "rooms": 2.0, "floor": 3.0, "total_floors": 9.0}
    row.update(overrides)
    return pd.DataFrame([row])


def test_base_matrix_has_no_building_columns():
    X = make_features(frame(), include_building=False)
    assert list(X.columns) == ["district", "area_sqm", "rooms", "floor", "total_floors", "floor_ratio"]


def test_building_matrix_matches_the_declared_column_order():
    X = make_features(frame(building_type="New Build"), include_building=True)
    categorical, numeric = feature_columns(True)
    assert list(X.columns) == categorical + numeric


def test_missing_building_columns_do_not_break_the_matrix():
    """A listing with no building information stays usable."""
    X = make_features(frame(), include_building=True)
    for col in BUILDING_FEATURES:
        assert X[col].iloc[0] == UNKNOWN


def test_prepare_market_frame_creates_absent_building_columns():
    raw = pd.DataFrame([{
        "district": "Kentron", "area_sqm": 60.0, "rooms": 2.0, "floor": 3.0, "total_floors": 9.0,
        "price_amd": 400000.0, "transaction_type": "rent", "rental_period": "monthly",
        "property_type": "APARTMENT", "currency_original": "AMD",
    }])
    out = prepare_market_frame(raw)
    assert len(out) == 1
    for col in BUILDING_FEATURES:
        assert col in out.columns


# ----------------------------------------------------- the saved model artifact
@pytest.fixture(scope="module")
def predictor():
    if not (MODEL_DIR / "rentscope_model.joblib").exists():
        pytest.skip("no trained model artifact in ml-engine/models")
    from rentscope_ml.predictor import Predictor
    return Predictor(MODEL_DIR)


def test_artifact_and_card_agree_on_the_feature_set(predictor):
    """The served pipeline must have been fitted on the columns the card names."""
    card_features = predictor.card["features"]
    expected_categorical, expected_numeric = feature_columns(predictor.uses_building)
    assert card_features == expected_categorical + expected_numeric


def test_card_reports_both_feature_sets(predictor):
    comparison = predictor.card["validation"]["comparison"]
    for side in ("baseline", "enhanced"):
        assert set(comparison[side]["test"]) >= {"mae_amd", "rmse_amd", "r2"}
    assert "enhanced_minus_baseline" in comparison


def test_offered_categories_are_only_ones_the_model_saw(predictor):
    seen = predictor.card["building_feature_coverage"]["building_type"]["categories"]
    for option in predictor.building_type_options():
        assert option["value"] in seen
        assert option["training_rows"] == seen[option["value"]]


def test_prediction_works_without_any_building_input(predictor):
    est = predictor.predict("Kentron", 60, 2, 3, 9)
    assert est.estimate_amd > 0
    assert est.low_amd <= est.estimate_amd <= est.high_amd


def test_building_type_changes_the_prediction(predictor):
    """The feature must genuinely reach the model, not be accepted and dropped."""
    if not predictor.uses_building:
        pytest.skip("the served model is the baseline feature set")
    options = [o["value"] for o in predictor.building_type_options()]
    estimates = {o: predictor.predict("Kentron", 60, 2, 3, 9, building_type=o).estimate_amd for o in options}
    estimates[UNKNOWN] = predictor.predict("Kentron", 60, 2, 3, 9).estimate_amd
    assert len(set(round(v, 2) for v in estimates.values())) > 1, estimates


def test_unknown_category_is_accepted_and_flagged_never_refused(predictor):
    if not predictor.uses_building:
        pytest.skip("the served model is the baseline feature set")
    warnings, refusal = predictor.check_inputs("Kentron", 60, 2, 3, 9, building_type="Spaceship Building")
    assert refusal is None
    assert any("no spaceship building" in w.lower() for w in warnings)
    est = predictor.predict("Kentron", 60, 2, 3, 9, building_type="Spaceship Building")
    unknown = predictor.predict("Kentron", 60, 2, 3, 9)
    assert est.estimate_amd == pytest.approx(unknown.estimate_amd), \
        "an unseen category must fall back to Unknown, not invent a value"


def test_model_target_stays_in_amd(predictor):
    assert "AMD" in predictor.card["target"]


# ----------------------------------------------------------------- rent limits
def test_limits_are_the_agreed_band():
    assert limits.RENT_MIN_AMD == 30_000
    assert limits.RENT_MAX_AMD == 5_000_000


@pytest.mark.parametrize("amount", [0.5, 100, 29_999])
def test_rents_below_the_floor_are_refused(amount):
    assert limits.rejection(amount) is not None


@pytest.mark.parametrize("amount", [5_000_001, 1e9])
def test_rents_above_the_ceiling_are_refused(amount):
    assert limits.rejection(amount) is not None


@pytest.mark.parametrize("amount", [30_000, 450_000, 5_000_000])
def test_plausible_rents_pass(amount):
    assert limits.rejection(amount) is None


def test_unusual_but_possible_rents_are_flagged_not_refused():
    assert limits.rejection(1_200_000) is None
    assert limits.warning(1_200_000) is not None


def test_clamp_only_touches_values_outside_the_band():
    assert limits.clamp(450_000) == 450_000
    assert limits.clamp(10) == limits.RENT_MIN_AMD
    assert limits.clamp(9e9) == limits.RENT_MAX_AMD


def test_nan_is_not_a_rent():
    assert limits.rejection(float("nan")) is not None
