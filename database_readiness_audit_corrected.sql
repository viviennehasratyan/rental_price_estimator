-- Rental Price Estimator: read-only PostgreSQL database readiness audit
-- Run from your terminal:
-- docker exec -i rental-estimator-db psql -U rental_user -d rental_estimator < database_readiness_audit.sql
-- This script does NOT insert, update, delete, or alter database objects.

\pset pager off
\set ON_ERROR_STOP on
\echo '============================================================'
\echo 'RENTAL PRICE ESTIMATOR - DATABASE READINESS AUDIT'
\echo 'READ-ONLY: no database data or schema will be changed'
\echo '============================================================'

-- 1. Database and schema inventory
\echo ''
\echo '1) TABLE INVENTORY'
SELECT table_name,
       COUNT(*) AS column_count,
       COUNT(*) FILTER (WHERE is_nullable = 'NO') AS required_columns,
       COUNT(*) FILTER (WHERE is_nullable = 'YES') AS nullable_columns
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN (
    'amenities','anomaly_records','currencies','districts',
    'listing_photos','listing_prices','listing_status_history',
    'listings','locations','neighborhood_price_statistics','points_of_interest',
    'properties','property_amenities','property_types','raw_listing_snapshots',
    'scrape_runs','sources','valuation_results'
  )
GROUP BY table_name
ORDER BY table_name;

-- 2. Required-column null audit. PostgreSQL NOT NULL constraints should make these zero.
\echo ''
\echo '2) NULLS IN DATABASE-REQUIRED COLUMNS (EXPECTED: ZERO ROWS)'
CREATE TEMP TABLE audit_required_nulls (
    table_name text,
    column_name text,
    null_count bigint
);
DO $$
DECLARE r record;
DECLARE n bigint;
BEGIN
  FOR r IN
    SELECT table_name, column_name
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND is_nullable = 'NO'
      AND table_name IN (
        'amenities','anomaly_records','currencies','districts',
        'listing_photos','listing_prices','listing_status_history',
        'listings','locations','neighborhood_price_statistics','points_of_interest',
        'properties','property_amenities','property_types','raw_listing_snapshots',
        'scrape_runs','sources','valuation_results'
      )
  LOOP
    EXECUTE format('SELECT COUNT(*) FROM public.%I WHERE %I IS NULL', r.table_name, r.column_name) INTO n;
    IF n > 0 THEN
      INSERT INTO audit_required_nulls VALUES (r.table_name, r.column_name, n);
    END IF;
  END LOOP;
END $$;
SELECT * FROM audit_required_nulls ORDER BY table_name, column_name;

