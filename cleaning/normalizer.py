from urllib.parse import urlparse
from datetime import datetime
from decimal import Decimal, InvalidOperation

from cleaning.building_features import (
    combined_listing_text,
    infer_new_build,
    infer_building_type,
    infer_renovation_condition,
    normalize_construction_type,
)


# --------------------------------------------------
# DISTRICT MAPPING
# --------------------------------------------------

DISTRICT_MAPPING = {
    # Armenian names
    "Աջափնյակ": "Ajapnyak",
    "Արաբկիր": "Arabkir",
    "Դավթաշեն": "Davtashen",
    "Մալաթիա-Սեբաստիա": "Malatia-Sebastia",
    "Նոր Նորք": "Nor Nork",
    "Քանաքեռ-Զեյթուն": "Kanaker-Zeytun",
    "Մեծ Կենտրոն": "Kentron",
    "Փոքր Կենտրոն": "Kentron",
    "Կենտրոն": "Kentron",
    "Ավան": "Avan",
    "Շենգավիթ": "Shengavit",
    "Էրեբունի": "Erebuni",
    "Նորք-Մարաշ": "Nork-Marash",
    "Նուբարաշեն": "Nubarashen",

    # Already normalized English names
    "Ajapnyak": "Ajapnyak",
    "Arabkir": "Arabkir",
    "Davtashen": "Davtashen",
    "Malatia-Sebastia": "Malatia-Sebastia",
    "Nor Nork": "Nor Nork",
    "Kanaker-Zeytun": "Kanaker-Zeytun",
    "Kentron": "Kentron",
    "Avan": "Avan",
    "Shengavit": "Shengavit",
    "Erebuni": "Erebuni",
    "Nork-Marash": "Nork-Marash",
    "Nubarashen": "Nubarashen",
}

# --------------------------------------------------
# DISTRICT NORMALIZATION
# --------------------------------------------------

def normalize_district(raw_district):
    """Normalize exact Yerevan district names only."""

    raw_district = clean_text(raw_district)

    if not raw_district:
        return None

    return DISTRICT_MAPPING.get(raw_district)

# --------------------------------------------------
# ARMENIAN MONTH MAPPING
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
    "APARTMENT": "APARTMENT",
    "apartment": "APARTMENT",
    "HOUSE": "HOUSE",
    "house": "HOUSE",
    "TOWNHOUSE": "TOWNHOUSE",
    "townhouse": "TOWNHOUSE",
    "COMMERCIAL": "COMMERCIAL",
    "commercial": "COMMERCIAL",
    "LAND": "LAND",
    "land": "LAND", 
}


# --------------------------------------------------
# TRANSACTION TYPE MAPPING
# --------------------------------------------------

TRANSACTION_TYPE_MAPPING = {
    "Բնակարան վարձակալություն": "rent",
    "Բնակարան վաճառք": "sale",
    "Վարձակալություն": "rent",
    "rent": "rent",
    "sale": "sale",
    "RENT": "rent",
    "SALE": "sale",
}


# --------------------------------------------------
# RENTAL PERIOD MAPPING
# --------------------------------------------------

RENTAL_PERIOD_MAPPING = {
    "ամսական": "monthly",
    "ամիս": "monthly",
    "օրական": "daily",
    "օրավարձով": "daily",
    "շաբաթական": "weekly",
    "շաբաթ": "weekly",
    "տարեկան": "yearly",
    "տարի": "yearly",
    "daily": "daily",
    "weekly": "weekly",
    "monthly": "monthly",
    "yearly": "yearly",
}


# --------------------------------------------------
# AREA UNIT MAPPING
# --------------------------------------------------

