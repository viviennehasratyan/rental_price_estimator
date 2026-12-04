import ast
import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path

from cleaning.loader import load_all_data
from cleaning.normalizer import normalize_all


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

EXCLUDED_LISTINGS = {
    ("bnakaran", "73132"),
    ("bnakaran", "101878"),
    ("bnakaran", "111560"),
    ("bnakaran", "109508"),
    ("estate", "118041"),
    ("bnakaran", "73131"),
    ("estate", "73131"),
    ("estate", "82205"),
    ("estate", "49418"),
}

VALID_RENTAL_PERIODS = {
    "daily", "weekly", "monthly", "yearly"
}

VALID_PRICE_STATUSES = {
    "specified", "by_agreement",
    "upon_request", "not_provided"
}

VALID_CURRENCIES = {"AMD", "USD", "EUR"}

VALID_STATUSES = {
    "active", "inactive", "removed", "unknown"
}

VALID_PROPERTY_TYPES = {
    "APARTMENT", "HOUSE", "TOWNHOUSE",
    "COMMERCIAL", "LAND"
}


def csv_value(value):
    """Convert Python values into CSV-compatible values."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (list, dict, tuple)):
        return str(value)
    return value


def write_csv(filename, records, fieldnames=None):
    """Write records to a CSV file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if fieldnames is None:
        fieldnames = list(dict.fromkeys(
            key for record in records for key in record
        ))

    path = OUTPUT_DIR / filename

    with path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore"
        )
        writer.writeheader()

        for record in records:
            writer.writerow({
                key: csv_value(record.get(key))
                for key in fieldnames
            })

    print(f"Exported {len(records)} records: {path}")


def parse_collection(value):
    """
    Convert a scraped list-like field into a Python list.

    Supports JSON/Python-style lists and simple
    comma- or semicolon-separated text.
    """
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()

    if not text:
        return []

    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple)):
            return [
                str(item).strip()
                for item in parsed
                if str(item).strip()
            ]
    except (ValueError, SyntaxError):
        pass

    separator = ";" if ";" in text else ","

    return [
        item.strip().strip("'\"")
        for item in text.split(separator)
        if item.strip()
    ]


def parse_positions(value):
    """Parse image positions while preserving their original order."""
    if value is None:
        return []

    if isinstance(value, list):
        return value

    text = str(value).strip()

    if not text:
        return []

    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple)):
            return list(parsed)
    except (ValueError, SyntaxError):
        pass

    return parse_collection(text)


def validate_record(record):
    """Validate a normalized record against known data constraints."""
    problems = []

    if not record.get("source"):
        problems.append("missing_source")

    if not record.get("external_id"):
        problems.append("missing_external_id")

    if not record.get("listing_url"):
        problems.append("missing_listing_url")

    transaction = record.get("transaction_type")

    if transaction != "rent":
        problems.append("not_a_rental_listing")

    if record.get("property_type") not in VALID_PROPERTY_TYPES:
        problems.append("invalid_property_type")

    if transaction == "rent":
        if record.get("rental_period") not in VALID_RENTAL_PERIODS:
            problems.append("missing_or_invalid_rental_period")

    if record.get("status") not in VALID_STATUSES:
        problems.append("invalid_listing_status")

    price_status = record.get("price_status")
    amount = record.get("price_amount")
    currency = record.get("currency")

    if price_status not in VALID_PRICE_STATUSES:
        problems.append("invalid_price_status")
    elif price_status == "specified":
        if amount is None or amount <= 0:
            problems.append("invalid_specified_price_amount")
        if currency not in VALID_CURRENCIES:
            problems.append("invalid_specified_price_currency")
    elif amount is not None or currency is not None:
        problems.append("non_specified_price_has_amount_or_currency")

    area = record.get("area_value")
    if area is not None and area <= 0:
        problems.append("invalid_area")

    for field in ("rooms", "bedrooms", "bathrooms"):
        value = record.get(field)
        if value is not None and value < 0:
            problems.append(f"invalid_{field}")

    for field in ("floor", "total_floors"):
        value = record.get(field)
        if value is not None and value <= 0:
            problems.append(f"invalid_{field}")

    floor = record.get("floor")
    total_floors = record.get("total_floors")

    if (
        floor is not None
        and total_floors is not None
        and floor > total_floors
    ):
        problems.append("floor_exceeds_total_floors")

    year = record.get("year_built")
    if year is not None and not 1000 <= year <= 2100:
        problems.append("invalid_year_built")

    latitude = record.get("latitude")
    longitude = record.get("longitude")

    if latitude is not None and not -90 <= latitude <= 90:
        problems.append("invalid_latitude")

    if longitude is not None and not -180 <= longitude <= 180:
        problems.append("invalid_longitude")

    if (latitude is None) != (longitude is None):
        problems.append("incomplete_coordinate_pair")

    return problems


