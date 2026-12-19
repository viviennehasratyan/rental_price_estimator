import pandas as pd
from pathlib import Path
import matplotlib.pyplot as plt
import seaborn as sns


# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_PATH = PROJECT_ROOT / "data" / "processed" / "all_sources_normalized.csv"

REPORT_DIR = PROJECT_ROOT / "reports" / "exploratory_analysis"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

df = pd.read_csv(DATA_PATH)

print(f"Loaded {len(df)} records")


# --------------------------------------------------
# 1. DATASET OVERVIEW
# --------------------------------------------------

overview = pd.DataFrame({
    "metric": [
        "total_listings",
        "number_of_sources",
        "number_of_districts",
        "rental_periods",
    ],
    "value": [
        len(df),
        df["source_file"].nunique(),
        df["district"].nunique(),
        df["rental_period"].nunique(),
    ],
})

overview.to_csv(
    REPORT_DIR / "dataset_overview.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 2. LISTINGS BY SOURCE
# --------------------------------------------------

source_counts = (
    df.groupby("source_file")
    .size()
    .reset_index(name="listing_count")
)

source_counts.to_csv(
    REPORT_DIR / "listings_by_source.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 3. LISTINGS BY DISTRICT
# --------------------------------------------------

district_counts = (
    df.groupby("district")
    .size()
    .reset_index(name="listing_count")
    .sort_values("listing_count", ascending=False)
)

district_counts.to_csv(
    REPORT_DIR / "listings_by_district.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 4. PRICE STATISTICS
# --------------------------------------------------

price_stats = (
    df.groupby("source_file")["price_amount"]
    .describe()
    .reset_index()
)

price_stats.to_csv(
    REPORT_DIR / "price_statistics_by_source.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 5. AREA STATISTICS
# --------------------------------------------------

area_stats = (
    df.groupby("source_file")["area_value"]
    .describe()
    .reset_index()
)

area_stats.to_csv(
    REPORT_DIR / "area_statistics_by_source.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 6. PRICE PER SQUARE METRE STATISTICS
# --------------------------------------------------

price_per_sqm_stats = (
    df.groupby("source_file")["price_per_sqm"]
    .describe()
    .reset_index()
)

price_per_sqm_stats.to_csv(
    REPORT_DIR / "price_per_sqm_statistics.csv",
    index=False,
    encoding="utf-8-sig"
)


# --------------------------------------------------
# 7. MISSING VALUES
# --------------------------------------------------

missing_values = pd.DataFrame({
    "column": df.columns,
    "missing_count": df.isna().sum().values,
    "missing_percentage": (
        df.isna().mean().values * 100
    ).round(2),
})

missing_values = missing_values.sort_values(
    "missing_count",
    ascending=False
)

missing_values.to_csv(
    REPORT_DIR / "missing_values.csv",
    index=False,
    encoding="utf-8-sig"
)

# --------------------------------------------------
# 8. POTENTIAL PRICE AND AREA OUTLIERS
# --------------------------------------------------

outlier_records = pd.concat([
    df.nsmallest(20, "price_amount"),
    df.nlargest(20, "price_amount"),
    df.nsmallest(20, "area_value"),
    df.nlargest(20, "area_value"),
]).drop_duplicates()

outlier_columns = [
    "source_file",
    "external_id",
    "district",
    "price_amount",
    "area_value",
    "rooms",
    "price_per_sqm",
    "title",
]

outlier_records[
    [col for col in outlier_columns if col in outlier_records.columns]
].to_csv(
    REPORT_DIR / "potential_outliers.csv",
    index=False,
    encoding="utf-8-sig"
)



# --------------------------------------------------
# 9. DISTRIBUTION ANALYSIS: HISTOGRAMS AND BOXPLOTS
# --------------------------------------------------

FIGURE_DIR = REPORT_DIR / "figures"
FIGURE_DIR.mkdir(parents=True, exist_ok=True)

distribution_columns = [
    "price_amount",
    "area_value",
    "price_per_sqm",
]

for column in distribution_columns:

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))

    sns.histplot(
        df[column].dropna(),
        kde=True,
        bins=30,
        ax=axes[0]
    )
    axes[0].set_title(f"{column} Distribution")

    sns.boxplot(
        x=df[column].dropna(),
        ax=axes[1]
    )
    axes[1].set_title(f"{column} Boxplot")

    plt.tight_layout()
    plt.savefig(
        FIGURE_DIR / f"{column}_distribution.png",
        dpi=300
    )
    plt.close()


# --------------------------------------------------
# 10. CORRELATION ANALYSIS
# --------------------------------------------------

numerical_columns = [
    "price_amount",
    "area_value",
    "rooms",
    "floor",
    "total_floors",
]

correlation_methods = [
    "pearson",
    "spearman",
    "kendall",
]

for method in correlation_methods:

    correlation_matrix = df[
        numerical_columns
    ].corr(method=method)

    correlation_matrix.to_csv(
        REPORT_DIR / f"{method}_correlation.csv",
        encoding="utf-8-sig"
    )

    plt.figure(figsize=(9, 7))

    sns.heatmap(
        correlation_matrix,
        annot=True,
        cmap="coolwarm",
        fmt=".2f",
        linewidths=0.5
    )

    plt.title(f"{method.capitalize()} Correlation Heatmap")
    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR / f"{method}_correlation_heatmap.png",
        dpi=300
    )

    plt.close()

print("\nVISUAL AND CORRELATION ANALYSIS COMPLETED")


# --------------------------------------------------
# COMPLETION
# --------------------------------------------------

print("\nEXPLORATORY ANALYSIS COMPLETED")
print(f"Reports saved to: {REPORT_DIR}")