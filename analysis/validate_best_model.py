
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)
from sklearn.model_selection import train_test_split, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


DATA_PATH = Path("data/processed/all_sources_normalized.csv")
REPORT_DIR = Path("reports/modeling")
MODEL_DIR = Path("models")

REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

numeric_features = ["area_value", "rooms", "floor", "total_floors"]
categorical_features = ["district"]
features = numeric_features + categorical_features
target = "price_amount"

df = pd.read_csv(DATA_PATH)
data = df[features + [target]].copy()

if data.isnull().any().any():
    raise ValueError("Missing values detected in modeling columns.")

X = data[features]
y = data[target]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, random_state=42
)


def make_model():
    preprocessor = ColumnTransformer([
        ("numeric", StandardScaler(), numeric_features),
        ("district", OneHotEncoder(handle_unknown="ignore"),
         categorical_features),
    ])

    return Pipeline([
        ("preprocessor", preprocessor),
        ("regressor", ExtraTreesRegressor(
            n_estimators=300,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1,
        )),
    ])


model = make_model()

# 1. Five-fold cross-validation on training data only
print("Running 5-fold cross-validation...")

cv_results = cross_validate(
    model,
    X_train,
    y_train,
    cv=5,
    scoring={
        "MAE": "neg_mean_absolute_error",
        "RMSE": "neg_root_mean_squared_error",
        "R2": "r2",
    },
    n_jobs=1,
)

cv_summary = pd.DataFrame({
    "metric": ["MAE", "RMSE", "R2"],
    "mean": [
        -cv_results["test_MAE"].mean(),
        -cv_results["test_RMSE"].mean(),
        cv_results["test_R2"].mean(),
    ],
    "std": [
        cv_results["test_MAE"].std(),
        cv_results["test_RMSE"].std(),
        cv_results["test_R2"].std(),
    ],
})

print("\nCROSS-VALIDATION RESULTS")
print(cv_summary.to_string(index=False))

cv_summary.to_csv(
    REPORT_DIR / "extra_trees_cross_validation.csv",
    index=False,
)

# 2. Fit on training data and evaluate once on test data
print("\nFitting final Extra Trees candidate...")

model.fit(X_train, y_train)
predictions = model.predict(X_test)

test_metrics = pd.DataFrame([{
    "MAE": mean_absolute_error(y_test, predictions),
    "RMSE": np.sqrt(mean_squared_error(y_test, predictions)),
    "R2": r2_score(y_test, predictions),
}])

print("\nHELD-OUT TEST RESULTS")
print(test_metrics.to_string(index=False))

test_metrics.to_csv(
    REPORT_DIR / "extra_trees_test_metrics.csv",
    index=False,
)

# 3. Prediction errors by district
district_results = pd.DataFrame({
    "district": X_test["district"].values,
    "actual_price": y_test.values,
    "predicted_price": predictions,
})

district_results["absolute_error"] = (
    district_results["actual_price"]
    - district_results["predicted_price"]
).abs()

district_summary = (
    district_results.groupby("district")
    .agg(
        listing_count=("actual_price", "size"),
        MAE=("absolute_error", "mean"),
    )
    .reset_index()
    .sort_values("listing_count", ascending=False)
)

print("\nTEST ERRORS BY DISTRICT")
print(district_summary.to_string(index=False))

district_summary.to_csv(
    REPORT_DIR / "extra_trees_district_errors.csv",
    index=False,
)

# 4. Permutation feature importance on held-out data
print("\nCalculating permutation feature importance...")

importance = permutation_importance(
    model,
    X_test,
    y_test,
    scoring="neg_mean_absolute_error",
    n_repeats=5,
    random_state=42,
    n_jobs=-1,
)

importance_df = pd.DataFrame({
    "feature": features,
    "importance_mean": importance.importances_mean,
    "importance_std": importance.importances_std,
}).sort_values("importance_mean", ascending=False)

print("\nPERMUTATION FEATURE IMPORTANCE")
print(importance_df.to_string(index=False))

importance_df.to_csv(
    REPORT_DIR / "extra_trees_feature_importance.csv",
    index=False,
)

# 5. Save predictions and model
district_results.to_csv(
    REPORT_DIR / "extra_trees_test_predictions.csv",
    index=False,
)

joblib.dump(
    model,
    MODEL_DIR / "extra_trees_validated.joblib",
)

print("\nVALIDATION COMPLETED")
print(f"Reports saved to: {REPORT_DIR}")