def extract_photos(records):
    """Create one row per photo."""
    photos = []

    for record in records:
        urls = parse_collection(record.get("image_urls"))
        positions = parse_positions(record.get("image_positions"))
        primary = record.get("primary_image_url")

        if primary:
            primary = str(primary).strip()

        for index, url in enumerate(urls):
            if not url:
                continue

            position = positions[index] if index < len(positions) else index

            try:
                display_order = int(position)
                if display_order < 0:
                    display_order = index
            except (ValueError, TypeError):
                display_order = index

            photos.append({
                "source_file": record.get("source_file"),
                "external_id": record.get("external_id"),
                "image_url": url,
                "display_order": display_order,
                "is_primary": url == primary,
            })

        # Preserve a primary image even if it is not in image_urls.
        if primary and primary not in urls:
            photos.append({
                "source_file": record.get("source_file"),
                "external_id": record.get("external_id"),
                "image_url": primary,
                "display_order": 0,
                "is_primary": True,
            })

    # Remove duplicate photo relationships.
    unique = {}
    for photo in photos:
        key = (
            photo["source_file"],
            photo["external_id"],
            photo["image_url"]
        )
        unique[key] = photo

    return list(unique.values())


def extract_amenities(records):
    """Create one row per listing-amenity relationship."""
    amenities = []

    for record in records:
        values = parse_collection(record.get("amenities"))

        seen = set()

        for value in values:
            normalized = value.strip()

            if not normalized:
                continue

            key = normalized.casefold()

            if key in seen:
                continue

            seen.add(key)

            amenities.append({
                "source_file": record.get("source_file"),
                "external_id": record.get("external_id"),
                "amenity_raw": normalized,
            })

    return amenities


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load original records.
    raw_records = load_all_data()

    # 2. Normalize records.
    normalized_records, issues = normalize_all(raw_records)

    # 3. Classify records.
    clean_records = []
    review_records = []
    excluded_records = []
    master_records = []

    for record in normalized_records:
        key = (
            record.get("source_file"),
            str(record.get("external_id"))
        )

        if key in EXCLUDED_LISTINGS:
            classification = "excluded"
            record["exclusion_reason"] = (
                "unresolved_rental_period"
                if key in {
                    ("estate", "118041"),
                    ("bnakaran", "73131"),
                }
                else "incorrectly_scraped_sale_listing"
            )
            excluded_records.append(record)

        else:
            problems = validate_record(record)

            if problems:
                classification = "review"
                record["review_reasons"] = "|".join(problems)
                review_records.append(record)
            else:
                classification = "clean"
                record["review_reasons"] = None
                clean_records.append(record)

        master_record = record.copy()
        master_record["processing_status"] = classification
        master_records.append(master_record)

    # 4. Extract photos and amenities from all records.
    photos = extract_photos(normalized_records)
    amenities = extract_amenities(normalized_records)

    # 5. Export datasets.
    write_csv("listings_clean.csv", clean_records)
    write_csv("listings_review.csv", review_records)
    write_csv("listings_excluded.csv", excluded_records)
    write_csv("listings_master.csv", master_records)
    write_csv("listing_photos.csv", photos, [
        "source_file", "external_id", "image_url",
        "display_order", "is_primary"
    ])
    write_csv("listing_amenities.csv", amenities, [
        "source_file", "external_id", "amenity_raw"
    ])
    write_csv("normalization_issues.csv", issues, [
        "source", "external_id", "issue"
    ])

    # 6. Generate quality report.
    issue_counts = Counter(item["issue"] for item in issues)

    review_counts = Counter(
        reason
        for record in review_records
        for reason in record["review_reasons"].split("|")
    )

    source_counts = Counter(
        (record.get("source_file"), record.get("processing_status"))
        for record in master_records
    )

    report = [
        "DATA QUALITY REPORT",
        "=" * 50,
        f"Raw records loaded: {len(raw_records)}",
        f"Clean records: {len(clean_records)}",
        f"Review records: {len(review_records)}",
        f"Excluded records: {len(excluded_records)}",
        f"Master records: {len(master_records)}",
        f"Photo records: {len(photos)}",
        f"Amenity records: {len(amenities)}",
        f"Normalization issues: {len(issues)}",
        "",
        "RECORDS BY SOURCE AND CLASSIFICATION",
    ]

    for (source, status), count in sorted(source_counts.items()):
        report.append(f"{source} - {status}: {count}")

    report.extend(["", "REVIEW REASONS"])

    for reason, count in sorted(review_counts.items()):
        report.append(f"{reason}: {count}")

    report.extend(["", "NORMALIZATION ISSUE SUMMARY"])

    for issue, count in sorted(issue_counts.items()):
        report.append(f"{issue}: {count}")

    report.extend(["", "NULL VALUES IN CLEAN DATA"])

    if clean_records:
        fields = list(dict.fromkeys(
            field for record in clean_records for field in record
        ))

        for field in fields:
            count = sum(
                record.get(field) is None
                for record in clean_records
            )
            if count:
                report.append(f"{field}: {count}")

    report_path = OUTPUT_DIR / "data_quality_report.txt"
    report_path.write_text("\n".join(report), encoding="utf-8")

    print("\n" + "\n".join(report))
    print("\nDATA PREPARATION COMPLETED")


if __name__ == "__main__":
    main()