AREA_UNIT_MAPPING = {
    "ք.մ.": "sqm",
    "մ2": "sqm",
    "sqm": "sqm",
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



def normalize_url(value):
    """Extract and validate a plain HTTP/HTTPS URL."""

    value = clean_text(value)

    if value is None:
        return None

    # Detect Markdown links: [text](URL)
    marker = "]" + "("

    if value.startswith("[") and marker in value and value.endswith(")"):
        position = value.rfind(marker)
        value = value[position + 2:-1]

    value = value.strip()

    parsed = urlparse(value)

    if parsed.scheme not in {"http", "https"}:
        return None

    if not parsed.netloc:
        return None

    return value


def normalize_published_date(value, scraped_at=None):
    """Normalize Armenian publication dates to ISO format."""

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
        return Decimal(value.replace(",", ""))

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
    """Convert common boolean strings to bool."""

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
# RENTAL PERIOD NORMALIZATION
# --------------------------------------------------


def normalize_rental_period(raw_period, description=None):
    """
    Normalize rental period using the explicit source value
    or rental-period terms in the original description.
    """

    raw_period = clean_text(raw_period)

    if raw_period:
        normalized = RENTAL_PERIOD_MAPPING.get(
            raw_period.lower()
        )

        if normalized:
            return normalized, None

    description = clean_text(description)

    if description:
        text = description.lower()

        for keyword, period in RENTAL_PERIOD_MAPPING.items():
            if keyword in text:
                return period, "rental_period_extracted_from_description"

    return None, "missing_or_unrecognized_rental_period"

# --------------------------------------------------
# RECORD NORMALIZATION
# --------------------------------------------------

def normalize_record(record):

    cleaned = record.copy()
    issues = []

    # Listing URL
    cleaned["listing_url_raw"] = record.get("listing_url")
    cleaned["listing_url"] = normalize_url(
        record.get("listing_url")
    )

    # Preserve original values before normalization.
    for field in [
        "published_at",
        "district",
        "property_type",
        "transaction_type",
        "rental_period",
        "area_unit",
        "price_status",
    ]:
        cleaned[f"{field}_raw"] = clean_text(
            record.get(field)
        )

    # Publication date.
    cleaned["published_at"], date_issue = (
        normalize_published_date(
            record.get("published_at"),
            record.get("scraped_at")
        )
    )

    if date_issue:
        issues.append(date_issue)

    # District.

    raw_district = clean_text(record.get("district"))

    cleaned["district"] = normalize_district(
        raw_district
    )

    if raw_district and not cleaned["district"]:
        issues.append("unmapped_district")

    # Property type.

    raw_property_type = clean_text(
        record.get("property_type")
    )

    cleaned["property_type"] = PROPERTY_TYPE_MAPPING.get(
        raw_property_type
    )

    if raw_property_type and not cleaned["property_type"]:
        issues.append("unmapped_property_type")

    # Transaction type.

    raw_transaction = clean_text(
        record.get("transaction_type")
    )

    cleaned["transaction_type"] = (
        TRANSACTION_TYPE_MAPPING.get(raw_transaction)
    )

    if raw_transaction and not cleaned["transaction_type"]:
        issues.append("unmapped_transaction_type")

    # Rental period.

    raw_period = record.get("rental_period")

    cleaned["rental_period"], period_issue = (
        normalize_rental_period(
            raw_period,
            record.get("description") or record.get("raw_text")
        )
    )

    if period_issue:
        issues.append(period_issue)

    # Area unit.

    raw_unit = clean_text(record.get("area_unit"))

    cleaned["area_unit"] = AREA_UNIT_MAPPING.get(
        raw_unit
    )

    if raw_unit and not cleaned["area_unit"]:
        issues.append("unmapped_area_unit")

    # Numeric fields.

    for field in [
        "price_amount",
        "area_value",
        "latitude",
        "longitude",
    ]:
        cleaned[field] = to_decimal(record.get(field))

    # Integer fields.

    for field in [
        "rooms",
        "bedrooms",
        "bathrooms",
        "floor",
        "total_floors",
        "year_built",
    ]:
        cleaned[field] = to_integer(record.get(field))


    # Studio room-count inference.

    if cleaned["rooms"] is None:

        text_to_check = " ".join(
            str(record.get(field) or "")
            for field in [
                "title",
                "description",
                "raw_text",
            ]
        ).lower()

        if "ստուդիա" in text_to_check:

            cleaned["rooms"] = 1

            issues.append(
                "rooms_inferred_from_studio_text"
            )

    # Building features. Preserve source wording separately, while exposing
    # standardized English categories to PostgreSQL and the ML pipeline.
    listing_text = combined_listing_text(record)

    raw_construction_type = clean_text(record.get("construction_type"))
    cleaned["construction_type_raw"] = raw_construction_type
    cleaned["construction_type"] = normalize_construction_type(
        raw_construction_type,
        listing_text,
    )

    cleaned["is_new_build"] = infer_new_build(
        to_boolean(record.get("is_new_build")),
        listing_text,
    )

    cleaned["renovation_condition"] = infer_renovation_condition(
        listing_text
    )
    cleaned["building_type"] = infer_building_type(
        raw_construction_type, cleaned["is_new_build"], listing_text
    )

    # Text fields.

    for field in [
        "address",
        "title",
        "description",
        "currency",
        "price_status",
        "price_original_text",
        "status",
        "parse_warnings",
    ]:
        cleaned[field] = clean_text(record.get(field))

    # Missing listing status.
    if cleaned["status"] is None:
        cleaned["status"] = "unknown"

    # Price status inference.

    original_price_text = cleaned.get(
        "price_original_text"
    )

    if (
        original_price_text
        and "պայման" in original_price_text.lower()
        and cleaned.get("price_status") is None
    ):
        cleaned["price_status"] = "by_agreement"

        issues.append(
            "price_status_inferred_from_original_text"
        )

    return cleaned, issues


# --------------------------------------------------
# NORMALIZE ALL RECORDS
# --------------------------------------------------

def normalize_all(records):
    """Normalize all records and collect their issues."""

    normalized_records = []
    issue_records = []

    for record in records:

        cleaned, issues = normalize_record(record)

        normalized_records.append(cleaned)

        for issue in issues:
            issue_records.append({
                "source": record.get("source_file"),
                "external_id": record.get("external_id"),
                "issue": issue,
            })

    return normalized_records, issue_records
