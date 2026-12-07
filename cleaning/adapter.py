import re


def extract_rental_period(raw_text):
    text = str(raw_text or "").lower()

    patterns = {
        "monthly": r"ամսական|ամսով|ամսեկան",
        "daily": r"օրական|օրավարձով|օրով",
        "weekly": r"շաբաթական|շաբաթով",
        "yearly": r"տարեկան|տարով",
    }

    for period, pattern in patterns.items():
        if re.search(pattern, text):
            return period

    return None


def extract_property_type(title, raw_text):
    text = f"{title or ''} {raw_text or ''}".lower()

    if "բնակարան" in text:
        return "APARTMENT"

    return None


def extract_rooms(title, raw_text):
    text = f"{title or ''} {raw_text or ''}".lower()
    match = re.search(r"(\d+)\s*սենյակ", text)

    if match:
        return int(match.group(1))

    return None


def normalize_list_district(location_text):
    text = str(location_text or "").strip().lower()

    district_mapping = {
        "կենտրոն": "Kentron",
        "արաբկիր": "Arabkir",
        "աջափնյակ": "Ajapnyak",
        "դավթաշեն": "Davtashen",
        "մալաթիա-սեբաստիա": "Malatia-Sebastia",
        "նոր նորք": "Nor Nork",
        "քանաքեռ-զեյթուն": "Kanaker-Zeytun",
        "ավան": "Avan",
        "շենգավիթ": "Shengavit",
        "էրեբունի": "Erebuni",
        "նորք-մարաշ": "Nork-Marash",
        "նուբարաշեն": "Nubarashen",
    }

    return district_mapping.get(text)

def extract_transaction_type(title, raw_text):
    period = extract_rental_period(raw_text)

    if period:
        return "rent"

    text = f"{title or ''} {raw_text or ''}".lower()

    if "վաճառվում" in text or "վաճառք" in text:
        return "sale"

    return None


def adapt_record(record):
    """
    Convert source-specific records into a common structure.
    Preserve all original fields.
    """
    source = record.get("source_file") or record.get("source")
    adapted = record.copy()

    if source == "list":
        adapted.update({
            "price_amount": record.get("price"),
            "area_value": record.get("area_sqm"),
            "district": normalize_list_district(
                record.get("location_text")
            ),
            "description": record.get("raw_text"),
            "currency": record.get("currency"),
            "rooms": extract_rooms(
                record.get("title"),
                record.get("raw_text")
            ),
            "floor": record.get("floor"),
            "total_floors": record.get("total_floors"),
            "listing_url": record.get("listing_url"),
            "external_id": record.get("external_id"),
            "title": record.get("title"),
            "rental_period": extract_rental_period(
                record.get("raw_text")
            ),
            "property_type": extract_property_type(
                record.get("title"),
                record.get("raw_text")
            ),
            "transaction_type": extract_transaction_type(
                record.get("title"),
                record.get("raw_text")
            ),
        })
    elif source in {"wse", "kvartal"}:
        adapted.update({
            "price_amount": record.get("price"),
            "price_original_text": record.get("original_price"),
            "area_value": record.get("area_sqm"),
            "area_unit": "sqm",
            "rental_period": record.get("price_period"),
            "property_type": (
                record.get("property_type") or ""
            ).upper() or None,
            "transaction_type": record.get("transaction_type"),
            "district": record.get("district"),
            "address": record.get("address"),
            "description": record.get("description"),
            "currency": record.get("currency"),
            "rooms": record.get("rooms"),
            "floor": record.get("floor"),
            "total_floors": record.get("total_floors"),
            "latitude": record.get("latitude"),
            "longitude": record.get("longitude"),
            "published_at": record.get("published_at"),
            "scraped_at": record.get("scraped_at"),
            "listing_url": record.get("listing_url"),
            "external_id": record.get("external_id"),
        })

    return adapted


def adapt_all(records):
    """Adapt all records to the common structure."""
    return [adapt_record(record) for record in records]