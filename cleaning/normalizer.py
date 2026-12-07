
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

USD_TO_AMD_RATE = Decimal("359.84")

# --------------------------------------------------
# DISTRICT MAPPING
# --------------------------------------------------

DISTRICT_MAPPING = {
    "Աջափնյակ": "Ajapnyak",
    "Արաբկիր": "Arabkir",
    "Դավթաշեն": "Davtashen",
    "Մալաթիա-Սեբաստիա": "Malatia-Sebastia",
    "Նոր Նորք": "Nor Nork",
    "Քանաքեռ-Զեյթուն": "Kanaker-Zeytun",
    "Մեծ Կենտրոն": "Kentron",
    "Փոքր Կենտրոն": "Kentron",
}

# --------------------------------------------------
# MONTH MAPPING
# --------------------------------------------------

ARMENIAN_MONTH_MAPPING = {
    "Հունվար": 1,
    "Փետրվար": 2,
    "Մարտ": 3,
    "Ապրիլ": 4,
    "Մայիս": 5,
    "Հունիս": 6,
    "Հուլիս": 7,
    "Օգոստոս": 8,
    "Սեպտեմբեր": 9,
    "Հոկտեմբեր": 10,
    "Նոյեմբեր": 11,
    "Դեկտեմբեր": 12,
}


# --------------------------------------------------
# PROPERTY TYPE MAPPING
# --------------------------------------------------

PROPERTY_TYPE_MAPPING = {
    "Բնակարան վարձակալություն": "APARTMENT",
    "Բնակարան վաճառք": "APARTMENT",
    "Վարձով բնակարաններ": "APARTMENT",
}


# --------------------------------------------------
# TRANSACTION TYPE MAPPING
# --------------------------------------------------

TRANSACTION_TYPE_MAPPING = {
    "Բնակարան վարձակալություն": "rent",
    "Բնակարան վաճառք": "sale",
    "Վարձակալություն": "rent",
}


# --------------------------------------------------
# RENTAL PERIOD MAPPING
# --------------------------------------------------

RENTAL_PERIOD_MAPPING = {
    "ամսական": "monthly",
    "ամիս": "monthly",
}


# --------------------------------------------------
# AREA UNIT MAPPING
# --------------------------------------------------

AREA_UNIT_MAPPING = {
    "ք.մ.": "sqm",
    "մ2": "sqm",
}


# --------------------------------------------------
# BASIC CONVERSION HELPERS
# --------------------------------------------------

def clean_text(value):
    """Strip whitespace and convert empty strings to None."""

    if value is None:
        return None

    value = str(value).strip()

    return value if value else None

def normalize_published_date(value, scraped_at=None):
    value = clean_text(value)

    if value is None:
        return None, None

    if value == "Այսօր":
        if scraped_at:
            try:
                scrape_date = datetime.fromisoformat(
                    scraped_at
                ).date()

                return scrape_date.isoformat(), (
                    "published_date_inferred_from_scrape_date"
                )
            except ValueError:
                return None, "invalid_scraped_at_for_today_date"

        return None, "today_date_without_scrape_timestamp"

    parts = value.split()

    if len(parts) != 3:
        return None, "invalid_published_date_format"

    day, armenian_month, year = parts

    month = ARMENIAN_MONTH_MAPPING.get(armenian_month)

    if month is None:
        return None, "unmapped_published_date_month"

    try:
        parsed_date = datetime(
            int(year),
            month,
            int(day)
        ).date()

        return parsed_date.isoformat(), None

    except ValueError:
        return None, "invalid_published_date"

def to_decimal(value):
    """Convert a numeric value to Decimal."""

    value = clean_text(value)

    if value is None:
        return None

    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def to_integer(value):
    """Convert a value to an integer."""

    number = to_decimal(value)

    if number is None:
        return None

    if number != number.to_integral_value():
        return None

    return int(number)


def to_boolean(value):
    """Convert common boolean strings to bool; preserve unknown as None."""

    value = clean_text(value)

    if value is None:
        return None

    normalized = value.lower()

    if normalized in {"true", "1", "yes"}:
        return True

    if normalized in {"false", "0", "no"}:
        return False

    return None


# --------------------------------------------------
# RECORD NORMALIZATION
# --------------------------------------------------

def normalize_record(record):
    cleaned = record.copy()
    issues = []

    # Published date
    cleaned["published_at_raw"] = clean_text(
        record.get("published_at")
    )

    cleaned["published_at"], date_issue = normalize_published_date(
        record.get("published_at"),
        record.get("scraped_at")
    )

    if date_issue:
        issues.append(date_issue)

