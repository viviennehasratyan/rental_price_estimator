"""Load the unified cleaned dataset into the team's PostgreSQL database.

The script is safe to run more than once. Listings, properties, photos and
amenities are matched on their natural keys, and a price observation is written
only when it differs from the one already stored for that listing, so importing
the same dataset again adds no rows. Real price history - a listing whose rent
changed between collections - is still appended, and nothing is ever deleted.
"""

import argparse
import csv
import os
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP


# Rows the second (corrected) database holds for the December 2026 collection.
EXPECTED_LISTINGS = int(os.getenv("EXPECTED_LISTINGS", "14949"))

MONEY = Decimal("0.01")


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "processed"

SOURCE_NAMES = {
    "list": "List.am",
    "estate": "Estate.am",
    "bnakaran": "Bnakaran.com",
    "kvartal": "Kvartal.am",
    "wse": "WSE.am",
}

PROPERTY_TYPE_IDS = {
    "APARTMENT": 1,
    "HOUSE": 2,
    "TOWNHOUSE": 3,
    "COMMERCIAL": 4,
    "LAND": 5,
}

DISTRICT_IDS = {
    "Ajapnyak": 1,
    "Arabkir": 2,
    "Avan": 3,
    "Davtashen": 4,
    "Erebuni": 5,
    "Kentron": 6,
    "Malatia-Sebastia": 7,
    "Nor Nork": 8,
    "Nork-Marash": 9,
    "Nubarashen": 10,
    "Shengavit": 11,
    "Kanaker-Zeytun": 12,
}

AMENITY_MAP = {
    "Վերելակ": "ELEVATOR",
    "Անվտանգության ծառ.": "SECURITY",
    "Լողավազան": "POOL",
    "Ինտերնետ": "INTERNET",
}


def read_csv(filename):
    """Read a file name inside data/processed/, or a path given as is."""
    path = Path(filename)

    if not path.is_file():
        path = DATA / filename

    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def number(value):
    value = clean(value)
    return Decimal(value) if value else None


def integer(value):
    value = clean(value)

    if not value:
        return None

    return int(Decimal(value))


def boolean(value):
    value = clean(value)

    if value is None:
        return None

    lowered = value.lower()

    if lowered in ("true", "1", "yes"):
        return True

    if lowered in ("false", "0", "no"):
        return False

    raise ValueError(f"Invalid boolean value: {value!r}")


def parse_date(value):
    value = clean(value)
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def area_in_sqm(value, unit):
    amount = number(value)
    if amount is None:
        return None

    unit = (clean(unit) or "").lower()

    if unit in ("sqm", "m2", "sq_m"):
        return amount

    if unit in ("sqft", "sq_ft"):
        return amount * Decimal("0.092903")

    if not unit:
        return amount

    return None


def plain_url(value):
    value = clean(value)

    if not value:
        raise ValueError("Listing has no URL")

    if value.startswith("[") and "](" in value and value.endswith(")"):
        value = value[1:value.index("](")]

    if not value.startswith(("https://", "http://")):
        raise ValueError(f"Invalid listing URL: {value}")

    return value


def parse_image_urls(value):
    value = clean(value)

    if not value:
        return []

    if value.startswith("[") and "](" in value and value.endswith(")"):
        value = value[1:value.index("](")]

    urls = []

    for item in value.split("|"):
        url = item.strip()

        if url.startswith(("https://", "http://")):
            urls.append(url)

    return list(dict.fromkeys(urls))

def money(value):
    """Round to the scale the money columns use, so a re-read of a stored row
    compares equal to the value that produced it."""
    if value is None:
        return None
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def price_unchanged(latest, incoming):
    """True when this observation repeats the listing's latest stored price.

    Re-importing the same dataset then writes nothing, while a listing whose
    rent actually changed still gets a new row.
    """
    if latest is None:
        return False

    return (
        latest["price_status"] == incoming["price_status"]
        and money(latest["amount"]) == money(incoming["amount"])
        and (latest["currency_code"] or None) == (incoming["currency_code"] or None)
        and money(latest["amount_amd"]) == money(incoming["amount_amd"])
    )


