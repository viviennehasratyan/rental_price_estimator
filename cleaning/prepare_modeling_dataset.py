"""Build the AMD-denominated monthly-rent model dataset from latest clean rows.

No scraping is performed. The source clean CSV and raw data are never modified.
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd

from cleaning.building_features import (
    combined_listing_text,
    infer_building_type,
    infer_new_build,
    infer_renovation_condition,
    normalize_construction_type,
)

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
INPUT = PROCESSED / "listings_clean.csv"
OUTPUT = PROCESSED / "yerevan_rentals_modeling.csv"

# Keep the project's existing reference conversion table and its stated date.
# Replace this table only when a newly verified CBA rate set is supplied.
EXCHANGE_RATES_TO_AMD = {
    "AMD": 1.0,
    "USD": 359.84,
    "EUR": 388.41,
    "RUB": 4.3396,
}
EXCHANGE_RATE_DATE = "2026-12-04"
CONFIRMED_OUTLIERS = {
    ("list", "21488429"),
    ("list", "995428528"),
}


def build() -> pd.DataFrame:
    if not INPUT.exists():
        raise FileNotFoundError(
            f"Missing {INPUT}. Run `python -m cleaning.main` first."
        )

    frame = pd.read_csv(INPUT, dtype={"external_id": "string", "source_file": "string"}, low_memory=False)
    required = {
        "source_file", "external_id", "listing_url", "transaction_type",
        "rental_period", "price_amount", "currency", "price_status", "area_value",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Clean dataset is missing required columns: {missing}")

    # The prediction target is monthly rent in AMD. Do not mix daily rents,
    # sales, unknown periods, or missing/invalid prices into this target.
    frame["transaction_type"] = frame["transaction_type"].astype("string").str.casefold()
    frame["rental_period"] = frame["rental_period"].astype("string").str.casefold()
    frame["currency_original"] = frame["currency"].astype("string").str.upper().str.strip()
    frame["price_amount_original"] = pd.to_numeric(frame["price_amount"], errors="coerce")
    frame["area_value"] = pd.to_numeric(frame["area_value"], errors="coerce")

    frame = frame[
        frame["transaction_type"].eq("rent")
        & frame["rental_period"].eq("monthly")
        & frame["price_status"].astype("string").str.casefold().eq("specified")
        & frame["price_amount_original"].gt(0)
        & frame["area_value"].gt(0)
    ].copy()

    frame["source_file"] = frame["source_file"].astype("string").str.strip()
    frame["external_id"] = frame["external_id"].astype("string").str.strip()
    outlier_mask = pd.Series(
        [(source, external_id) in CONFIRMED_OUTLIERS
         for source, external_id in zip(frame["source_file"], frame["external_id"])],
        index=frame.index,
    )
    frame = frame.loc[~outlier_mask].copy()

    unsupported = sorted(set(frame["currency_original"].dropna()) - set(EXCHANGE_RATES_TO_AMD))
    if unsupported:
        raise ValueError(f"No AMD exchange rate configured for currencies: {unsupported}")

    frame["exchange_rate_to_amd"] = frame["currency_original"].map(EXCHANGE_RATES_TO_AMD)
    frame["exchange_rate_date"] = EXCHANGE_RATE_DATE
    frame["price_amount"] = frame["price_amount_original"] * frame["exchange_rate_to_amd"]
    frame["currency"] = "AMD"
    frame["price_per_sqm"] = frame["price_amount"] / frame["area_value"]

    # Re-derive building features from the latest normalized row, including
    # listing URL slugs used by Bnakaran, while retaining original source text.
    for index, row in frame.iterrows():
        record = row.to_dict()
        text = combined_listing_text(record)

        raw_type_value = record.get("construction_type_raw")

        if pd.isna(raw_type_value):
            raw_type_value = record.get("construction_type")

        raw_type = (
            raw_type_value
            if pd.notna(raw_type_value) and str(raw_type_value).strip()
            else None
        )

        construction = normalize_construction_type(raw_type, text)

        new_build = infer_new_build(record.get("is_new_build"), text)

        existing_renovation = record.get("renovation_condition")

        renovation = (
            existing_renovation
            if pd.notna(existing_renovation) and str(existing_renovation).strip()
            else infer_renovation_condition(text)
        )

        frame.at[index, "construction_type"] = construction
        frame.at[index, "is_new_build"] = new_build
        frame.at[index, "renovation_condition"] = renovation

        frame.at[index, "building_type"] = infer_building_type(
            construction, new_build, text
        )

    # Explicit new-build evidence must always reach the model-facing category.
    inconsistent_new_build = frame["is_new_build"].eq(True) & ~frame["building_type"].fillna("").str.contains("New Build", regex=False)
    if inconsistent_new_build.any():
        raise ValueError(
            f"{int(inconsistent_new_build.sum())} rows are marked is_new_build=True "
            "but lack a New Build building_type category."
        )

    # Stable row order and unique source/external key are import prerequisites.
    duplicate_keys = frame.duplicated(["source_file", "external_id"], keep=False)
    if duplicate_keys.any():
        examples = frame.loc[duplicate_keys, ["source_file", "external_id"]].head(10).to_dict("records")
        raise ValueError(f"Duplicate source/external_id keys in modeling data: {examples}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    return frame


def main() -> None:
    frame = build()
    print(f"Modeling records written: {len(frame):,}")
    print(f"Building type known: {frame['building_type'].notna().sum():,}")
    print(f"Construction type known: {frame['construction_type'].notna().sum():,}")
    print(f"New build TRUE: {frame['is_new_build'].eq(True).sum():,}")
    print(f"Unknown building type: {frame['building_type'].isna().sum():,}")
    print(f"Price target currency: {frame['currency'].dropna().unique().tolist()}")
    print(f"Exchange rate reference date: {EXCHANGE_RATE_DATE}")
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    main()
