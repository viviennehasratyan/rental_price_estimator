from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from modeling_features import (
    FEATURES,
    TARGET,
    load_training_frame,
    make_preprocessor,
    prepare_model_data,
)

DATA_PATH = Path("data/processed/yerevan_rentals_modeling.csv")
REPORT_DIR = Path("reports/modeling")
MODEL_DIR = Path("models")
REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

frame = load_training_frame(DATA_PATH)
X, y = prepare_model_data(frame)

print(f"Training records: {len(X)}")
print("Known building-feature coverage:")
for feature in ("building_type", "renovation_condition"):
    print(f"  {feature}: {(X[feature] != 'Unknown').sum()}")

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, random_state=42
)

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(
        n_estimators=120, min_samples_leaf=5, random_state=42, n_jobs=2
    ),
    "Extra Trees": ExtraTreesRegressor(
        n_estimators=120, min_samples_leaf=5, random_state=42, n_jobs=2
    ),
}

results = []
trained_models = {}

for name, estimator in models.items():
    pipeline = Pipeline([
        ("preprocessor", make_preprocessor()),
        ("regressor", estimator),
    ])
    print(f"Training {name}...")
    pipeline.fit(X_train, y_train)
    predictions = pipeline.predict(X_test)

    results.append({
        "model": name,
        "MAE": mean_absolute_error(y_test, predictions),
        "RMSE": np.sqrt(mean_squared_error(y_test, predictions)),
        "R2": r2_score(y_test, predictions),
    })
    trained_models[name] = pipeline

results_df = pd.DataFrame(results).sort_values("MAE")
print("\nMODEL COMPARISON")
print(results_df.to_string(index=False))
results_df.to_csv(REPORT_DIR / "model_comparison.csv", index=False)

for name, model in trained_models.items():
    filename = name.lower().replace(" ", "_") + ".joblib"
    joblib.dump(model, MODEL_DIR / filename)

print("\nModel comparison completed.")
