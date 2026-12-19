"""Feature definitions shared by training and inference.

Two feature sets are built by the same code path, so the baseline and the
building-aware model are always compared on identical rows and splits:

* ``base``     district, area, rooms, floor, building height.
* ``building`` the above plus the team's building characteristics
               (``building_type``, ``construction_type``, ``is_new_build``,
               ``renovation_condition``).

The building categories are the ones the cleaning pipeline already writes
(``cleaning/building_features.py``). Nothing new is invented here, and a
missing value stays the explicit label ``Unknown`` rather than being guessed:
no wording in a listing is never evidence that a building is old or
unrenovated.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC_FEATURES = ["area_sqm", "rooms", "floor", "total_floors", "floor_ratio"]
CATEGORICAL_FEATURES = ["district"]

# Written by cleaning/building_features.py; kept in this order everywhere.
BUILDING_FEATURES = ["building_type", "construction_type", "is_new_build", "renovation_condition"]

INPUT_FIELDS = ["district", "area_sqm", "rooms", "floor", "total_floors"]
BUILDING_INPUT_FIELDS = ["building_type", "renovation_condition"]

#: The label used for every unknown category, matching analysis/modeling_features.py.
UNKNOWN = "Unknown"

#: The full classification system from cleaning/building_features.py. The UI
#: offers the subset the trained model has actually seen; see model_card.json.
BUILDING_TYPE_LABELS = [
    "New Build",
    "New Build - Monolithic Building",
    "New Build - Stone Building",
    "New Build - Panel Building",
    "New Build - Brick Building",
    "New Build - Other Construction",
    "Monolithic Building",
    "Stone Building",
    "Panel Building",
    "Brick Building",
    "Mixed-Construction Building",
    "Other Building Type",
]

RENOVATION_LABELS = [
    "Designer Renovation",
    "Euro Renovation",
    "Capital Renovation",
    "Cosmetic Renovation",
    "Partial Renovation",
    "Renovated",
    "Needs Renovation",
    "Unrenovated",
]

#: Material carried by each combined building_type label, so a single dropdown
#: choice fills construction_type and is_new_build the way training saw them.
_MATERIAL_OF = {
    "New Build": None,
    "New Build - Monolithic Building": "Monolithic",
    "New Build - Stone Building": "Stone",
    "New Build - Panel Building": "Panel",
    "New Build - Brick Building": "Brick",
    "New Build - Other Construction": "Other",
    "Monolithic Building": "Monolithic",
    "Stone Building": "Stone",
    "Panel Building": "Panel",
    "Brick Building": "Brick",
    "Mixed-Construction Building": "Mixed",
    "Other Building Type": "Other",
}


def feature_columns(include_building: bool) -> tuple[list[str], list[str]]:
    """Return (categorical, numeric) column names for the chosen feature set."""
    categorical = CATEGORICAL_FEATURES + (BUILDING_FEATURES if include_building else [])
    return categorical, list(NUMERIC_FEATURES)


def boolean_label(value) -> str:
    """Tri-state new-build flag as a category. Unknown never becomes False."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return UNKNOWN
    if isinstance(value, (bool, np.bool_)):
        return "True" if value else "False"
    text = str(value).strip().casefold()
    if text in {"true", "1", "yes", "1.0"}:
        return "True"
    if text in {"false", "0", "no", "0.0"}:
        return "False"
    return UNKNOWN


def category_label(value) -> str:
    """Any categorical value as a non-empty string, with Unknown for blanks."""
    if value is None:
        return UNKNOWN
    if isinstance(value, float) and np.isnan(value):
        return UNKNOWN
    text = str(value).strip()
    if not text or text.casefold() in {"nan", "none", "unknown", "not specified", ""}:
        return UNKNOWN
    return text


def split_building_type(building_type) -> tuple[str, str]:
    """Derive (construction_type, is_new_build) from one combined label.

    The estimator form asks a single Building Type question. Training saw the
    three columns together, so inference has to fill them the same way.
    """
    label = category_label(building_type)
    if label == UNKNOWN:
        return UNKNOWN, UNKNOWN
    material = _MATERIAL_OF.get(label)
    is_new = "True" if label.startswith("New Build") else UNKNOWN
    return (material or UNKNOWN), is_new


def make_features(df: pd.DataFrame, include_building: bool = False) -> pd.DataFrame:
    """Return the model matrix. Same code path for training and prediction."""
    X = pd.DataFrame(index=df.index)
    X["district"] = df["district"].astype(str)
    for col in ("area_sqm", "rooms", "floor", "total_floors"):
        X[col] = pd.to_numeric(df.get(col), errors="coerce").astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = X["floor"] / X["total_floors"]
    X["floor_ratio"] = ratio.where(np.isfinite(ratio))

    if include_building:
        empty = pd.Series([None] * len(df), index=df.index, dtype=object)
        for col in ("building_type", "construction_type", "renovation_condition"):
            X[col] = df.get(col, empty).map(category_label).astype(str)
        X["is_new_build"] = df.get("is_new_build", empty).map(boolean_label).astype(str)

    categorical, numeric = feature_columns(include_building)
    return X[categorical + numeric]
