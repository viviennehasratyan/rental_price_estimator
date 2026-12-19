"""Load the team's cleaned rental data for modelling and analytics.

Two sources are supported, both holding the same cleaned records:

* the PostgreSQL database built from ``database/schema_corrected.sql``
  and filled by ``cleaning/import_to_db.py`` (the production source), and
* the unified cleaned CSV ``data/processed/yerevan_rentals_modeling.csv``.

Nothing here invents or alters records. Rows are only filtered out when they
cannot be used for monthly rent modelling (sale listings, missing price,
missing area, and so on).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

# One row per listing, with its latest specified price observation.
MARKET_SQL = """
SELECT
    l.listing_id,
    s.name                AS source,
    l.external_id,
    l.listing_url,
    l.transaction_type,
    l.rental_period,
    l.published_at,
    l.first_seen_at,
    pt.code               AS property_type,
    d.name                AS district,
    p.property_id,
    p.rooms::float        AS rooms,
    p.area_sqm::float     AS area_sqm,
    p.floor::float        AS floor,
    p.total_floors::float AS total_floors,
    p.construction_type,
    p.is_new_build,
    p.building_type,
    p.renovation_condition,
    loc.latitude::float   AS latitude,
    loc.longitude::float  AS longitude,
    lp.amount::float      AS price_original,
    lp.currency_code      AS currency_original,
    lp.amount_amd::float  AS price_amd,
    lp.exchange_rate::float AS exchange_rate,
    lp.exchange_rate_date,
    lp.observed_at
FROM listings l
JOIN sources s           ON s.source_id = l.source_id
JOIN properties p        ON p.property_id = l.property_id
JOIN property_types pt   ON pt.property_type_id = p.property_type_id
LEFT JOIN locations loc  ON loc.location_id = p.location_id
LEFT JOIN districts d    ON d.district_id = loc.district_id
JOIN LATERAL (
    SELECT amount, currency_code, amount_amd, exchange_rate, exchange_rate_date, observed_at
    FROM listing_prices
    WHERE listing_id = l.listing_id
      AND price_status = 'specified'
      AND amount_amd IS NOT NULL
    ORDER BY observed_at DESC, price_id DESC
    LIMIT 1
) lp ON TRUE
WHERE l.transaction_type = 'rent'
"""

CSV_COLUMNS = {
    "source_file": "source",
    "district": "district",
    "property_type": "property_type",
    "transaction_type": "transaction_type",
    "rental_period": "rental_period",
    "rooms": "rooms",
    "floor": "floor",
    "total_floors": "total_floors",
    "construction_type": "construction_type",
    "is_new_build": "is_new_build",
    # Written by cleaning/building_features.py; the names already match, and
    # listing them keeps the CSV and database feature sets visibly identical.
    "building_type": "building_type",
    "renovation_condition": "renovation_condition",
    "latitude": "latitude",
    "longitude": "longitude",
    "price_amount": "price_amd",
    "price_amount_original": "price_original",
    "currency_original": "currency_original",
    "exchange_rate_to_amd": "exchange_rate",
    "listing_url": "listing_url",
    "external_id": "external_id",
    "published_at": "published_at",
    "scraped_at": "first_seen_at",
}


def database_url() -> str:
    """Build a libpq connection string from environment variables only."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    missing = [k for k in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            "Database settings missing: " + ", ".join(missing)
            + ". Set DATABASE_URL or DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD."
        )
    return (
        f"host={os.environ['DB_HOST']} port={os.getenv('DB_PORT', '5432')} "
        f"dbname={os.environ['DB_NAME']} user={os.environ['DB_USER']} "
        f"password={os.environ['DB_PASSWORD']} sslmode={os.getenv('DB_SSLMODE', 'prefer')} "
        f"connect_timeout=10"
    )


def load_from_database(conninfo: str | None = None) -> pd.DataFrame:
    import psycopg

    with psycopg.connect(conninfo or database_url()) as conn:
        with conn.cursor() as cur:
            cur.execute(MARKET_SQL)
            cols = [c.name for c in cur.description]
            rows = cur.fetchall()
    return pd.DataFrame(rows, columns=cols)


def load_from_csv(path: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    # Newer cleaned files carry a real "source" column ("list.am"); older ones
    # only carry the file stem in "source_file". Renaming both would leave two
    # columns of the same name, so the better label wins.
    mapping = dict(CSV_COLUMNS)
    if "source" in raw.columns:
        mapping.pop("source_file", None)
    df = raw.rename(columns=mapping)
    if "area_sqm" not in df.columns:
        unit = raw.get("area_unit", pd.Series("sqm", index=raw.index)).fillna("sqm")
        df["area_sqm"] = np.where(unit.eq("sqm"), raw["area_value"], np.nan)
    if "listing_id" not in df.columns:
        df["listing_id"] = np.arange(1, len(df) + 1)
    return df


def prepare_market_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Keep monthly residential rent rows with a usable price and area."""
    out = df.copy()
    for col in ("rooms", "area_sqm", "floor", "total_floors", "price_amd",
                "latitude", "longitude", "price_original", "exchange_rate"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    # A source without building characteristics stays usable: the column is
    # created empty and reads as Unknown, never as a guessed value.
    for col in ("building_type", "construction_type", "is_new_build", "renovation_condition"):
        if col not in out.columns:
            out[col] = None

    out = out[out["transaction_type"].eq("rent")]
    out = out[out["rental_period"].eq("monthly")]
    if "property_type" in out.columns:
        out = out[out["property_type"].isin(["APARTMENT", "HOUSE", "TOWNHOUSE"])]
    out = out[out["district"].notna()]
    out = out[(out["price_amd"] > 0) & (out["area_sqm"] > 0)]
    out = out[out["floor"].isna() | out["total_floors"].isna() | (out["floor"] <= out["total_floors"])]

    out["price_per_sqm"] = out["price_amd"] / out["area_sqm"]

    # Repeated listings of one apartment (same district, size, rooms, floor
    # and building height) share a group key, so they never sit on both
    # sides of a train/test split.
    def part(series: pd.Series) -> pd.Series:
        return series.round(1).map(lambda v: "na" if pd.isna(v) else f"{v:g}").astype(object)

    out["property_key"] = (
        out["district"].astype(object).astype(str) + "|" + part(out["area_sqm"].round(0)) + "|"
        + part(out["rooms"]) + "|" + part(out["floor"]) + "|" + part(out["total_floors"])
    ).astype(object)
    for col in ("published_at", "first_seen_at"):
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce", utc=True)
    return out.reset_index(drop=True)