-- 3. Missing values in nullable columns. These are INFORMATIONAL, not automatically failures.
\echo ''
\echo '3) NULL / BLANK COUNTS IN NULLABLE COLUMNS (REVIEW BUSINESS MEANING)'
CREATE TEMP TABLE audit_optional_missing (
    table_name text,
    column_name text,
    null_count bigint,
    blank_count bigint
);
DO $$
DECLARE r record;
DECLARE n bigint;
DECLARE b bigint;
BEGIN
  FOR r IN
    SELECT table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND is_nullable = 'YES'
      AND table_name IN (
        'amenities','anomaly_records','currencies','districts',
        'listing_photos','listing_prices','listing_status_history',
        'listings','locations','neighborhood_price_statistics','points_of_interest',
        'properties','property_amenities','property_types','raw_listing_snapshots',
        'scrape_runs','sources','valuation_results'
      )
  LOOP
    IF r.data_type IN ('character varying','character','text') THEN
      EXECUTE format(
        'SELECT COUNT(*) FILTER (WHERE %1$I IS NULL), COUNT(*) FILTER (WHERE %1$I IS NOT NULL AND BTRIM(%1$I) = '''') FROM public.%2$I',
        r.column_name, r.table_name
      ) INTO n, b;
    ELSE
      EXECUTE format('SELECT COUNT(*) FILTER (WHERE %1$I IS NULL), 0 FROM public.%2$I', r.column_name, r.table_name) INTO n, b;
    END IF;
    IF n > 0 OR b > 0 THEN
      INSERT INTO audit_optional_missing VALUES (r.table_name, r.column_name, n, b);
    END IF;
  END LOOP;
END $$;
SELECT * FROM audit_optional_missing
WHERE null_count > 0 OR blank_count > 0
ORDER BY table_name, column_name;

-- 4. Foreign-key integrity and validation state
\echo ''
\echo '4) FOREIGN-KEY CONSTRAINTS (NOT VALID CONSTRAINTS NEED ATTENTION)'
SELECT conrelid::regclass AS table_name,
       conname AS constraint_name,
       confrelid::regclass AS referenced_table,
       convalidated AS validated
FROM pg_constraint
WHERE contype = 'f'
  AND connamespace = 'public'::regnamespace
ORDER BY conrelid::regclass::text, conname;

-- 5. Known business-key duplicate checks. Historical price observations are retained;
-- only same listing + same observed_at is treated as a duplicate key candidate.
\echo ''
\echo '5) DUPLICATE BUSINESS-KEY CHECKS (EXPECTED: ZERO ROWS)'
\echo '5a) Duplicate source + external_id listings'
SELECT source_id, external_id, COUNT(*) AS record_count,
       ARRAY_AGG(listing_id ORDER BY listing_id) AS listing_ids
FROM listings
GROUP BY source_id, external_id
HAVING COUNT(*) > 1
ORDER BY record_count DESC, source_id, external_id;

\echo '5b) Duplicate listing + observed_at price observations'
SELECT listing_id, observed_at, COUNT(*) AS record_count,
       ARRAY_AGG(price_id ORDER BY price_id) AS price_ids
FROM listing_prices
GROUP BY listing_id, observed_at
HAVING COUNT(*) > 1
ORDER BY record_count DESC, listing_id, observed_at;


\echo '5d) Duplicate property-amenity relationships'
SELECT property_id, amenity_id, COUNT(*) AS record_count
FROM property_amenities
GROUP BY property_id, amenity_id
HAVING COUNT(*) > 1;

\echo '5e) Duplicate photo URLs within a listing'
SELECT listing_id, image_url, COUNT(*) AS record_count,
       ARRAY_AGG(photo_id ORDER BY photo_id) AS photo_ids
FROM listing_photos
GROUP BY listing_id, image_url
HAVING COUNT(*) > 1
ORDER BY record_count DESC, listing_id;

-- 6. Orphan relationship checks (explicitly tests common application relationships).
\echo ''
\echo '6) ORPHAN / MISSING RELATIONSHIP COUNTS'
SELECT 'listings without properties' AS check_name, COUNT(*) AS issue_count
FROM listings l LEFT JOIN properties p ON p.property_id = l.property_id
WHERE p.property_id IS NULL
UNION ALL
SELECT 'properties without a location link', COUNT(*)
FROM properties WHERE location_id IS NULL
UNION ALL
SELECT 'properties with invalid location link', COUNT(*)
FROM properties p LEFT JOIN locations loc ON loc.location_id = p.location_id
WHERE p.location_id IS NOT NULL AND loc.location_id IS NULL
UNION ALL
SELECT 'properties with invalid property type', COUNT(*)
FROM properties p LEFT JOIN property_types pt ON pt.property_type_id = p.property_type_id
WHERE pt.property_type_id IS NULL
UNION ALL
SELECT 'listings with invalid source', COUNT(*)
FROM listings l LEFT JOIN sources s ON s.source_id = l.source_id
WHERE s.source_id IS NULL
UNION ALL
SELECT 'price observations without listing', COUNT(*)
FROM listing_prices lp LEFT JOIN listings l ON l.listing_id = lp.listing_id
WHERE l.listing_id IS NULL
UNION ALL
SELECT 'photos without listing', COUNT(*)
FROM listing_photos ph LEFT JOIN listings l ON l.listing_id = ph.listing_id
WHERE l.listing_id IS NULL
ORDER BY check_name;

-- 7. Price integrity, with by_agreement correctly excluded from numeric-price requirements.
\echo ''
\echo '7) PRICE DATA QUALITY'
SELECT price_status, COUNT(*) AS observations,
       COUNT(*) FILTER (WHERE amount IS NULL) AS missing_original_amount,
       COUNT(*) FILTER (WHERE currency_code IS NULL) AS missing_currency,
       COUNT(*) FILTER (WHERE amount_amd IS NULL) AS missing_amd_amount,
       COUNT(*) FILTER (WHERE exchange_rate IS NULL) AS missing_exchange_rate,
       COUNT(*) FILTER (WHERE exchange_rate_date IS NULL) AS missing_rate_date
FROM listing_prices
GROUP BY price_status
ORDER BY price_status;

\echo '7a) Numeric-price observations missing required price/conversion fields (EXPECTED: ZERO)'
SELECT price_id, listing_id, price_status, amount, currency_code,
       amount_amd, exchange_rate, exchange_rate_date
FROM listing_prices
WHERE price_status <> 'by_agreement'
  AND (amount IS NULL OR currency_code IS NULL OR amount_amd IS NULL
       OR exchange_rate IS NULL OR exchange_rate_date IS NULL)
ORDER BY price_id;

\echo '7b) by_agreement observations carrying a numeric amount (REVIEW, NOT AUTOMATICALLY WRONG)'
SELECT price_id, listing_id, amount, currency_code, amount_amd
FROM listing_prices
WHERE price_status = 'by_agreement'
  AND (amount IS NOT NULL OR currency_code IS NOT NULL OR amount_amd IS NOT NULL)
ORDER BY price_id;

-- 8. Domain / range checks on important property and listing fields.
\echo ''
\echo '8) INVALID OR SUSPICIOUS CORE VALUES (EXPECTED: ZERO, EXCEPT REVIEWABLE STATUS VALUES)'
SELECT 'properties: non-positive area' AS check_name, COUNT(*) AS issue_count
FROM properties WHERE area_sqm IS NOT NULL AND area_sqm <= 0
UNION ALL
SELECT 'properties: negative room/bed/bath counts', COUNT(*)
FROM properties WHERE rooms < 0 OR bedrooms < 0 OR bathrooms < 0
UNION ALL
SELECT 'properties: floor greater than total floors', COUNT(*)
FROM properties WHERE floor IS NOT NULL AND total_floors IS NOT NULL AND floor > total_floors
UNION ALL
SELECT 'listings: last_seen_at before first_seen_at', COUNT(*)
FROM listings WHERE last_seen_at < first_seen_at
UNION ALL
SELECT 'listing_prices: negative amount', COUNT(*)
FROM listing_prices WHERE amount < 0 OR amount_amd < 0
UNION ALL
SELECT 'locations: latitude outside valid range', COUNT(*)
FROM locations WHERE latitude IS NOT NULL AND (latitude < -90 OR latitude > 90)
UNION ALL
SELECT 'locations: longitude outside valid range', COUNT(*)
FROM locations WHERE longitude IS NOT NULL AND (longitude < -180 OR longitude > 180)
ORDER BY check_name;

-- 9. Potentially repeated attributes stored in multiple tables.
\echo ''
\echo '9) SAME-NAMED COLUMNS ACROSS CORE TABLES (CANDIDATES TO REVIEW, NOT AUTOMATIC DUPLICATES)'
SELECT a.column_name,
       STRING_AGG(a.table_name, ', ' ORDER BY a.table_name) AS appears_in_tables
FROM information_schema.columns a
WHERE a.table_schema = 'public'
  AND a.table_name IN ('properties','locations','listings','listing_prices')
  AND a.column_name IN (
    SELECT column_name
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name IN ('properties','locations','listings','listing_prices')
    GROUP BY column_name
    HAVING COUNT(DISTINCT table_name) > 1
  )
GROUP BY a.column_name
ORDER BY a.column_name;


\echo ''
\echo '10) ROW COUNTS FOR FRONTEND / BACKEND INTEGRATION'
SELECT 'listings' AS table_name, COUNT(*) AS row_count FROM listings
UNION ALL SELECT 'properties', COUNT(*) FROM properties
UNION ALL SELECT 'locations', COUNT(*) FROM locations
UNION ALL SELECT 'listing_prices', COUNT(*) FROM listing_prices
UNION ALL SELECT 'listing_photos', COUNT(*) FROM listing_photos
UNION ALL SELECT 'property_amenities', COUNT(*) FROM property_amenities
UNION ALL SELECT 'sources', COUNT(*) FROM sources
UNION ALL SELECT 'districts', COUNT(*) FROM districts
UNION ALL SELECT 'property_types', COUNT(*) FROM property_types
ORDER BY table_name;

\echo ''
\echo 'AUDIT FINISHED. Review sections 2, 5, 6, 7a, and 8 for hard failures.'
\echo 'Sections 3 and 9 are diagnostic: nullable fields and overlapping attributes may be intentional.'
\echo 'This script did not modify the database.'

-- 11. Building-feature coverage (run after the additive building-feature migration).
\echo ''
\echo '11) BUILDING-FEATURE COVERAGE (REQUIRES BUILDING-FEATURE MIGRATION)'
SELECT
    COUNT(*) AS total_properties,
    COUNT(building_type) AS with_building_type,
    COUNT(construction_type) AS with_construction_type,
    COUNT(*) FILTER (WHERE is_new_build IS TRUE) AS marked_new_build,
    COUNT(renovation_condition) AS with_renovation_condition
FROM properties;

\echo '11a) Building type distribution'
SELECT COALESCE(building_type, 'Unknown') AS building_type,
       COUNT(*) AS property_count
FROM properties
GROUP BY building_type
ORDER BY property_count DESC;

\echo '11b) Construction type distribution'
SELECT COALESCE(construction_type, 'Unknown') AS construction_type,
       COUNT(*) AS property_count
FROM properties
GROUP BY construction_type
ORDER BY property_count DESC;

\echo '11c) ML training view coverage'
SELECT COUNT(*) AS monthly_rental_training_rows,
       COUNT(building_type) AS rows_with_building_type,
       COUNT(construction_type) AS rows_with_construction_type,
       COUNT(*) FILTER (WHERE is_new_build IS TRUE) AS rows_marked_new_build,
       COUNT(price_amount) AS rows_with_amd_target
FROM ml_rental_training_data;
