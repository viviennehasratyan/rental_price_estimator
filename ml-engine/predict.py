"""Prediction helper for the trained RentScope monthly-rent model.

Run from the project root. Predictions are in AMD per month.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from cleaning.building_features import (
    combined_listing_text,
    infer_building_type,
    infer_new_build,
    infer_renovation_condition,
    normalize_construction_type,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "models" / "extra_trees.joblib"
FEATURE_COLUMNS = [
    "area_value", "rooms", "floor", "total_floors", "district",
    "building_type", "construction_type", "is_new_build", "renovation_condition",
]


def _number(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if pd.notna(result) else None


def _boolean(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    normalized = str(value).strip().casefold()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    return None


def build_prediction_features(payload: dict[str, Any]) -> pd.DataFrame:
    """Convert API/user input into the exact feature contract used in training."""
    text = combined_listing_text(payload)
    raw_construction = payload.get("construction_type")
    construction = normalize_construction_type(raw_construction, text)
    is_new = infer_new_build(_boolean(payload.get("is_new_build")), text)
    building_type = payload.get("building_type") or infer_building_type(
        raw_construction, is_new, text
    )
    renovation = payload.get("renovation_condition") or infer_renovation_condition(text)

    row = {
        "area_value": _number(payload.get("area_value", payload.get("area_sqm"))),
        "rooms": _number(payload.get("rooms")),
        "floor": _number(payload.get("floor")),
        "total_floors": _number(payload.get("total_floors")),
        "district": payload.get("district") or "Unknown",
        "building_type": building_type or "Unknown",
        "construction_type": construction or "Unknown",
        "is_new_build": "True" if is_new is True else "False" if is_new is False else "Unknown",
        "renovation_condition": renovation or "Unknown",
    }
    if row["area_value"] is None or row["area_value"] <= 0:
        raise ValueError("area_value must be a positive number of square metres")
    return pd.DataFrame([row], columns=FEATURE_COLUMNS)


@lru_cache(maxsize=2)
def _load_model(path: str):
    model_path = Path(path)
    if not model_path.is_absolute():
        model_path = ROOT / model_path
    if not model_path.exists():
        raise FileNotFoundError(f"Trained model not found: {model_path}")
    return joblib.load(model_path)


def predict_monthly_rent(payload: dict[str, Any], model_path: str | Path = DEFAULT_MODEL) -> dict[str, Any]:
    """Predict monthly rent in AMD and return the normalized features used."""
    features = build_prediction_features(payload)
    model = _load_model(str(model_path))
    prediction = float(model.predict(features)[0])
    return {
        "predicted_monthly_rent_amd": round(prediction, 2),
        "currency": "AMD",
        "features": features.iloc[0].to_dict(),
    }
