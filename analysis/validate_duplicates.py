from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "data/processed/all_sources_normalized.csv"
OUTPUT_DIR = ROOT / "reports/data_quality"

df = pd.read_csv(INPUT_FILE, dtype={"external_id": str})

# Duplicate source + external ID
duplicate_ids = df[
    df.duplicated(
        subset=["source", "external_id"],
        keep=False
    )
].sort_values(["source", "external_id"])

# Duplicate non-empty listing URLs
valid_urls = df["listing_url"].notna() & (
    df["listing_url"].astype(str).str.strip() != ""
)

duplicate_urls = df[
    valid_urls
    & df.duplicated(
        subset=["listing_url"],
        keep=False
    )
].sort_values("listing_url")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

duplicate_ids.to_csv(
    OUTPUT_DIR / "duplicate_external_ids.csv",
    index=False
)

duplicate_urls.to_csv(
    OUTPUT_DIR / "duplicate_listing_urls.csv",
    index=False
)

print("\nDUPLICATE VALIDATION")
print("Total listings:", len(df))
print("Duplicate source + ID records:", len(duplicate_ids))
print("Duplicate listing URL records:", len(duplicate_urls))
print("\nDuplicate validation completed.")
