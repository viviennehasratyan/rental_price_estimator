import pandas as pd
from pathlib import Path

PROCESSED_DIR = Path("data/processed")


def deduplicate_listings():
    input_path = PROCESSED_DIR / "listings_clean.csv"
    df = pd.read_csv(input_path, dtype={"external_id": str})

    estate = df[df["source"] == "estate.am"].copy()
    bnakaran = df[df["source"] == "bnakaran.com"].copy()

    estate_ids = set(estate["external_id"].dropna())

    duplicates_removed = bnakaran[
        bnakaran["external_id"].isin(estate_ids)
    ].copy()

    bnakaran_unique = bnakaran[
        ~bnakaran["external_id"].isin(estate_ids)
    ].copy()

    clean_df = pd.concat(
        [estate, bnakaran_unique],
        ignore_index=True
    )

    clean_df.to_csv(
        PROCESSED_DIR / "listings_deduplicated.csv",
        index=False
    )

    duplicates_removed.to_csv(
        PROCESSED_DIR / "listings_duplicates_removed.csv",
        index=False
    )

    print("DEDUPLICATION COMPLETED")
    print(f"Original records: {len(df)}")
    print(f"Estate.am retained: {len(estate)}")
    print(f"Bnakaran unique retained: {len(bnakaran_unique)}")
    print(f"Duplicates excluded: {len(duplicates_removed)}")
    print(f"Final modelling records: {len(clean_df)}")


if __name__ == "__main__":
    deduplicate_listings()