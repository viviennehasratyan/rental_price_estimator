
import csv
import json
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


RAW_JSONL_FILES = {
    "bnakaran": PROJECT_ROOT / "data/raw/bnakaran/listings_bnakaran_2026-12-02.jsonl",
    "estate": PROJECT_ROOT / "data/raw/estate/listings_estate_2026-12-02.jsonl",
}


def _is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _load_jsonl_index(path: Path) -> dict[str, dict]:
    """Read richer source-native JSONL records keyed by external ID."""
    if not path.exists():
        return {}
    index = {}
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            item = json.loads(line)
            key = str(item.get("external_id") or "")
            if key:
                index[key] = item
    return index


def _enrich_from_jsonl(row: dict, source_name: str, jsonl_index: dict[str, dict]) -> dict:
    """Fill CSV gaps from the matching raw JSONL record; never overwrite CSV values."""
    item = jsonl_index.get(str(row.get("external_id") or ""))
    if not item:
        return row

    for field in ("title", "description", "transaction_type", "rental_period", "published_at", "status"):
        if _is_blank(row.get(field)) and not _is_blank(item.get(field)):
            row[field] = item[field]

    prop = item.get("property") or {}
    for field in ("property_type", "district", "address", "rooms", "bedrooms", "bathrooms", "floor", "total_floors", "construction_type", "year_built", "is_new_build", "latitude", "longitude"):
        if _is_blank(row.get(field)) and not _is_blank(prop.get(field)):
            row[field] = prop[field]
    area = prop.get("area") or {}
    if _is_blank(row.get("area_value")) and not _is_blank(area.get("value")):
        row["area_value"] = area["value"]
    if _is_blank(row.get("area_unit")) and not _is_blank(area.get("unit")):
        row["area_unit"] = area["unit"]

    price = item.get("price") or {}
    for row_field, json_field in (("price_status", "status"), ("price_amount", "amount"), ("currency", "currency"), ("price_original_text", "original_text")):
        if _is_blank(row.get(row_field)) and not _is_blank(price.get(json_field)):
            row[row_field] = price[json_field]

    if _is_blank(row.get("amenities")) and item.get("amenities"):
        row["amenities"] = item["amenities"]
    if _is_blank(row.get("image_urls")) and item.get("images"):
        row["image_urls"] = [image.get("image_url") for image in item["images"] if image.get("image_url")]
    if _is_blank(row.get("source_specific")) and item.get("source_specific"):
        row["source_specific"] = item["source_specific"]
    if _is_blank(row.get("parse_warnings")) and item.get("parse_warnings"):
        row["parse_warnings"] = item["parse_warnings"]
    return row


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
        jsonl_index = _load_jsonl_index(RAW_JSONL_FILES[source_name]) if source_name in RAW_JSONL_FILES else {}

        for row in reader:
            row = _enrich_from_jsonl(row, source_name, jsonl_index)
            row["source_file"] = source_name

            # The handoff CSV also contains seven List.am rows. Keep them:
            # six overlap the main List.am export and one is an additional row.
            # Canonicalize their adapter key while preserving raw `source`.
            actual_source = (row.get("source") or "").strip().lower()
            if actual_source == "list.am":
                row["source_file"] = "list"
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
