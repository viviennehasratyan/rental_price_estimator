
import csv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

RAW_FILES = {
    "bnakaran": (
        PROJECT_ROOT
        / "data/raw/bnakaran/listings_bnakaran_2026-12-02.csv"
    ),
    "estate": (
        PROJECT_ROOT
        / "data/raw/estate/listings_estate_2026-12-02.csv"
    ),
    "list": (
        PROJECT_ROOT
        / "data/raw/list/listam_apartments.csv"
    ),
    "wse": (
        PROJECT_ROOT / "data/raw/wse/wse_yerevan_rentals.csv"
    ),
    "kvartal": (
        PROJECT_ROOT / "data/raw/kvartal/yerevan_rentals_handoff.csv"
    ),
}


def load_csv(file_path: Path, source_name: str) -> list[dict]:
    """Load one raw CSV file without modifying it."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Raw CSV not found: {file_path}"
        )

    with file_path.open(
        mode="r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError(
                f"CSV has no header: {file_path}"
            )

        records = []

        for row in reader:
            row["source_file"] = source_name

            if source_name == "kvartal" and row.get("source") != "kvartal.am":
                continue

            records.append(row)

    return records


def load_all_data() -> list[dict]:
    """Load and combine all configured raw datasets."""

    all_records = []

    for source_name, file_path in RAW_FILES.items():

        records = load_csv(file_path, source_name)

        print(
            f"Loaded {len(records)} records from {source_name}"
        )

        all_records.extend(records)

    print(
        f"\nTotal records loaded: {len(all_records)}"
    )

    return all_records
