
import csv
from pathlib import Path

from cleaning.loader import load_all_data
from cleaning.normalizer import normalize_all


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_COLUMNS = [
    "source",
    "source_file",
    "external_id",
    "listing_url",
    "property_type",
    "transaction_type",
    "rental_period",
    "district",
    "address",
    "rooms",
    "bedrooms",
    "bathrooms",
    "area_value",
    "area_unit",
    "floor",
    "total_floors",
    "price_amount",
    "currency",
    "price_status",
    "price_original_text",
    "description",
    "latitude",
    "longitude",
    "published_at",
    "scraped_at",
    "district_raw",
    "property_type_raw",
    "transaction_type_raw",
    "rental_period_raw",
    "area_unit_raw",
    "construction_type",
    "construction_type_raw",
    "is_new_build",
    "renovation_condition",
    "building_type",
    "year_built",
]


def export_csv(records, output_path, columns):
    """Write records to a CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=columns,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(records)

    print(f"Exported {len(records)} records to {output_path}")


def main():
    records = load_all_data()
    normalized, issues = normalize_all(records)

    for source in ("wse", "kvartal"):
        source_records = [
            record
            for record in normalized
            if record.get("source_file") == source
        ]

        legacy_folder = {"wse": "wse.am", "kvartal": "kvartal.am"}[source]
        legacy_filename = {"wse": "wse_am", "kvartal": "kvartal_am"}[source]
        output_path = (
            PROJECT_ROOT
            / "data"
            / "processed"
            / legacy_folder
            / f"{legacy_filename}_yerevan_rentals_cleaned.csv"
        )

        export_csv(source_records, output_path, OUTPUT_COLUMNS)

    website_issues = []

    for issue in issues:
        if issue["source"] in {"wse", "kvartal"}:
            matching_record = next(
                (
                    record
                    for record in normalized
                    if record.get("source_file") == issue["source"]
                    and record.get("external_id") == issue["external_id"]
                ),
                {},
            )

            website_issues.append({
                "source_file": issue["source"],
                "source": matching_record.get("source"),
                "external_id": issue["external_id"],
                "issue": issue["issue"],
            })

    issues_path = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / "website_quality_issues.csv"
    )

    export_csv(
        website_issues,
        issues_path,
        ["source_file", "source", "external_id", "issue"],
    )


if __name__ == "__main__":
    main()
