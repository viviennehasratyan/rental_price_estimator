"""Train, evaluate and save the RentScope fair-rent model.

Two feature sets are trained and compared on identical rows, identical group
splits and identical cross-validation folds:

* baseline  district, area, rooms, floor, building height
* enhanced  the above plus building_type, construction_type, is_new_build
            and renovation_condition

Repeated listings of the same apartment share a group key, so no apartment
appears on both sides of a split and the comparison carries no leakage.

Usage (from the repository root):

    # from the team's PostgreSQL database (DB_* or DATABASE_URL env vars)
    python ml-engine/train.py --source db

    # from the cleaned CSV produced by the cleaning pipeline
    python ml-engine/train.py --source csv --csv data/processed/yerevan_rentals_modeling.csv

    # train and save the baseline feature set instead
    python ml-engine/train.py --source csv --csv ... --features base

Outputs (ml-engine/models/):
    rentscope_model.joblib   fitted preprocessing + regressor pipeline
    model_card.json          version, data summary, genuine evaluation metrics
                             for BOTH feature sets, interval calibration,
                             supported input ranges and building-type coverage
Also written:
    reports/modeling/building_feature_comparison.csv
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
from rentscope_ml.features import (BUILDING_FEATURES, UNKNOWN, feature_columns,  # noqa: E402
                                   make_features)

MODEL_DIR = Path(__file__).resolve().parent / "models"
REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "modeling"
RANDOM_STATE = 42
INTERVAL_LEVEL = 0.80  # central prediction interval reported to users

#: A building category backed by fewer rows than this is still offered - it is
#: a real category the model has seen - but the form marks it as thinly
#: evidenced so nobody reads a confident number into it.
MIN_CATEGORY_ROWS = 30


def tree_preprocessor(categorical: list[str], numeric: list[str]) -> ColumnTransformer:
    return ColumnTransformer([
        ("categorical", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), categorical),
        ("numeric", SimpleImputer(strategy="median"), numeric),
    ])


def candidates(categorical: list[str], numeric: list[str]) -> dict[str, Pipeline]:
    linear_pre = ColumnTransformer([
        ("categorical", OneHotEncoder(handle_unknown="ignore"), categorical),
        ("numeric", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]),
         numeric),
    ])
    cat_idx = list(range(len(categorical)))
    return {
        "Ridge regression": Pipeline([("pre", linear_pre), ("model", Ridge(alpha=1.0))]),
        "Random forest": Pipeline([("pre", tree_preprocessor(categorical, numeric)), ("model", RandomForestRegressor(
            n_estimators=200, min_samples_leaf=2, max_features=0.8, n_jobs=-1, random_state=RANDOM_STATE))]),
        "Extra trees": Pipeline([("pre", tree_preprocessor(categorical, numeric)), ("model", ExtraTreesRegressor(
            n_estimators=200, min_samples_leaf=2, max_features=0.8, n_jobs=-1, random_state=RANDOM_STATE))]),
        "Gradient boosting": Pipeline([("pre", tree_preprocessor(categorical, numeric)),
                                       ("model", HistGradientBoostingRegressor(
                                           max_iter=400, learning_rate=0.05, min_samples_leaf=20,
                                           categorical_features=cat_idx, random_state=RANDOM_STATE))]),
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


def evaluate_feature_set(label: str, include_building: bool, data: pd.DataFrame,
                         y: np.ndarray, y_log: np.ndarray, groups: np.ndarray,
                         train_idx: np.ndarray, test_idx: np.ndarray, folds: list) -> dict:
    """Run the full selection/calibration/evaluation cycle for one feature set.

    ``train_idx``, ``test_idx`` and ``folds`` are passed in so both feature sets
    are judged on exactly the same rows.
    """
    categorical, numeric = feature_columns(include_building)
    X = make_features(data, include_building=include_building)
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    print(f"\n--- {label} feature set: {list(X.columns)}")
    cv_results, oof_store = [], {}
    for name, pipe in candidates(categorical, numeric).items():
        oof_log = np.zeros(len(train_idx))
        for fit_i, val_i in folds:
            pipe.fit(X_train.iloc[fit_i], y_log[train_idx][fit_i])
            oof_log[val_i] = pipe.predict(X_train.iloc[val_i])
        m = metrics(y_train, np.exp(oof_log))
        cv_results.append({"model": name, **m})
        oof_store[name] = oof_log
        print(f"  CV {name:18s} MAE {m['mae_amd']:>10,.0f}  RMSE {m['rmse_amd']:>10,.0f}  R2 {m['r2']:.3f}")

    best_name = min(cv_results, key=lambda r: r["mae_amd"])["model"]
    print(f"  Selected: {best_name}")

    # Interval calibration: quantiles of out-of-fold log residuals
    # (split-conformal style), then checked on the untouched test set.
    residuals = y_log[train_idx] - oof_store[best_name]
    alpha = (1 - INTERVAL_LEVEL) / 2
    q_lo, q_hi = np.quantile(residuals, [alpha, 1 - alpha])

    best = candidates(categorical, numeric)[best_name]
    best.fit(X_train, y_log[train_idx])
    test_pred = np.exp(best.predict(X_test))
    test_metrics = metrics(y_test, test_pred)
    lo, hi = test_pred * np.exp(q_lo), test_pred * np.exp(q_hi)
    coverage = float(np.mean((y_test >= lo) & (y_test <= hi)))
    print(f"  Test: MAE {test_metrics['mae_amd']:,.0f}  RMSE {test_metrics['rmse_amd']:,.0f}  "
          f"R2 {test_metrics['r2']:.3f}  interval coverage {coverage:.1%} (target {INTERVAL_LEVEL:.0%})")

    perm = permutation_importance(best, X_test, np.log(y_test), n_repeats=5, random_state=RANDOM_STATE,
                                  scoring="neg_mean_absolute_error")
    importance = sorted(
        [{"feature": f, "importance": float(v)} for f, v in zip(X.columns, perm.importances_mean)],
        key=lambda r: -r["importance"],
    )

    return {"label": label, "include_building": include_building, "algorithm": best_name,
            "features": list(X.columns), "cross_validation": cv_results, "test": test_metrics,
            "interval": {"level": INTERVAL_LEVEL,
                         "method": "Quantiles of out-of-fold log residuals (split-conformal style)",
                         "log_residual_low": float(q_lo), "log_residual_high": float(q_hi),
                         "test_coverage": coverage},
            "feature_importance": importance, "_X": X}


def building_coverage(data: pd.DataFrame) -> dict:
    """How much of the training data actually carries each building signal."""
    out = {}
    for col in BUILDING_FEATURES:
        X = make_features(data, include_building=True)
        known = (X[col] != UNKNOWN)
        counts = X.loc[known, col].value_counts()
        out[col] = {
            "rows_known": int(known.sum()),
            "rows_total": int(len(X)),
            "coverage_pct": float(known.mean() * 100),
            "categories": {str(k): int(v) for k, v in counts.items()},
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["db", "csv"], required=True)
    parser.add_argument("--csv", help="path to the cleaned CSV when --source csv")
    parser.add_argument("--out", default=str(MODEL_DIR))
    parser.add_argument("--features", choices=["base", "building"], default="building",
                        help="which feature set to save as the served model (both are always evaluated)")
    args = parser.parse_args()

    raw = load_from_database() if args.source == "db" else load_from_csv(args.csv)
    data = prepare_market_frame(raw)
    usable_before_trim = len(data)
    data, trimmed = trim_training_outliers(data)
    print(f"Loaded {len(raw)} rows, {usable_before_trim} usable monthly rent rows, "
          f"{trimmed} extreme price-per-sqm rows left out of fitting, {len(data)} used.")
    if len(data) < 200:
        raise SystemExit("Fewer than 200 usable rows: not enough data to train a reliable model.")

    y = data["price_amd"].to_numpy()
    y_log = np.log(y)
    groups = data["property_key"].to_numpy()

    # One split, shared by both feature sets. Hold out 20% of apartments.
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE)
    base_X = make_features(data, include_building=False)
    train_idx, test_idx = next(splitter.split(base_X, y, groups))
    folds = list(GroupKFold(n_splits=5).split(base_X.iloc[train_idx], y[train_idx], groups[train_idx]))

    runs = {
        "baseline": evaluate_feature_set("baseline", False, data, y, y_log, groups, train_idx, test_idx, folds),
        "enhanced": evaluate_feature_set("enhanced", True, data, y, y_log, groups, train_idx, test_idx, folds),
    }

    base_t, enh_t = runs["baseline"]["test"], runs["enhanced"]["test"]
    delta = {k: enh_t[k] - base_t[k] for k in base_t}
    print("\n===== baseline vs enhanced (same held-out apartments) =====")
    for k in ("mae_amd", "rmse_amd", "r2", "median_abs_pct_error"):
        print(f"  {k:22s} baseline {base_t[k]:>12,.3f}   enhanced {enh_t[k]:>12,.3f}   delta {delta[k]:>+12,.3f}")
    if delta["mae_amd"] > 0:
        print("  NOTE: building characteristics did not improve held-out MAE. "
              "The served model is still the one named by --features; the figures above are the honest result.")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"feature_set": r["label"], "algorithm": r["algorithm"], **r["test"],
                   "interval_coverage": r["interval"]["test_coverage"], "n_features": len(r["features"])}
                  for r in runs.values()]).to_csv(REPORT_DIR / "building_feature_comparison.csv", index=False)

    chosen = runs["enhanced"] if args.features == "building" else runs["baseline"]
    include_building = chosen["include_building"]
    categorical, numeric = feature_columns(include_building)

    # Final model: refit on all usable rows; reported metrics stay the held-out ones.
    final = candidates(categorical, numeric)[chosen["algorithm"]]
    X_all = chosen.pop("_X")
    runs["baseline"].pop("_X", None)
    runs["enhanced"].pop("_X", None)
    final.fit(X_all, y_log)

    coverage = building_coverage(data)
    # Every category the model has actually seen, commonest first. Categories
    # the training rows never contain are not offered: the form must not invent
    # a choice the model has no evidence for.
    seen = coverage["building_type"]["categories"]
    offered = [{"value": c, "training_rows": n, "well_evidenced": n >= MIN_CATEGORY_ROWS}
               for c, n in sorted(seen.items(), key=lambda kv: -kv[1])]

    trained_at = datetime.now(timezone.utc)
    version = (f"rentscope-{trained_at:%Y%m%d-%H%M}-"
               f"{chosen['algorithm'].lower().replace(' ', '-')}-{chosen['label']}")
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
        "algorithm": chosen["algorithm"],
        "feature_set": chosen["label"],
        "uses_building_features": include_building,
        "target": "monthly rent in AMD (model fitted on log scale)",
        "features": chosen["features"],
        "building_features": BUILDING_FEATURES if include_building else [],
        "building_type_options": offered,
        "building_feature_coverage": coverage,
        "unknown_label": UNKNOWN,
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
                      "repeated listings of one apartment never span train and test. The baseline and "
                      "enhanced feature sets use the identical split and folds.",
            "cross_validation": chosen["cross_validation"],
            "test": chosen["test"],
            "median_baseline_test": metrics(y[test_idx], np.full(len(test_idx), float(np.median(y[train_idx])))),
            "comparison": {
                "baseline": {"algorithm": runs["baseline"]["algorithm"],
                             "features": runs["baseline"]["features"],
                             "test": runs["baseline"]["test"],
                             "cross_validation": runs["baseline"]["cross_validation"],
                             "interval_coverage": runs["baseline"]["interval"]["test_coverage"]},
                "enhanced": {"algorithm": runs["enhanced"]["algorithm"],
                             "features": runs["enhanced"]["features"],
                             "test": runs["enhanced"]["test"],
                             "cross_validation": runs["enhanced"]["cross_validation"],
                             "interval_coverage": runs["enhanced"]["interval"]["test_coverage"]},
                "enhanced_minus_baseline": delta,
            },
        },
        "interval": chosen["interval"],
        "feature_importance": chosen["feature_importance"],
        "baseline_feature_importance": runs["baseline"]["feature_importance"],
        "input_ranges": ranges,
        "district_counts": {k: int(v) for k, v in district_counts.items()},
        "min_district_records": 15,
        "min_category_rows": MIN_CATEGORY_ROWS,
    }
    (out / "model_card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
    size_mb = (out / "rentscope_model.joblib").stat().st_size / 1e6
    print(f"\nSaved {version} ({size_mb:.1f} MB) to {out}")
    print("Building types offered by the form: "
          + ", ".join(f"{o['value']} ({o['training_rows']})" for o in offered))


if __name__ == "__main__":
    main()
