"""Shared feature definitions and preprocessing for rental-price models."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC_FEATURES = ["area_value", "rooms", "floor", "total_floors"]
CATEGORICAL_FEATURES = [
    "district",
    "building_type",
    "construction_type",
    "is_new_build",
    "renovation_condition",
]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "price_amount"


def _boolean_label(value):
    if pd.isna(value):
        return "Unknown"
    if isinstance(value, bool):
        return "True" if value else "False"
    normalized = str(value).strip().casefold()
    if normalized in {"true", "1", "yes"}:
        return "True"
    if normalized in {"false", "0", "no"}:
        return "False"
    return "Unknown"


def prepare_model_data(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Prepare rows while retaining unknown feature values explicitly."""
    required = FEATURES + [TARGET]
    missing_columns = [column for column in required if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"Missing model columns: {missing_columns}")

    data = frame[required].copy()
    for column in NUMERIC_FEATURES + [TARGET]:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    data = data[data[TARGET].notna() & (data[TARGET] > 0)].copy()
    if data.empty:
        raise ValueError("No rows with a valid positive rental-price target.")

    for column in ("district", "building_type", "construction_type", "renovation_condition"):
        data[column] = data[column].where(data[column].notna(), "Unknown").astype(str)

    data["is_new_build"] = data["is_new_build"].map(_boolean_label)

    # The model target must be normalized to AMD. A mixed-currency target would
    # make the learned rental-price relationships invalid.
    if "currency" in frame.columns:
        currencies = set(frame.loc[data.index, "currency"].dropna().astype(str).str.upper())
        if currencies - {"AMD"}:
            raise ValueError(f"Modeling target contains non-AMD currencies: {sorted(currencies)}")

    X = data[FEATURES]
    y = data[TARGET]
    return X, y


def make_preprocessor() -> ColumnTransformer:
    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
        ("onehot", OneHotEncoder(handle_unknown="ignore")),
    ])
    return ColumnTransformer([
        ("numeric", numeric, NUMERIC_FEATURES),
        ("categorical", categorical, CATEGORICAL_FEATURES),
    ])


def load_training_frame(csv_path: Path) -> pd.DataFrame:
    """Load from PostgreSQL when explicitly selected; otherwise use project CSV."""
    source = os.getenv("MODEL_DATA_SOURCE", "csv").strip().lower()
    if source != "postgres":
        return pd.read_csv(csv_path)

    import psycopg

    conninfo = os.getenv("DATABASE_URL")
    if not conninfo:
        conninfo = {
            "host": os.getenv("DB_HOST", "127.0.0.1"),
            "port": int(os.getenv("DB_PORT", "5432")),
            "dbname": os.getenv("DB_NAME", "rental_estimator"),
            "user": os.getenv("DB_USER", "rental_user"),
            "password": os.getenv("DB_PASSWORD", ""),
        }

    query = """
        SELECT
            area_sqm AS area_value,
            rooms,
            floor,
            total_floors,
            district,
            building_type,
            construction_type,
            is_new_build,
            renovation_condition,
            price_amount,
            'AMD' AS currency
        FROM ml_rental_training_data
    """
    with psycopg.connect(conninfo) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [column.name for column in cursor.description]
            return pd.DataFrame(cursor.fetchall(), columns=columns)
