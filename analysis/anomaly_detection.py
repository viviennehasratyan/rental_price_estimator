
from pathlib import Path

import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


DATA_PATH = Path("data/processed/all_sources_normalized.csv")
OUTPUT_DIR = Path("reports/data_quality")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(DATA_PATH)

numeric_features = [
    "area_value",
    "rooms",
    "floor",
    "total_floors",
    "price_per_sqm",
]

categorical_features = ["district"]

features = numeric_features + categorical_features

data = df.dropna(subset=features).copy()

preprocessor = ColumnTransformer([
    ("numeric", StandardScaler(), numeric_features),
    ("district", OneHotEncoder(handle_unknown="ignore"),
     categorical_features),
])

detector = Pipeline([
    ("preprocessor", preprocessor),
    ("isolation_forest", IsolationForest(
        n_estimators=300,
        contamination="auto",
        random_state=42,
        n_jobs=-1,
    )),
])

print(f"Analyzing {len(data)} listings...")

detector.fit(data[features])

predictions = detector.predict(data[features])
scores = detector.decision_function(data[features])

data["anomaly_flag"] = predictions == -1
data["anomaly_score"] = scores

# Save all flagged records for manual review
anomalies = data[data["anomaly_flag"]].copy()

output_columns = [
    "source",
    "external_id",
    "listing_url",
    "district",
    "price_amount",
    "area_value",
    "rooms",
    "floor",
    "total_floors",
    "price_per_sqm",
    "anomaly_score",
]

output_columns = [
    col for col in output_columns if col in anomalies.columns
]

anomalies = anomalies[output_columns].sort_values(
    "anomaly_score"
)

anomalies.to_csv(
    OUTPUT_DIR / "isolation_forest_anomalies.csv",
    index=False,
)

# Summary by district
summary = (
    data.groupby("district")
    .agg(
        listing_count=("anomaly_flag", "size"),
        anomaly_count=("anomaly_flag", "sum"),
    )
    .reset_index()
)

summary["anomaly_percentage"] = (
    summary["anomaly_count"] / summary["listing_count"] * 100
).round(2)

summary.to_csv(
    OUTPUT_DIR / "anomaly_summary_by_district.csv",
    index=False,
)

print("\nANOMALY DETECTION SUMMARY")
print(f"Total analyzed: {len(data)}")
print(f"Flagged anomalies: {len(anomalies)}")
print(
    f"Flagged percentage: "
    f"{len(anomalies) / len(data) * 100:.2f}%"
)

print("\nANOMALIES BY DISTRICT")
print(summary.to_string(index=False))

print("\nReports saved to:", OUTPUT_DIR)
