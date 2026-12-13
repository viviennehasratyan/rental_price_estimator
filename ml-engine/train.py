"""Train, evaluate and save the RentScope fair-rent model.

Usage (from the repository root):

    # from the team's PostgreSQL database (DB_* or DATABASE_URL env vars)
    python ml-engine/train.py --source db

    # from the cleaned CSV produced by the cleaning pipeline
    python ml-engine/train.py --source csv --csv data/processed/yerevan_rentals_modeling.csv

Outputs (ml-engine/models/):
    rentscope_model.joblib   fitted preprocessing + regressor pipeline
    model_card.json          version, data summary, genuine evaluation metrics,
                             interval calibration and supported input ranges
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rentscope_ml.data import load_from_csv, load_from_database, prepare_market_frame  # noqa: E402
from rentscope_ml.features import CATEGORICAL_FEATURES, NUMERIC_FEATURES, make_features  # noqa: E402

MODEL_DIR = Path(__file__).resolve().parent / "models"
RANDOM_STATE = 42
INTERVAL_LEVEL = 0.80  # central prediction interval reported to users


def tree_preprocessor() -> ColumnTransformer:
    return ColumnTransformer([
        ("district", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CATEGORICAL_FEATURES),
        ("numeric", SimpleImputer(strategy="median"), NUMERIC_FEATURES),
    ])


def candidates() -> dict[str, Pipeline]:
    linear_pre = ColumnTransformer([
        ("district", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ("numeric", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]),
         NUMERIC_FEATURES),
    ])
    return {
        "Ridge regression": Pipeline([("pre", linear_pre), ("model", Ridge(alpha=1.0))]),
        "Random forest": Pipeline([("pre", tree_preprocessor()), ("model", RandomForestRegressor(
            n_estimators=200, min_samples_leaf=2, max_features=0.8, n_jobs=-1, random_state=RANDOM_STATE))]),
        "Extra trees": Pipeline([("pre", tree_preprocessor()), ("model", ExtraTreesRegressor(
            n_estimators=200, min_samples_leaf=2, max_features=0.8, n_jobs=-1, random_state=RANDOM_STATE))]),
        "Gradient boosting": Pipeline([("pre", tree_preprocessor()), ("model", HistGradientBoostingRegressor(
            max_iter=400, learning_rate=0.05, min_samples_leaf=20, categorical_features=[0],
            random_state=RANDOM_STATE))]),
    }


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    return {
        "mae_amd": float(mean_absolute_error(y_true, y_pred)),
        "rmse_amd": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)),
        "median_abs_pct_error": float(np.median(np.abs(y_pred - y_true) / y_true) * 100),
    }


def trim_training_outliers(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop price-per-sqm values far outside the city distribution (3 x IQR on
    the log scale). They are kept in the database and shown on the Listing Risk
    page; they are only left out of model fitting."""
    log_ppsqm = np.log(df["price_per_sqm"])
    q1, q3 = log_ppsqm.quantile([0.25, 0.75])
    iqr = q3 - q1
    keep = log_ppsqm.between(q1 - 3 * iqr, q3 + 3 * iqr)
    return df[keep].reset_index(drop=True), int((~keep).sum())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["db", "csv"], required=True)
    parser.add_argument("--csv", help="path to the cleaned CSV when --source csv")
    parser.add_argument("--out", default=str(MODEL_DIR))
    args = parser.parse_args()

    raw = load_from_database() if args.source == "db" else load_from_csv(args.csv)
    data = prepare_market_frame(raw)
    usable_before_trim = len(data)
    data, trimmed = trim_training_outliers(data)
    print(f"Loaded {len(raw)} rows, {usable_before_trim} usable monthly rent rows, "
          f"{trimmed} extreme price-per-sqm rows left out of fitting, {len(data)} used.")
    if len(data) < 200:
        raise SystemExit("Fewer than 200 usable rows: not enough data to train a reliable model.")

    X = make_features(data)
    y = data["price_amd"].to_numpy()
    y_log = np.log(y)
    groups = data["property_key"].to_numpy()

    # Hold out 20% of apartments (by property group) for the final test.
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE)
    train_idx, test_idx = next(splitter.split(X, y, groups))
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    # Model selection: 5-fold group cross-validation on the training part.
    cv = GroupKFold(n_splits=5)
    cv_results, oof_store = [], {}
    for name, pipe in candidates().items():
        oof_log = np.zeros(len(train_idx))
        for fit_i, val_i in cv.split(X_train, y_train, groups[train_idx]):
            pipe.fit(X_train.iloc[fit_i], y_log[train_idx][fit_i])
            oof_log[val_i] = pipe.predict(X_train.iloc[val_i])
        m = metrics(y_train, np.exp(oof_log))
        cv_results.append({"model": name, **m})
        oof_store[name] = oof_log
        print(f"  CV {name:18s} MAE {m['mae_amd']:>10,.0f}  RMSE {m['rmse_amd']:>10,.0f}  R2 {m['r2']:.3f}")

    best_name = min(cv_results, key=lambda r: r["mae_amd"])["model"]
    print(f"Selected: {best_name}")

    # Interval calibration: quantiles of out-of-fold log residuals
    # (split-conformal style), then checked on the untouched test set.
    residuals = y_log[train_idx] - oof_store[best_name]
    alpha = (1 - INTERVAL_LEVEL) / 2
    q_lo, q_hi = np.quantile(residuals, [alpha, 1 - alpha])

    best = candidates()[best_name]
    best.fit(X_train, y_log[train_idx])
    test_pred = np.exp(best.predict(X_test))
    test_metrics = metrics(y_test, test_pred)
    lo, hi = test_pred * np.exp(q_lo), test_pred * np.exp(q_hi)
    coverage = float(np.mean((y_test >= lo) & (y_test <= hi)))
    baseline = metrics(y_test, np.full_like(y_test, np.median(y_train), dtype=float))
    print(f"Test: MAE {test_metrics['mae_amd']:,.0f}  RMSE {test_metrics['rmse_amd']:,.0f}  "
          f"R2 {test_metrics['r2']:.3f}  interval coverage {coverage:.1%} (target {INTERVAL_LEVEL:.0%})")

    perm = permutation_importance(best, X_test, np.log(y_test), n_repeats=5, random_state=RANDOM_STATE,
                                  scoring="neg_mean_absolute_error")
    importance = sorted(
        [{"feature": f, "importance": float(v)} for f, v in zip(X.columns, perm.importances_mean)],
        key=lambda r: -r["importance"],
    )

    # Final model: refit on all usable rows; reported metrics stay the held-out ones.
    final = candidates()[best_name]
    final.fit(X, y_log)

    trained_at = datetime.now(timezone.utc)
    version = f"rentscope-{trained_at:%Y%m%d-%H%M}-{best_name.lower().replace(' ', '-')}"
    ranges = {}
    for col in ("area_sqm", "rooms", "floor", "total_floors"):
        s = data[col].dropna()
        ranges[col] = {"min": float(s.min()), "p01": float(s.quantile(0.01)),
                       "p99": float(s.quantile(0.99)), "max": float(s.max())}
    district_counts = data["district"].value_counts().to_dict()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, out / "rentscope_model.joblib", compress=3)
    card = {
        "model_version": version,
        "trained_at": trained_at.isoformat(),
        "algorithm": best_name,
        "target": "monthly rent in AMD (model fitted on log scale)",
        "features": list(X.columns),
        "data": {
            "source": args.source,
            "rows_loaded": int(len(raw)),
            "usable_rows": int(usable_before_trim),
            "rows_excluded_as_extreme": trimmed,
            "rows_used": int(len(data)),
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "sources": data["source"].value_counts().to_dict(),
        },
        "validation": {
            "method": "Group hold-out (20% of apartments) + 5-fold GroupKFold CV on the rest; "
                      "repeated listings of one apartment never span train and test.",
            "cross_validation": cv_results,
            "test": test_metrics,
            "median_baseline_test": baseline,
        },
        "interval": {
            "level": INTERVAL_LEVEL,
            "method": "Quantiles of out-of-fold log residuals (split-conformal style)",
            "log_residual_low": float(q_lo),
            "log_residual_high": float(q_hi),
            "test_coverage": coverage,
        },
        "feature_importance": importance,
        "input_ranges": ranges,
        "district_counts": {k: int(v) for k, v in district_counts.items()},
        "min_district_records": 15,
    }
    (out / "model_card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
    size_mb = (out / "rentscope_model.joblib").stat().st_size / 1e6
    print(f"Saved {version} ({size_mb:.1f} MB) to {out}")


if __name__ == "__main__":
    main()