# Preserve original values.

    # Preserve original values.
    for field in [
        "district",
        "property_type",
        "transaction_type",
        "rental_period",
        "area_unit",
        "price_status",
    ]:
        cleaned[f"{field}_raw"] = clean_text(record.get(field))

    # District.
    raw_district = clean_text(record.get("district"))
    cleaned["district"] = DISTRICT_MAPPING.get(raw_district)

    if raw_district and not cleaned["district"]:
        issues.append("unmapped_district")

    # Property type.
    raw_property_type = clean_text(record.get("property_type"))
    cleaned["property_type"] = PROPERTY_TYPE_MAPPING.get(
        raw_property_type
    )

    if raw_property_type and not cleaned["property_type"]:
        issues.append("unmapped_property_type")

    # Transaction type.
    raw_transaction = clean_text(record.get("transaction_type"))
    cleaned["transaction_type"] = TRANSACTION_TYPE_MAPPING.get(
        raw_transaction
    )

    if raw_transaction and not cleaned["transaction_type"]:
        issues.append("unmapped_transaction_type")

    # Rental period.
    raw_period = clean_text(record.get("rental_period"))
    cleaned["rental_period"] = RENTAL_PERIOD_MAPPING.get(raw_period)

    if raw_period and not cleaned["rental_period"]:
        issues.append("unmapped_rental_period")

    # Area unit.
    raw_unit = clean_text(record.get("area_unit"))
    cleaned["area_unit"] = AREA_UNIT_MAPPING.get(raw_unit)

    if raw_unit and not cleaned["area_unit"]:
        issues.append("unmapped_area_unit")

    # Numeric fields.
    for field in ["price_amount", "area_value"]:
        cleaned[field] = to_decimal(record.get(field))

    # Boolean and coordinate fields.
    cleaned["is_new_build"] = to_boolean(record.get("is_new_build"))
    cleaned["latitude"] = to_decimal(record.get("latitude"))
    cleaned["longitude"] = to_decimal(record.get("longitude"))


    for field in [
        "rooms",
        "bedrooms",
        "bathrooms",
        "floor",
        "total_floors",
        "year_built",
    ]:
        cleaned[field] = to_integer(record.get(field))

    # Text fields: empty strings become None.
    for field in [
        "address",
        "title",
        "description",
        "construction_type",
        "currency",
        "price_status",
        "price_original_text",
    ]:
        cleaned[field] = clean_text(record.get(field))

    # Price status.
    if cleaned["price_original_text"] and "պայման" in (
        cleaned["price_original_text"].lower()
    ):
        if cleaned["price_status"] is None:
            cleaned["price_status"] = "by_agreement"
            issues.append("price_status_inferred_from_original_text")

    # Source-specific transaction conflicts.
    if (
        record.get("source_file") == "bnakaran"
        and record.get("external_id") in {
        "73132", "101878", "111560", "109508"
        }
    ):
        cleaned["transaction_type"] = None
        issues.append("transaction_type_requires_manual_review")

    return cleaned, issues


