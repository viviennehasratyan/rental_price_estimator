
from pathlib import Path

import pandas as pd


# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT / "data" / "processed" /
    "all_sources_normalized.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT / "reports" / "data_quality"
)


# --------------------------------------------------
# IQR OUTLIER DETECTION
# --------------------------------------------------

def detect_iqr_outliers(df, column):

    q1 = df[column].quantile(0.25)
    q3 = df[column].quantile(0.75)

    iqr = q3 - q1

    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    flag = (
        (df[column] < lower_bound) |
        (df[column] > upper_bound)
    )

    return flag, lower_bound, upper_bound


# --------------------------------------------------
# MAIN ANALYSIS
# --------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        INPUT_FILE,
        dtype={"external_id": str}
    )

    variables = [
        "price_amount",
        "area_value",
        "price_per_sqm",
    ]

    summary = []

    for column in variables:

        flag, lower, upper = detect_iqr_outliers(
            df,
            column
        )

        flag_name = f"{column}_outlier"

        df[flag_name] = flag.fillna(False)

        summary.append({
            "variable": column,
            "lower_threshold": lower,
            "upper_threshold": upper,
            "outlier_count": int(flag.sum()),
            "missing_count": int(df[column].isna().sum()),
        })

    # --------------------------------------------------
    # COMBINED OUTLIER FLAGS
    # --------------------------------------------------

    flag_columns = [
        f"{column}_outlier"
        for column in variables
    ]

    df["any_outlier"] = df[flag_columns].any(axis=1)

    # --------------------------------------------------
    # SAVE RESULTS
    # --------------------------------------------------

    outliers = df[df["any_outlier"]].copy()

    summary_df = pd.DataFrame(summary)

    outliers.to_csv(
        OUTPUT_DIR / "potential_outliers_iqr.csv",
        index=False
    )

    summary_df.to_csv(
        OUTPUT_DIR / "outlier_summary_iqr.csv",
        index=False
    )

    print("\nOUTLIER DETECTION SUMMARY")
    print(summary_df.to_string(index=False))

    print("\nTOTAL RECORDS:", len(df))
    print("RECORDS FLAGGED:", len(outliers))

    print(
        "\nReports saved to:",
        OUTPUT_DIR
    )


if __name__ == "__main__":
    main()
