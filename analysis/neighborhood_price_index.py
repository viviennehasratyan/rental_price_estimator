
from pathlib import Path

import pandas as pd

DATA_PATH = Path("data/processed/all_sources_normalized.csv")
OUTPUT_DIR = Path("reports/modeling")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(DATA_PATH)

required = [
    "district",
    "price_amount",
    "area_value",
    "price_per_sqm",
]

if not set(required).issubset(df.columns):
    raise ValueError("Required columns are missing.")

data = df[required].copy()

data = data.dropna(subset=required)

data = data[
    (data["price_amount"] > 0)
    & (data["area_value"] > 0)
    & (data["price_per_sqm"] > 0)
]

# Citywide benchmark
city_median = data["price_per_sqm"].median()

# District-level statistics
index = (
    data.groupby("district")
    .agg(
        listing_count=("price_amount", "size"),
        median_monthly_rent_amd=("price_amount", "median"),
        median_area_sqm=("area_value", "median"),
        median_price_per_sqm=("price_per_sqm", "median"),
        q1_price_per_sqm=("price_per_sqm", lambda x: x.quantile(0.25)),
        q3_price_per_sqm=("price_per_sqm", lambda x: x.quantile(0.75)),
    )
    .reset_index()
)

index["city_price_index"] = (
    index["median_price_per_sqm"] / city_median * 100
).round(2)

index["sample_reliability"] = index["listing_count"].apply(
    lambda n: (
        "Low - fewer than 20 listings"
        if n < 20
        else "Moderate - 20 to 99 listings"
        if n < 100
        else "Higher - 100 or more listings"
    )
)

index = index.sort_values(
    "city_price_index",
    ascending=False
)

index.to_csv(
    OUTPUT_DIR / "neighborhood_price_index.csv",
    index=False
)

print(f"Citywide median price per sqm: {city_median:,.2f} AMD")
print("\nNEIGHBORHOOD PRICE INDEX")
print(index.to_string(index=False))

print("\nSaved to reports/modeling/neighborhood_price_index.csv")
