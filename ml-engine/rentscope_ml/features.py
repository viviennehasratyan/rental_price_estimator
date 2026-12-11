"""Feature definitions shared by training and inference.

Only fields present in the team's dataset and covered by the data-collection
permissions are used: district, area, rooms, floor and building height.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC_FEATURES = ["area_sqm", "rooms", "floor", "total_floors", "floor_ratio"]
CATEGORICAL_FEATURES = ["district"]
INPUT_FIELDS = ["district", "area_sqm", "rooms", "floor", "total_floors"]


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return the model matrix. Same code path for training and prediction."""
    X = pd.DataFrame(index=df.index)
    X["district"] = df["district"].astype(str)
    for col in ("area_sqm", "rooms", "floor", "total_floors"):
        X[col] = pd.to_numeric(df.get(col), errors="coerce").astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = X["floor"] / X["total_floors"]
    X["floor_ratio"] = ratio.where(np.isfinite(ratio))
    return X[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