def get_database_settings():
    def container_env(name):
        container_name = os.getenv("DB_CONTAINER", "rental-estimator-db")
        return subprocess.check_output(
            ["docker", "exec", container_name, "printenv", name],
            text=True,
        ).strip()

    def setting(env_name, container_name):
        # Ask the container only for a setting the environment does not give,
        # so an empty password (a local socket) is taken at face value.
        value = os.getenv(env_name)
        return container_env(container_name) if value is None else value

    settings = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": setting("DB_NAME", "POSTGRES_DB"),
        "user": setting("DB_USER", "POSTGRES_USER"),
        "password": setting("DB_PASSWORD", "POSTGRES_PASSWORD"),
    }

    if not settings["password"]:
        settings.pop("password")  # local socket connections need none

    return settings


def main(csv_name="yerevan_rentals_modeling.csv", expected=EXPECTED_LISTINGS, apply=False):
    listings = read_csv(csv_name)

    if expected and len(listings) != expected:
        raise ValueError(
            f"Expected {expected} clean listings, found {len(listings)}"
        )
    if not listings:
        raise ValueError("The modeling dataset is empty. Run cleaning.prepare_modeling_dataset first.")

    required_columns = {
        "source_file", "external_id", "property_type", "district", "area_value",
        "price_amount", "price_amount_original", "currency_original",
        "exchange_rate_to_amd", "exchange_rate_date", "building_type",
        "construction_type", "is_new_build", "renovation_condition",
    }
    missing = sorted(required_columns - set(listings[0]))
    if missing:
        raise ValueError(f"Modeling dataset is missing importer columns: {missing}")

    keys = [(row["source_file"], row["external_id"]) for row in listings]
    if len(keys) != len(set(keys)):
        raise ValueError("Modeling dataset contains duplicate source_file/external_id keys.")

    print(f"Validated modeling rows: {len(listings):,}")
    print(f"Rows with building_type: {sum(bool(clean(row.get('building_type'))) for row in listings):,}")
    print(f"Rows with construction_type: {sum(bool(clean(row.get('construction_type'))) for row in listings):,}")
    print(f"Rows marked new build: {sum(boolean(row.get('is_new_build')) is True for row in listings):,}")
    if not apply:
        print("DRY RUN ONLY. No database connection or writes were made.")
        print("After backup and migration, rerun with --apply to import.")
        return

    import psycopg

    settings = get_database_settings()

    inserted_listings = 0
    inserted_properties = 0
    inserted_locations = 0
    inserted_prices = 0
    corrected_prices = 0
    unchanged_prices = 0
    inserted_photos = 0
    inserted_amenities = 0

    listing_ids = {}
    property_ids = {}

    with psycopg.connect(**settings) as conn:
        with conn.cursor() as cur:

            # Fail before any write if the additive building-feature migration
            # has not been applied to the existing database.
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'properties'
                """
            )
            property_columns = {row[0] for row in cur.fetchall()}
            required_property_columns = {
                "construction_type", "construction_type_raw", "is_new_build",
                "renovation_condition", "building_type",
            }
            missing_property_columns = sorted(required_property_columns - property_columns)
            if missing_property_columns:
                raise RuntimeError(
                    "Apply database/migrations/20261213_building_features_and_ml_view.sql "
                    f"before importing. Missing properties columns: {missing_property_columns}"
                )

            # Load actual amenity IDs from the database.
            cur.execute("SELECT amenity_id, code FROM amenities")
            amenity_ids = {
                code: amenity_id
                for amenity_id, code in cur.fetchall()
            }

            import_timestamp = datetime.now(timezone.utc)

            for row in listings:
                source_file = row["source_file"]
                external_id = row["external_id"]
                key = (source_file, external_id)

                if source_file not in SOURCE_NAMES:
                    raise ValueError(f"Unknown source: {source_file}")

                if row["property_type"] not in PROPERTY_TYPE_IDS:
                    raise ValueError(
                        f"Unknown property type: {row['property_type']}"
                    )

                cur.execute(
                    "SELECT source_id FROM sources WHERE name = %s",
                    (SOURCE_NAMES[source_file],)
                )

                result = cur.fetchone()

                if result is None:
                    raise ValueError(
                        f"Source not found in database: {SOURCE_NAMES[source_file]}"
                    )

                source_id = result[0]
                scraped_at = parse_date(row["scraped_at"])
                has_collection_date = scraped_at is not None

                # Reuse an existing listing if this script is rerun.
                cur.execute(
                    """
                    SELECT listing_id, property_id, first_seen_at
                    FROM listings
                    WHERE source_id = %s AND external_id = %s
                    """,
                    (source_id, external_id)
                )

                existing = cur.fetchone()

                if existing:
                    listing_id, property_id, first_seen_at = existing

                    # Rows without a collection date would otherwise be stamped
                    # with the time of the run, so every re-import looked like a
                    # new observation. Reuse the stored date instead.
                    if scraped_at is None:
                        scraped_at = first_seen_at
                else:
                    property_id = None
                    listing_id = None

                    if scraped_at is None:
                        scraped_at = import_timestamp

                
                # Create or update location and property.
                district_id = DISTRICT_IDS.get(
                    clean(row["district"])
                )

                if property_id is None:
                    location_id = None

                    if district_id is not None:
                        cur.execute(
                            """
                            INSERT INTO locations (
                                district_id,
                                address,
                                latitude,
                                longitude
                            )
                            VALUES (%s, %s, %s, %s)
                            RETURNING location_id
                            """,
                            (
                                district_id,
                                clean(row["address"]),
                                number(row["latitude"]),
                                number(row["longitude"]),
                            )
                        )

                        location_id = cur.fetchone()[0]
                        inserted_locations += 1

                    cur.execute(
                        """
                        INSERT INTO properties (
                            property_type_id,
                            location_id,
                            rooms,
                            bedrooms,
                            bathrooms,
                            area_sqm,
                            floor,
                            total_floors,
                            construction_type,
                            construction_type_raw,
                            year_built,
                            is_new_build,
                            renovation_condition,
                            building_type
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING property_id
                        """,
                        (
                            PROPERTY_TYPE_IDS[row["property_type"]],
                            location_id,
                            number(row["rooms"]),
                            integer(row["bedrooms"]),
                            integer(row["bathrooms"]),
                            # List.am rows have no area_unit but carry the
                            # normalised area in area_sqm; without this
                            # fallback 97% of properties get a NULL area.
                            number(row.get("area_sqm"))
                            or area_in_sqm(
                                row["area_value"],
                                row["area_unit"]
                            ),
                            integer(row["floor"]),
                            integer(row["total_floors"]),
                            clean(row.get("construction_type")),
                            clean(row.get("construction_type_raw")),
                            integer(row["year_built"]),
                            boolean(row["is_new_build"]),
                            clean(row.get("renovation_condition")),
                            clean(row.get("building_type")),
                        )
                    )

                    property_id = cur.fetchone()[0]
                    inserted_properties += 1

                    if listing_id is not None:
                        cur.execute(
                            """
                            UPDATE listings
                            SET property_id = %s,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE listing_id = %s
                            """,
                            (property_id, listing_id)
                        )

                else:
                    cur.execute(
                        """
                        UPDATE properties
                        SET
                            area_sqm = COALESCE(%s, area_sqm),
                            rooms = COALESCE(%s, rooms),
                            bedrooms = COALESCE(%s, bedrooms),
                            bathrooms = COALESCE(%s, bathrooms),
                            floor = COALESCE(%s, floor),
                            total_floors = COALESCE(%s, total_floors),
                            construction_type = COALESCE(%s, construction_type),
                            construction_type_raw = COALESCE(%s, construction_type_raw),
                            year_built = COALESCE(%s, year_built),
                            is_new_build = COALESCE(%s, is_new_build),
                            renovation_condition = COALESCE(%s, renovation_condition),
                            building_type = COALESCE(%s, building_type)
                        WHERE property_id = %s
                        """,
                        (
                            # Same List.am fallback as the insert path:
                            # area_unit is missing but area_sqm is
                            # already normalised.
                            number(row.get("area_sqm"))
                            or area_in_sqm(
                                row["area_value"],
                                row["area_unit"]
                            ),
                            number(row["rooms"]),
                            integer(row["bedrooms"]),
                            integer(row["bathrooms"]),
                            integer(row["floor"]),
                            integer(row["total_floors"]),
                            clean(row.get("construction_type")),
                            clean(row.get("construction_type_raw")),
                            integer(row["year_built"]),
                            boolean(row["is_new_build"]),
                            clean(row.get("renovation_condition")),
                            clean(row.get("building_type")),
                            property_id,
                        )
                    )

                property_ids[key] = property_id


                # Create listing if it does not already exist.
                if listing_id is None:
                    cur.execute(
                        """
                        INSERT INTO listings (
                            source_id,
                            property_id,
                            external_id,
                            listing_url,
                            title,
                            description,
                            transaction_type,
                            rental_period,
                            status,
                            published_at,
                            first_seen_at,
                            last_seen_at
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s
                        )
                        RETURNING listing_id
                        """,
                        (
                            source_id,
                            property_id,
                            external_id,
                            plain_url(row["listing_url"]),
                            clean(row["title"]),
                            clean(row["description"]),
                            row["transaction_type"],
                            clean(row["rental_period"]),
                            row["status"],
                            parse_date(row["published_at"]),
                            scraped_at,
                            scraped_at,
                        )
                    )

                    listing_id = cur.fetchone()[0]
                    inserted_listings += 1

                else:
                    # Seen again: record it on the existing row instead of
                    # adding one.
                    cur.execute(
                        """
                        UPDATE listings
                        SET last_seen_at = GREATEST(last_seen_at, %s),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE listing_id = %s
                        """,
                        (scraped_at, listing_id)
                    )

                listing_ids[key] = listing_id

                # Insert price observation.
                price_status = clean(row["price_status"])

                original_amount = number(row["price_amount_original"])
                original_currency = clean(row["currency_original"])

                if original_amount is None or original_currency is None:
                    raise ValueError(f"Missing original price: {key}")

                if not price_status:
                    price_status = "specified"

                amount = original_amount
                currency = original_currency

                if price_status == "specified" and (
                    amount is None or currency is None
                ):
                    raise ValueError(f"Specified price is incomplete: {key}")

                if price_status != "specified":
                    amount = None
                    currency = None

                incoming = {
                    "price_status": price_status,
                    "amount": amount,
                    "currency_code": currency,
                    "amount_amd": (
                        number(row["price_amount"])
                        if price_status == "specified" else None
                    ),
                }


                rate = number(row["exchange_rate_to_amd"]) if price_status == "specified" else None
                rate_date = parse_date(row["exchange_rate_date"]) if price_status == "specified" else None

                cur.execute(
                    """
                    SELECT ROW(price_status, amount, currency_code,
                               amount_amd, exchange_rate, exchange_rate_date)
                    IS NOT DISTINCT FROM
                           ROW(%s::varchar, ROUND(%s::numeric, 2),
                               %s::char(3), ROUND(%s::numeric, 2),
                               ROUND(%s::numeric, 6), %s::date)
                    FROM listing_prices
                    WHERE listing_id = %s AND observed_at = %s
                    """,
                    (
                        price_status, amount, currency,
                        incoming["amount_amd"], rate, rate_date,
                        listing_id, scraped_at
                    )
                )

                recorded = cur.fetchone()

                if recorded is not None:
                    if not recorded[0]:
                        raise ValueError(
                            f"Conflicting price observation for {key}. "
                            "Existing price history preserved."
                        )
                    unchanged_prices += 1

                elif existing and not has_collection_date:
                    raise ValueError(
                        f"Missing collection date for {key}. "
                        "Cannot safely add a historical observation."
                    )

                else:
                    cur.execute(
                        """
                        INSERT INTO listing_prices (
                            listing_id, price_status, amount,
                            currency_code, amount_amd, exchange_rate,
                            exchange_rate_date, observed_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (listing_id, observed_at) DO NOTHING
                        RETURNING price_id
                        """,
                        (
                            listing_id, price_status, amount, currency,
                            incoming["amount_amd"], rate, rate_date,
                            scraped_at
                        )
                    )

                    if cur.fetchone() is None:
                        raise ValueError(
                            f"Concurrent price conflict for {key}"
                        )

                    inserted_prices += 1

            # Insert photos belonging to retained listings only.
            for row in listings:
                key = (row["source_file"], row["external_id"])

                if key not in listing_ids:
                    continue

                listing_id = listing_ids[key]
                image_urls = parse_image_urls(row["image_urls"])
                positions = (row["image_positions"] or "").split("|")

                primary_url = clean(row["primary_image_url"]) or ""
                if primary_url.startswith("[") and "](" in primary_url:
                    primary_url = primary_url[1:primary_url.index("](")]

                for index, image_url in enumerate(image_urls):
                    display_order = (
                        integer(positions[index])
                        if index < len(positions)
                        else index + 1
                    )

                    is_primary = image_url == primary_url

                    cur.execute(
                        """
                        INSERT INTO listing_photos (
                            listing_id,
                            image_url,
                            display_order,
                            is_primary,
                            first_seen_at
                        )
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (listing_id, image_url) DO NOTHING
                        """,
                        (
                            listing_id,
                            image_url,
                            display_order,
                            is_primary,
                            parse_date(row["scraped_at"]) or import_timestamp,
                        )
                    )

                    inserted_photos += cur.rowcount

            # Insert amenities directly from the unified modeling dataset.
            for row in listings:
                key = (row["source_file"], row["external_id"])

                if key not in property_ids:
                    continue

                property_id = property_ids[key]

                for raw_amenity in (row["amenities"] or "").split("|"):
                    code = AMENITY_MAP.get(raw_amenity.strip())

                    if code is None or code not in amenity_ids:
                        continue

                    cur.execute(
                        """
                        INSERT INTO property_amenities (property_id, amenity_id)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (property_id, amenity_ids[code])
                    )

                    inserted_amenities += cur.rowcount

        conn.commit()

    print("\nDATABASE IMPORT COMPLETED")
    print("-------------------------")
    print(f"Listings inserted:   {inserted_listings}")
    print(f"Properties inserted: {inserted_properties}")
    print(f"Locations inserted:  {inserted_locations}")
    print(f"Prices inserted:     {inserted_prices}")
    print(f"Prices corrected:    {corrected_prices}")
    print(f"Prices unchanged:    {unchanged_prices} (already on record, not re-added)")
    print(f"Photos inserted:     {inserted_photos}")
    print(f"Amenities inserted:  {inserted_amenities}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="yerevan_rentals_modeling.csv",
                        help="file name inside data/processed/")
    parser.add_argument("--expected", type=int, default=EXPECTED_LISTINGS,
                        help="row count the file must have; 0 skips the check")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    try:
        main(args.csv, args.expected, args.apply)
    except Exception as error:
        print(f"\nIMPORT FAILED: {error}")
        raise
