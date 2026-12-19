from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from modeling_features import load_training_frame, make_preprocessor, prepare_model_data

DATA_PATH = Path("data/processed/yerevan_rentals_modeling.csv")
REPORT_DIR = Path("reports/modeling")
MODEL_DIR = Path("models")
REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

frame = load_training_frame(DATA_PATH)
X, y = prepare_model_data(frame)
print(f"Loaded {len(X)} usable records")

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, random_state=42
)

dummy_model = DummyRegressor(strategy="median")
dummy_model.fit(X_train, y_train)
dummy_predictions = dummy_model.predict(X_test)

linear_model = Pipeline([
    ("preprocessor", make_preprocessor()),
    ("regressor", LinearRegression()),
])
linear_model.fit(X_train, y_train)
predictions = linear_model.predict(X_test)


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
results.to_csv(REPORT_DIR / "baseline_model_metrics.csv", index=False)

pd.DataFrame({
    "actual_price_amd": y_test.values,
    "predicted_price_amd": predictions,
}).to_csv(REPORT_DIR / "linear_regression_predictions.csv", index=False)

joblib.dump(linear_model, MODEL_DIR / "linear_regression_baseline.joblib")
print("\nBaseline regression completed.")
