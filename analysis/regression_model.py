
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


# Paths
DATA_PATH = Path("data/processed/all_sources_normalized.csv")
REPORT_DIR = Path("reports/modeling")
MODEL_DIR = Path("models")

REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)


# Load data
df = pd.read_csv(DATA_PATH)

print(f"Loaded {len(df)} records")


# Target and predictors
target = "price_amount"

numeric_features = [
    "area_value",
    "rooms",
    "floor",
    "total_floors",
]

categorical_features = ["district"]

features = numeric_features + categorical_features

# Keep only required columns
data = df[features + [target]].copy()

# Validate required data
if data.isnull().any().any():
    raise ValueError(
        "Missing values detected in modeling columns. "
        "Investigate before training."
    )

if (data[target] <= 0).any():
    raise ValueError("Non-positive target prices detected.")

X = data[features]
y = data[target]


# Train/test split
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42
)


# Preprocessing
preprocessor = ColumnTransformer(
    transformers=[
        ("numeric", StandardScaler(), numeric_features),
        (
            "district",
            OneHotEncoder(handle_unknown="ignore"),
            categorical_features
        ),
    ]
)


# Baseline: median prediction
dummy_model = DummyRegressor(strategy="median")
dummy_model.fit(X_train, y_train)

dummy_predictions = dummy_model.predict(X_test)


# Linear Regression
linear_model = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        ("regressor", LinearRegression()),
    ]
)

linear_model.fit(X_train, y_train)

predictions = linear_model.predict(X_test)


# Evaluation
def evaluate_model(name, actual, predicted):
    return {
        "model": name,
        "MAE": mean_absolute_error(actual, predicted),
        "RMSE": np.sqrt(mean_squared_error(actual, predicted)),
        "R2": r2_score(actual, predicted),
    }


results = pd.DataFrame([
    evaluate_model("Median baseline", y_test, dummy_predictions),
    evaluate_model("Linear Regression", y_test, predictions),
])

print("\nMODEL EVALUATION")
print(results.to_string(index=False))


# Save reports
results.to_csv(
    REPORT_DIR / "baseline_model_metrics.csv",
    index=False
)

prediction_report = pd.DataFrame({
    "actual_price_amd": y_test.values,
    "predicted_price_amd": predictions,
})

prediction_report.to_csv(
    REPORT_DIR / "linear_regression_predictions.csv",
    index=False
)

# Save trained model
joblib.dump(
    linear_model,
    MODEL_DIR / "linear_regression_baseline.joblib"
)

print("\nBaseline regression completed.")
print(f"Reports saved to: {REPORT_DIR}")
print(f"Model saved to: {MODEL_DIR}")
