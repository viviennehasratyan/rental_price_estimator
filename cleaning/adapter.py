"""Source adapters for the five preserved RentScope raw datasets.

The adapters add a common field vocabulary without deleting or mutating any
source-specific columns. Raw files remain the immutable source of truth.
"""
from __future__ import annotations

import re


def _first(record: dict, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() and str(value).strip().lower() != "nan":
            return value
    return None


def extract_rental_period(raw_text):
    text = str(raw_text or "").lower()
    patterns = {
        "monthly": r"ամսական|ամսով|ամսեկան|/mo\b|\bmonthly\b",
        "daily": r"օրական|օրավարձով|օրով|\bdaily\b|/day\b",
        "weekly": r"շաբաթական|շաբաթով|\bweekly\b|/week\b",
        "yearly": r"տարեկան|տարով|\byearly\b|/year\b",
    }
    for period, pattern in patterns.items():
        if re.search(pattern, text, re.I):
            return period
    return None


def extract_property_type(title, raw_text):
    text = f"{title or ''} {raw_text or ''}".lower()
    if "բնակարան" in text or "apartment" in text:
        return "APARTMENT"
    return None


def extract_rooms(title, raw_text):
    text = f"{title or ''} {raw_text or ''}"
    match = re.search(r"(\d+)\s*(?:սենյակ|room)", text, re.I)
    return int(match.group(1)) if match else None


DISTRICT_MAPPING = {
    "կենտրոն": "Kentron", "մեծ կենտրոն": "Kentron", "փոքր կենտրոն": "Kentron",
    "արաբկիր": "Arabkir", "աջափնյակ": "Ajapnyak", "դավթաշեն": "Davtashen",
    "մալաթիա-սեբաստիա": "Malatia-Sebastia", "նոր նորք": "Nor Nork",
    "քանաքեռ-զեյթուն": "Kanaker-Zeytun", "ավան": "Avan", "շենգավիթ": "Shengavit",
    "էրեբունի": "Erebuni", "նորք-մարաշ": "Nork-Marash", "նուբարաշեն": "Nubarashen",
}


def normalize_list_district(location_text):
    text = str(location_text or "").strip()
    if not text or text.lower() == "nan":
        return None
    return DISTRICT_MAPPING.get(text.lower(), text if text in set(DISTRICT_MAPPING.values()) else None)


def extract_transaction_type(title, raw_text):
    text = f"{title or ''} {raw_text or ''}".lower()
    period = extract_rental_period(text)
    if period or re.search(r"վարձով|վարձակալ|\brent(?:al)?\b", text, re.I):
        return "rent"
    if re.search(r"վաճառվում|վաճառք|\bfor sale\b|\bsale\b", text, re.I):
        return "sale"
    return None


def adapt_record(record: dict) -> dict:
    """Map one raw source row into the shared normalizer contract."""
    adapted = record.copy()
    source = str(record.get("source_file") or record.get("source") or "").lower()
    adapted["source_file"] = source

    if source == "list" and _first(record, "price_period") and _first(record, "property_type") and not _first(record, "title"):
        # Seven List.am rows are also present in the mixed-source handoff file.
        # They use the structured schema rather than the main List.am schema.
        adapted.update({
            "price_amount": _first(record, "price_amount", "price"),
            "price_original_text": _first(record, "price_original_text", "original_price"),
            "area_value": _first(record, "area_value", "area_sqm"),
            "area_unit": "sqm",
            "district": _first(record, "district"),
            "address": _first(record, "address"),
            "description": _first(record, "description"),
            "currency": _first(record, "currency"),
            "rooms": _first(record, "rooms"),
            "floor": _first(record, "floor"),
            "total_floors": _first(record, "total_floors"),
            "latitude": _first(record, "latitude"),
            "longitude": _first(record, "longitude"),
            "published_at": _first(record, "published_at"),
            "scraped_at": _first(record, "scraped_at"),
            "rental_period": _first(record, "price_period"),
            "property_type": str(_first(record, "property_type") or "").upper() or None,
            "transaction_type": _first(record, "transaction_type"),
            "price_status": "specified" if _first(record, "price") else "not_provided",
        })

    elif source == "list":
        title = _first(record, "title")
        description = _first(record, "raw_text")
        period = extract_rental_period(description) or extract_rental_period(title)
        adapted.update({
            "price_amount": _first(record, "price_amount", "price"),
            "area_value": _first(record, "area_value", "area_sqm"),
            "area_unit": "sqm",
            "district": normalize_list_district(_first(record, "location_text", "district")),
            "description": description,
            "currency": _first(record, "currency"),
            "rooms": _first(record, "rooms") or extract_rooms(title, description),
            "floor": _first(record, "floor"),
            "total_floors": _first(record, "total_floors"),
            "listing_url": _first(record, "listing_url"),
            "external_id": _first(record, "external_id"),
            "title": title,
            "rental_period": period,
            "property_type": extract_property_type(title, description),
            "transaction_type": extract_transaction_type(title, description),
            "price_status": "specified" if _first(record, "price") else "not_provided",
            "price_original_text": _first(record, "price_original_text", "raw_text"),
        })

    elif source in {"wse", "kvartal"}:
        period = _first(record, "rental_period", "price_period")
        adapted.update({
            "price_amount": _first(record, "price_amount", "price"),
            "price_original_text": _first(record, "price_original_text", "original_price"),
            "area_value": _first(record, "area_value", "area_sqm"),
            "area_unit": "sqm",
            "rental_period": period,
            "property_type": str(_first(record, "property_type") or "").upper() or None,
            "transaction_type": _first(record, "transaction_type"),
            "district": _first(record, "district"),
            "address": _first(record, "address"),
            "description": _first(record, "description"),
            "currency": _first(record, "currency"),
            "rooms": _first(record, "rooms"),
            "floor": _first(record, "floor"),
            "total_floors": _first(record, "total_floors"),
            "latitude": _first(record, "latitude"),
            "longitude": _first(record, "longitude"),
            "published_at": _first(record, "published_at"),
            "scraped_at": _first(record, "scraped_at"),
            "listing_url": _first(record, "listing_url"),
            "external_id": _first(record, "external_id"),
            "price_status": "specified" if _first(record, "price") else "not_provided",
        })

    elif source in {"bnakaran", "estate"}:
        # These two CSVs already contain flattened, structured property fields.
        # Pass them through explicitly; the previous adapter omitted both.
        adapted.update({
            "price_amount": _first(record, "price_amount", "price"),
            "area_value": _first(record, "area_value", "area_sqm"),
            "area_unit": _first(record, "area_unit") or "sqm",
            "district": _first(record, "district"),
            "address": _first(record, "address"),
            "property_type": _first(record, "property_type"),
            "transaction_type": _first(record, "transaction_type"),
            "rental_period": _first(record, "rental_period"),
            "currency": _first(record, "currency"),
            "price_status": _first(record, "price_status") or ("specified" if _first(record, "price_amount") else "not_provided"),
            "price_original_text": _first(record, "price_original_text"),
            "construction_type": _first(record, "construction_type"),
            "year_built": _first(record, "year_built"),
            "is_new_build": _first(record, "is_new_build"),
            "rooms": _first(record, "rooms"),
            "bedrooms": _first(record, "bedrooms"),
            "bathrooms": _first(record, "bathrooms"),
            "floor": _first(record, "floor"),
            "total_floors": _first(record, "total_floors"),
            "title": _first(record, "title"),
            "description": _first(record, "description"),
            "listing_url": _first(record, "listing_url"),
            "external_id": _first(record, "external_id"),
            "published_at": _first(record, "published_at"),
            "scraped_at": _first(record, "scraped_at"),
            "status": _first(record, "status"),
            "amenities": _first(record, "amenities"),
            "image_urls": _first(record, "image_urls"),
            "image_positions": _first(record, "image_positions"),
            "primary_image_url": _first(record, "primary_image_url"),
            "parse_warnings": _first(record, "parse_warnings"),
        })

    return adapted


def adapt_all(records):
    return [adapt_record(record) for record in records]