def normalize_website_record(record):
    """Normalize records from Website3 and Website4."""

    cleaned = record.copy()
    issues = []

    # Preserve original values.
    cleaned["district_raw"] = clean_text(record.get("district"))
    cleaned["property_type_raw"] = clean_text(record.get("property_type"))
    cleaned["transaction_type_raw"] = clean_text(record.get("transaction_type"))
    cleaned["rental_period_raw"] = clean_text(record.get("price_period"))
    cleaned["price_original_text"] = clean_text(record.get("original_price"))
    cleaned["area_unit_raw"] = "sqm"
    cleaned["price_status_raw"] = None
    cleaned["published_at_raw"] = clean_text(record.get("published_at"))

    # District.
    district = clean_text(record.get("district"))
    valid_districts = {
        "Ajapnyak", "Arabkir", "Avan", "Davtashen", "Erebuni",
        "Kentron", "Malatia-Sebastia", "Nor Nork", "Nork-Marash",
        "Shengavit", "Kanaker-Zeytun", "Nubarashen"
    }

    if district in valid_districts:
        cleaned["district"] = district
    elif (
        record.get("external_id") == "995415660"
        and record.get("source") == "list.am"
        and "Աջափնյակ" in (record.get("description") or "")
    ):
        cleaned["district"] = "Ajapnyak"
        issues.append("district_inferred_from_listing_description")
    else:
        cleaned["district"] = None
        if district is None:
            issues.append("district_missing")
        else:
            issues.append("district_unmapped")

    # Property type.
    property_type = clean_text(record.get("property_type"))
    if property_type and property_type.lower() == "apartment":
        cleaned["property_type"] = "APARTMENT"
    else:
        cleaned["property_type"] = None
        issues.append("property_type_unmapped")

    # Transaction type.
    transaction_type = clean_text(record.get("transaction_type"))
    if transaction_type and transaction_type.lower() in {"rent", "sale"}:
        cleaned["transaction_type"] = transaction_type.lower()
    else:
        cleaned["transaction_type"] = None
        issues.append("transaction_type_unmapped")

    # Rental period.
    period = clean_text(record.get("price_period"))
    if period and period.lower() in {"daily", "weekly", "monthly", "yearly"}:
        cleaned["rental_period"] = period.lower()
    else:
        cleaned["rental_period"] = None
        if cleaned["transaction_type"] == "rent":
            issues.append("rental_period_missing_or_unmapped")

    # Price and currency: all processed prices are stored in AMD.
    cleaned["price_amount"] = to_decimal(record.get("price"))
    original_currency = clean_text(record.get("currency"))

    if cleaned["price_amount"] is None or cleaned["price_amount"] <= 0:
        cleaned["price_amount"] = None
        cleaned["price_status"] = "not_provided"
        cleaned["currency"] = None
        issues.append("price_missing_or_invalid")

    elif original_currency == "USD":
        cleaned["price_amount"] = (
            cleaned["price_amount"] * USD_TO_AMD_RATE
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cleaned["currency"] = "AMD"
        cleaned["price_status"] = "specified"

    elif original_currency == "AMD":
        cleaned["price_amount"] = cleaned["price_amount"].quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        cleaned["currency"] = "AMD"
        cleaned["price_status"] = "specified"

    else:
        cleaned["price_amount"] = None
        cleaned["currency"] = None
        cleaned["price_status"] = "not_provided"
        issues.append("currency_unmapped")

    # Area is already provided in square metres.
    cleaned["area_value"] = to_decimal(record.get("area_sqm"))
    cleaned["area_unit"] = "sqm"

    if cleaned["area_value"] is not None and cleaned["area_value"] <= 0:
        cleaned["area_value"] = None
        issues.append("area_invalid")

    # Numeric property details.
    for field in ("rooms", "bedrooms", "bathrooms", "floor", "total_floors"):
        cleaned[field] = to_integer(record.get(field))

    # Coordinates.
    cleaned["latitude"] = to_decimal(record.get("latitude"))
    cleaned["longitude"] = to_decimal(record.get("longitude"))

    # Publication date: do not replace it with scraped_at.
    published_at = clean_text(record.get("published_at"))
    if published_at:
        try:
            cleaned["published_at"] = datetime.fromisoformat(
                published_at.replace("Z", "+00:00")
            ).date().isoformat()
        except ValueError:
            cleaned["published_at"] = None
            issues.append("published_at_invalid")
    else:
        cleaned["published_at"] = None

    # Keep scrape timestamp separately.
    cleaned["scraped_at"] = clean_text(record.get("scraped_at"))

    # Optional fields expected by the existing normalized structure.
    cleaned["address"] = clean_text(record.get("address"))
    cleaned["description"] = clean_text(record.get("description"))
    cleaned["title"] = clean_text(record.get("title"))
    cleaned["status"] = clean_text(record.get("status")) or "unknown"
    cleaned["construction_type"] = None
    cleaned["year_built"] = None
    cleaned["is_new_build"] = None
    cleaned["amenities"] = record.get("amenities") or ""
    cleaned["image_urls"] = record.get("image_urls") or ""
    cleaned["image_positions"] = record.get("image_positions") or ""
    cleaned["primary_image_url"] = clean_text(record.get("primary_image_url"))

    return cleaned, issues


def normalize_all(records):
    """Normalize all records and collect their issues."""

    normalized_records = []
    issue_records = []

    for record in records:
        if record.get("source_file") in {"wse.am", "kvartal.am"}:
            cleaned, issues = normalize_website_record(record)
        else:
            cleaned, issues = normalize_record(record)

        normalized_records.append(cleaned)

        for issue in issues:
            issue_records.append({
                "source": record.get("source_file"),
                "external_id": record.get("external_id"),
                "issue": issue,
            })

    return normalized_records, issue_records
