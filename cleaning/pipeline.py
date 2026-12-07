import pandas as pd

from cleaning.loader import load_all_data
from cleaning.adapter import adapt_all
from cleaning.normalizer import normalize_all


def run_pipeline():
    print("\nSTARTING DATA CLEANING PIPELINE\n")

    # 1. Load raw records from all sources
    records = load_all_data()

    # 2. Adapt source-specific fields
    adapted_records = adapt_all(records)

    # 3. Normalize records using shared rules
    normalized_records, issues = normalize_all(adapted_records)

    # 4. Convert normalized records to a DataFrame
    df = pd.DataFrame(normalized_records)
    all_records_df = df.copy()

    # 5. Keep listings from Yerevan's 12 administrative districts only.
    YEREVAN_DISTRICTS = {
        "Ajapnyak",
        "Arabkir",
        "Avan",
        "Davtashen",
        "Erebuni",
        "Kanaker-Zeytun",
        "Kentron",
        "Malatia-Sebastia",
        "Nor Nork",
        "Nork-Marash",
        "Nubarashen",
        "Shengavit",
    }

    df["district"] = df["district"].astype("string").str.strip()

    before_filter = len(df)
    df = df[df["district"].isin(YEREVAN_DISTRICTS)].copy()

    print(f"Excluded non-Yerevan locations: {before_filter - len(df)}")
    print(f"Yerevan listings retained: {len(df)}")

    # 6. Keep rental listings only.
    before_rent_filter = len(df)

    df = df[
        df["transaction_type"].astype("string").str.lower().eq("rent")
    ].copy()

    print(f"Excluded non-rental listings: {before_rent_filter - len(df)}")
    print(f"Yerevan rental listings retained: {len(df)}")

        # 7. Separate listings with unknown rental periods for review.
    unknown_period_df = df[
        df["rental_period"].isna() |
        df["rental_period"].astype("string").str.strip().eq("")
    ].copy()

    print(
        f"Listings with unknown rental period saved for review: "
        f"{len(unknown_period_df)}"
    )

    # Keep only listings with a known rental period.
    df = df[
        df["rental_period"].notna() &
        df["rental_period"].astype("string").str.strip().ne("")
    ].copy()

    print(f"Listings with known rental period retained: {len(df)}")

    # --------------------------------------------------
    # CURRENCY NORMALIZATION
    # --------------------------------------------------

    # Preserve original price and currency.
    df["price_amount_original"] = pd.to_numeric(
        df["price_amount"],
        errors="coerce"
    )

    df["currency_original"] = (
        df["currency"].astype("string").str.upper().str.strip()
    )

    # Reference rates: AMD per currency unit.
    # These must be verified against the CBA before use.
    EXCHANGE_RATES = {
        "AMD": 1.0,
        "USD": 359.84,
        "EUR": 388.41,
        "RUB": 4.3396,
    }

    df["exchange_rate_to_amd"] = (
        df["currency_original"].map(EXCHANGE_RATES)
    )

    # Record the reference exchange-rate date.
    EXCHANGE_RATE_DATE = "2026-12-04"

    df["exchange_rate_date"] = EXCHANGE_RATE_DATE

    # Stop if any currency has no defined conversion rate.
    unsupported_currencies = (
    df.loc[
        df["price_amount_original"].notna() &
        (df["price_amount_original"] > 0) &
        df["exchange_rate_to_amd"].isna(),
        "currency_original"
    ]
    .value_counts(dropna=False)
)

    if not unsupported_currencies.empty:
        raise ValueError(
            "Unsupported currencies found:\n"
            f"{unsupported_currencies}"
        )

    # Convert every listing price to AMD.
    df["price_amount"] = (
        df["price_amount_original"] *
        df["exchange_rate_to_amd"]
    )

    df["currency"] = "AMD"

    # 8. Exclude records with invalid prices or areas.
    before_validation = len(df)

    df = df[
        (pd.to_numeric(df["price_amount"], errors="coerce") > 0) &
        (pd.to_numeric(df["area_value"], errors="coerce") > 0)
    ].copy()

    print(
        f"Excluded records with invalid price or area: "
        f"{before_validation - len(df)}"
    )
    print(f"Valid records retained: {len(df)}")  

    # --------------------------------------------------
    # CONFIRMED OUTLIER EXCLUSIONS
    # --------------------------------------------------

    CONFIRMED_OUTLIERS = {
        ("list", "21488429"): "Implausible monthly rental price",
        ("list", "995428528"): "Inconsistent apartment area and room count",
    }

    df["external_id"] = df["external_id"].astype("string").str.strip()
    df["source_file"] = df["source_file"].astype("string").str.strip()

    exclusion_mask = pd.Series(False, index=df.index)

    for (source, external_id), reason in CONFIRMED_OUTLIERS.items():

        record_mask = (
            df["source_file"].eq(source) &
            df["external_id"].eq(external_id)
        )

        if record_mask.sum() != 1:
            raise ValueError(
                f"Expected exactly one record for "
                f"{source}/{external_id}, "
                f"found {record_mask.sum()}"
            )

        exclusion_mask |= record_mask

    # Preserve excluded records for auditing.
    excluded_outliers = df.loc[exclusion_mask].copy()

    excluded_outliers["exclusion_reason"] = (
        excluded_outliers["external_id"].map({
            external_id: reason
            for (_, external_id), reason
            in CONFIRMED_OUTLIERS.items()
        })
    )

    output_dir = "data/processed"

    import os
    os.makedirs(output_dir, exist_ok=True)

    excluded_outliers.to_csv(
        f"{output_dir}/excluded_outliers.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Remove confirmed errors from modeling dataset.
    df = df.loc[~exclusion_mask].copy()

    print("\nCONFIRMED OUTLIER EXCLUSIONS")
    print("Records excluded:", len(excluded_outliers))
    print("Records retained:", len(df))


    print("\nDATASET OVERVIEW")
    print(f"Total records: {len(df)}")
    print("\nRecords by source:")
    print(df["source_file"].value_counts(dropna=False))

    # 5. Missing-value analysis
    print("\nMISSING VALUES")
    missing_report = (
        df.isna()
        .sum()
        .sort_values(ascending=False)
    )
    print(missing_report[missing_report > 0])

    # 6. Numeric validation
    numeric_columns = [
        "price_amount",
        "area_value",
        "rooms",
        "floor",
        "total_floors",
    ]

    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

    # 7. Derived feature: price per square metre
    df["price_per_sqm"] = (
        df["price_amount"] / df["area_value"]
    )

    # Keep only valid positive calculations
    df.loc[
        (df["price_amount"] <= 0) |
        (df["area_value"] <= 0),
        "price_per_sqm"
    ] = None

    # 8. Rental and location overview
    print("\nTRANSACTION TYPES")
    print(df["transaction_type"].value_counts(dropna=False))

    print("\nDISTRICTS")
    print(df["district"].value_counts(dropna=False))

    # 9. Normalization issue report
    issues_df = pd.DataFrame(issues)

    print("\nNORMALIZATION ISSUES")
    print(f"Total issues: {len(issues_df)}")

    # 10. Save intermediate results
    output_dir = "data/processed"
    import os
    os.makedirs(output_dir, exist_ok=True)

    all_records_df.to_csv(
        f"{output_dir}/all_sources_normalized.csv",
        index=False,
        encoding="utf-8-sig"
    )

    df.to_csv(
        f"{output_dir}/yerevan_rentals_modeling.csv",
        index=False,
        encoding="utf-8-sig"
    )

    unknown_period_df.to_csv(
        f"{output_dir}/unknown_rental_period_review.csv",
        index=False,
        encoding="utf-8-sig"
    )

    issues_df.to_csv(
        f"{output_dir}/normalization_issues.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\nDATA CLEANING PIPELINE COMPLETED")


if __name__ == "__main__":
    run_pipeline()