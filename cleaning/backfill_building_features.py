"""Backfill normalized building features from existing listing text.

Run only after applying database/migrations/20261213_building_features_and_ml_view.sql.
This script updates feature columns only; it does not import listings or prices.
"""
from __future__ import annotations

from cleaning.building_features import (
    infer_new_build,
    infer_building_type,
    infer_renovation_condition,
    normalize_construction_type,
)
from cleaning.import_to_db import get_database_settings
import psycopg


def main() -> None:
    settings = get_database_settings()
    if settings["dbname"] == "rental_estimator":
        raise ValueError("Use the integrated schema database")
    updated_properties = 0

    with psycopg.connect(**settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    p.property_id,
                    p.construction_type,
                    p.construction_type_raw,
                    p.is_new_build,
                    p.renovation_condition,
                    p.building_type,
                    string_agg(
                        concat_ws(' ', l.title, l.description, l.listing_url, p.construction_type),
                        ' ' ORDER BY l.listing_id
                    ) AS listing_text
                FROM properties AS p
                LEFT JOIN listings AS l ON l.property_id = p.property_id
                GROUP BY
                    p.property_id,
                    p.construction_type,
                    p.construction_type_raw,
                    p.is_new_build,
                    p.renovation_condition,
                    p.building_type
                """
            )
            rows = cursor.fetchall()

            for (
                property_id,
                construction_type,
                construction_type_raw,
                is_new_build,
                renovation_condition,
                building_type,
                listing_text,
            ) in rows:
                text = listing_text or ""
                raw_type = construction_type_raw or construction_type
                inferred_type = normalize_construction_type(raw_type, text)
                inferred_new_build = infer_new_build(is_new_build, text)
                inferred_renovation = infer_renovation_condition(text)
                inferred_building_type = infer_building_type(
                    raw_type, inferred_new_build, text
                )

                if (construction_type or inferred_type, is_new_build if is_new_build is not None else inferred_new_build,
                    renovation_condition or inferred_renovation, building_type or inferred_building_type) == (
                    construction_type, is_new_build, renovation_condition, building_type):
                    continue
                cursor.execute(
                    """
                    UPDATE properties
                    SET
                        construction_type = COALESCE(construction_type, %s),
                        construction_type_raw = COALESCE(construction_type_raw, %s),
                        is_new_build = COALESCE(is_new_build, %s),
                        renovation_condition = COALESCE(renovation_condition, %s),
                        building_type = COALESCE(building_type, %s),
                        updated_at = CURRENT_TIMESTAMP
                    WHERE property_id = %s
                    """,
                    (
                        inferred_type,
                        construction_type_raw,
                        inferred_new_build,
                        inferred_renovation,
                        inferred_building_type,
                        property_id,
                    ),
                )
                updated_properties += cursor.rowcount

    print(f"Properties checked: {len(rows)}")
    print(f"Property rows updated: {updated_properties}")
    print("No listings or price records were inserted, deleted, or changed.")


if __name__ == "__main__":
    main()
