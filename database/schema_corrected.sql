
-- =========================================
-- 1. DATA SOURCES
-- =========================================

CREATE TABLE sources (
    source_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    base_url TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_source_name
        CHECK (TRIM(name) <> '')
);


-- =========================================
-- 2. CURRENCIES
-- =========================================

CREATE TABLE currencies (
    currency_code CHAR(3) PRIMARY KEY,
    name VARCHAR(50) NOT NULL,
    symbol VARCHAR(10),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    CONSTRAINT chk_currency_name
        CHECK (TRIM(name) <> '')
);


-- =========================================
-- 3. DISTRICTS
-- =========================================

CREATE TABLE districts (
    district_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    city_name VARCHAR(100) NOT NULL,
    name VARCHAR(100) NOT NULL,
    name_hy VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_district_city_name
        UNIQUE (city_name, name),

    CONSTRAINT chk_district_name
        CHECK (TRIM(name) <> '')
);


-- =========================================
-- 4. PROPERTY TYPES
-- =========================================

CREATE TABLE property_types (
    property_type_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    description TEXT,

    CONSTRAINT chk_property_type_code
        CHECK (TRIM(code) <> ''),

    CONSTRAINT chk_property_type_name
        CHECK (TRIM(name) <> '')
);


-- =========================================
-- INITIAL REFERENCE DATA
-- =========================================

-- Every source the cleaned dataset carries, so a fresh load can take the
-- dataset without a side script adding the missing ones.
INSERT INTO sources (name, base_url)
VALUES
    ('Bnakaran.com', 'https://www.bnakaran.com'),
    ('Estate.am', 'https://www.estate.am'),
    ('List.am', 'https://www.list.am'),
    ('Kvartal.am', 'https://kvartal.am'),
    ('WSE.am', 'https://wse.am')
ON CONFLICT (name) DO NOTHING;


INSERT INTO currencies (currency_code, name, symbol)
VALUES
    ('AMD', 'Armenian Dram', '֏'),
    ('USD', 'US Dollar', '$'),
    ('EUR', 'Euro', '€'),
    ('RUB', 'Russian Ruble', '₽')
ON CONFLICT (currency_code) DO NOTHING;


INSERT INTO districts (city_name, name, name_hy)
VALUES
    ('Yerevan', 'Ajapnyak', 'Աջափնյակ'),
    ('Yerevan', 'Arabkir', 'Արաբկիր'),
    ('Yerevan', 'Avan', 'Ավան'),
    ('Yerevan', 'Davtashen', 'Դավթաշեն'),
    ('Yerevan', 'Erebuni', 'Էրեբունի'),
    ('Yerevan', 'Kentron', 'Կենտրոն'),
    ('Yerevan', 'Malatia-Sebastia', 'Մալաթիա-Սեբաստիա'),
    ('Yerevan', 'Nor Nork', 'Նոր Նորք'),
    ('Yerevan', 'Nork-Marash', 'Նորք-Մարաշ'),
    ('Yerevan', 'Nubarashen', 'Նուբարաշեն'),
    ('Yerevan', 'Shengavit', 'Շենգավիթ'),
    ('Yerevan', 'Kanaker-Zeytun', 'Քանաքեռ-Զեյթուն')
ON CONFLICT (city_name, name) DO NOTHING;


INSERT INTO property_types (code, name, description)
VALUES
    ('APARTMENT', 'Apartment', 'Residential apartment'),
    ('HOUSE', 'House', 'Standalone residential house'),
    ('TOWNHOUSE', 'Townhouse', 'Multi-level attached residential property'),
    ('COMMERCIAL', 'Commercial property', 'Property intended for commercial use'),
    ('LAND', 'Land', 'Undeveloped land')
ON CONFLICT (code) DO NOTHING;


-- =========================================
-- 5. LOCATIONS
-- =========================================

CREATE TABLE locations (
    location_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    district_id BIGINT NOT NULL
        REFERENCES districts(district_id),

    address TEXT,
    building_name VARCHAR(255),

    latitude NUMERIC(9, 6),
    longitude NUMERIC(9, 6),

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_latitude
        CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),

    CONSTRAINT chk_longitude
        CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180)
);


-- =========================================
-- 6. PROPERTIES
-- =========================================

CREATE TABLE properties (
    property_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    property_type_id BIGINT NOT NULL
        REFERENCES property_types(property_type_id),

    location_id BIGINT
        REFERENCES locations(location_id),

    rooms NUMERIC(3, 1),
    bedrooms SMALLINT,
    bathrooms SMALLINT,

    area_sqm NUMERIC(10, 2),
    floor SMALLINT,
    total_floors SMALLINT,

    construction_type VARCHAR(50),
    construction_type_raw VARCHAR(100),
    year_built SMALLINT,

    is_new_build BOOLEAN,
    renovation_condition VARCHAR(50),
    building_type VARCHAR(100),

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_property_rooms
        CHECK (rooms IS NULL OR rooms >= 0),

    CONSTRAINT chk_property_bedrooms
        CHECK (bedrooms IS NULL OR bedrooms >= 0),

    CONSTRAINT chk_property_bathrooms
        CHECK (bathrooms IS NULL OR bathrooms >= 0),

    CONSTRAINT chk_property_area
        CHECK (area_sqm IS NULL OR area_sqm > 0),

    CONSTRAINT chk_property_floors
        CHECK (
            (floor IS NULL OR floor > 0)
            AND
            (total_floors IS NULL OR total_floors > 0)
            AND
            (floor IS NULL OR total_floors IS NULL OR floor <= total_floors)
        ),

    CONSTRAINT chk_property_year_built
        CHECK (year_built IS NULL OR year_built BETWEEN 1000 AND 2100)
);


-- =========================================
-- 7. LISTINGS
-- =========================================

CREATE TABLE listings (
    listing_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    source_id BIGINT NOT NULL
        REFERENCES sources(source_id),

    property_id BIGINT
        REFERENCES properties(property_id),

    external_id VARCHAR(150) NOT NULL,
    listing_url TEXT NOT NULL,

    title TEXT,
    description TEXT,

    transaction_type VARCHAR(20) NOT NULL,
    rental_period VARCHAR(20),

    status VARCHAR(20) NOT NULL DEFAULT 'active',

    published_at TIMESTAMPTZ,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_listing_source_external_id
        UNIQUE (source_id, external_id),

    CONSTRAINT chk_transaction_type
        CHECK (transaction_type IN ('sale', 'rent')),

    CONSTRAINT chk_rental_period
        CHECK (
            (transaction_type = 'sale' AND rental_period IS NULL)
            OR
            (transaction_type = 'rent'
             AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly'))
        ),

    CONSTRAINT chk_listing_status
        CHECK (status IN ('active', 'inactive', 'removed', 'unknown')),

    CONSTRAINT chk_listing_dates
        CHECK (last_seen_at >= first_seen_at)
);


-- =========================================
-- 8. LISTING PRICES
-- =========================================

CREATE TABLE listing_prices (
    price_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    listing_id BIGINT NOT NULL
        REFERENCES listings(listing_id) ON DELETE CASCADE,

    price_status VARCHAR(30) NOT NULL,

    amount NUMERIC(14, 2),
    currency_code CHAR(3)
        REFERENCES currencies(currency_code),

    amount_amd NUMERIC(16, 2),
    exchange_rate NUMERIC(16, 6),
    exchange_rate_date DATE,

    observed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_price_status
        CHECK (
            price_status IN (
                'specified',
                'by_agreement',
                'upon_request',
                'not_provided'
            )
        ),

    CONSTRAINT chk_price_amount
        CHECK (
            (price_status = 'specified'
             AND amount > 0
             AND currency_code IS NOT NULL)
            OR
            (price_status <> 'specified'
             AND amount IS NULL
             AND currency_code IS NULL)
        ),

    CONSTRAINT chk_price_amd
        CHECK (amount_amd IS NULL OR amount_amd > 0),

    CONSTRAINT chk_exchange_rate
        CHECK (exchange_rate IS NULL OR exchange_rate > 0),

    CONSTRAINT chk_amd_conversion
        CHECK (
            amount_amd IS NULL
            OR
            (price_status = 'specified'
             AND exchange_rate IS NOT NULL
             AND exchange_rate_date IS NOT NULL)
        ),

    CONSTRAINT uq_listing_price_observation
        UNIQUE (listing_id, observed_at)
);


-- =========================================
-- 9. LISTING PHOTOS
-- =========================================

CREATE TABLE listing_photos (
    photo_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    listing_id BIGINT NOT NULL
        REFERENCES listings(listing_id) ON DELETE CASCADE,

    image_url TEXT NOT NULL,
    image_hash VARCHAR(128),

    display_order SMALLINT,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,

    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_photo_display_order
        CHECK (display_order IS NULL OR display_order >= 0),

    CONSTRAINT uq_listing_photo_url
        UNIQUE (listing_id, image_url)
);


-- =========================================
-- 10. AMENITIES
-- =========================================

CREATE TABLE amenities (
    amenity_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    code VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    name_hy VARCHAR(100),
    category VARCHAR(50),

    CONSTRAINT chk_amenity_code
        CHECK (TRIM(code) <> ''),

    CONSTRAINT chk_amenity_name
        CHECK (TRIM(name) <> '')
);


-- =========================================
-- 11. PROPERTY AMENITIES
-- =========================================

CREATE TABLE property_amenities (
    property_id BIGINT NOT NULL
        REFERENCES properties(property_id) ON DELETE CASCADE,

    amenity_id BIGINT NOT NULL
        REFERENCES amenities(amenity_id),

    PRIMARY KEY (property_id, amenity_id)
);


-- =========================================
-- INITIAL AMENITIES
-- =========================================

INSERT INTO amenities (code, name, name_hy, category)
VALUES
    ('ELEVATOR', 'Elevator', 'Վերելակ', 'building'),
    ('PARKING', 'Parking', 'Ավտոկայանատեղի', 'building'),
    ('SECURITY', 'Security', 'Անվտանգություն', 'building'),
    ('BALCONY', 'Balcony', 'Պատշգամբ', 'property'),
    ('AIR_CONDITIONING', 'Air conditioning', 'Օդորակիչ', 'utility'),
    ('CENTRAL_HEATING', 'Central heating', 'Կենտրոնացված ջեռուցում', 'utility'),
    ('INDIVIDUAL_HEATING', 'Individual heating', 'Անհատական ջեռուցում', 'utility'),
    ('FURNISHED', 'Furnished', 'Կահավորված', 'interior'),
    ('RENOVATED', 'Renovated', 'Վերանորոգված', 'interior'),
    ('POOL', 'Swimming pool', 'Լողավազան', 'building'),
    ('GARDEN', 'Garden', 'Այգի', 'property'),
    ('INTERNET', 'Internet', 'Ինտերնետ', 'utility')
ON CONFLICT (code) DO NOTHING;


-- =========================================
-- 12. SCRAPE RUNS
-- =========================================

CREATE TABLE scrape_runs (
    scrape_run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    source_id BIGINT NOT NULL
        REFERENCES sources(source_id),

    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMPTZ,

    status VARCHAR(20) NOT NULL DEFAULT 'running',

    listings_found INTEGER NOT NULL DEFAULT 0,
    listings_inserted INTEGER NOT NULL DEFAULT 0,
    listings_updated INTEGER NOT NULL DEFAULT 0,
    listings_failed INTEGER NOT NULL DEFAULT 0,

    error_message TEXT,

    CONSTRAINT chk_scrape_run_status
        CHECK (status IN ('running', 'completed', 'failed', 'partially_completed')),

    CONSTRAINT chk_scrape_run_counts
        CHECK (
            listings_found >= 0
            AND listings_inserted >= 0
            AND listings_updated >= 0
            AND listings_failed >= 0
        ),

    CONSTRAINT chk_scrape_run_dates
        CHECK (finished_at IS NULL OR finished_at >= started_at)
);


-- =========================================
-- 13. RAW LISTING SNAPSHOTS
-- =========================================

CREATE TABLE raw_listing_snapshots (
    snapshot_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    scrape_run_id BIGINT NOT NULL
        REFERENCES scrape_runs(scrape_run_id),

    listing_id BIGINT
        REFERENCES listings(listing_id) ON DELETE SET NULL,

    source_external_id VARCHAR(150) NOT NULL,

    raw_data JSONB NOT NULL,

    captured_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_snapshot_data
        CHECK (jsonb_typeof(raw_data) = 'object')
);


-- =========================================
-- 14. LISTING STATUS HISTORY
-- =========================================

CREATE TABLE listing_status_history (
    status_history_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    listing_id BIGINT NOT NULL
        REFERENCES listings(listing_id) ON DELETE CASCADE,

    old_status VARCHAR(20),
    new_status VARCHAR(20) NOT NULL,

    changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    reason TEXT,

    CONSTRAINT chk_old_listing_status
        CHECK (
            old_status IS NULL
            OR old_status IN ('active', 'inactive', 'removed', 'unknown')
        ),

    CONSTRAINT chk_new_listing_status
        CHECK (
            new_status IN ('active', 'inactive', 'removed', 'unknown')
        )
);



-- =========================================
-- 15. POINTS OF INTEREST
-- =========================================

CREATE TABLE points_of_interest (
    poi_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    name VARCHAR(255) NOT NULL,
    category VARCHAR(50) NOT NULL,

    district_id BIGINT
        REFERENCES districts(district_id),

    address TEXT,

    latitude NUMERIC(9, 6) NOT NULL,
    longitude NUMERIC(9, 6) NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_poi_category
        CHECK (
            category IN (
                'metro_station',
                'university',
                'school',
                'hospital',
                'shopping_center',
                'park',
                'city_center',
                'other'
            )
        ),

    CONSTRAINT chk_poi_latitude
        CHECK (latitude BETWEEN -90 AND 90),

    CONSTRAINT chk_poi_longitude
        CHECK (longitude BETWEEN -180 AND 180)
);


-- =========================================
-- 16. NEIGHBORHOOD PRICE STATISTICS
-- =========================================

CREATE TABLE neighborhood_price_statistics (
    statistic_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    district_id BIGINT NOT NULL
        REFERENCES districts(district_id),

    property_type_id BIGINT NOT NULL
        REFERENCES property_types(property_type_id),

    transaction_type VARCHAR(20) NOT NULL,
    rental_period VARCHAR(20) NOT NULL DEFAULT 'not_applicable',

    period_start DATE NOT NULL,
    period_end DATE NOT NULL,

    sample_count INTEGER NOT NULL,

    average_price_per_sqm_amd NUMERIC(16, 2),
    median_price_per_sqm_amd NUMERIC(16, 2),
    stddev_price_per_sqm_amd NUMERIC(16, 2),

    min_price_per_sqm_amd NUMERIC(16, 2),
    max_price_per_sqm_amd NUMERIC(16, 2),

    calculated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_stat_transaction_type
        CHECK (transaction_type IN ('sale', 'rent')),

    CONSTRAINT chk_stat_rental_period
        CHECK (
            (transaction_type = 'sale' AND rental_period = 'not_applicable')
            OR
            (transaction_type = 'rent'
             AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly'))
        ),

    CONSTRAINT chk_stat_period
        CHECK (period_end >= period_start),

    CONSTRAINT chk_stat_sample_count
        CHECK (sample_count >= 0),

    CONSTRAINT chk_stat_values
    CHECK (
        (
            sample_count = 0
            AND average_price_per_sqm_amd IS NULL
            AND median_price_per_sqm_amd IS NULL
            AND stddev_price_per_sqm_amd IS NULL
        )
        OR
        (
            sample_count > 0
            AND average_price_per_sqm_amd > 0
            AND median_price_per_sqm_amd > 0
            AND (
                stddev_price_per_sqm_amd IS NULL
                OR stddev_price_per_sqm_amd >= 0
            )
        )
    ),

    CONSTRAINT uq_neighborhood_statistic
        UNIQUE (
            district_id,
            property_type_id,
            transaction_type,
            rental_period,
            period_start,
            period_end
        )
);


-- =========================================
-- 17. VALUATION RESULTS
-- =========================================

CREATE TABLE valuation_results (
    valuation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    property_id BIGINT
        REFERENCES properties(property_id) ON DELETE SET NULL,

    district_id BIGINT
        REFERENCES districts(district_id),

    latitude NUMERIC(9, 6) NOT NULL,
    longitude NUMERIC(9, 6) NOT NULL,

    transaction_type VARCHAR(20) NOT NULL,
    rental_period VARCHAR(20) NOT NULL DEFAULT 'not_applicable',

    estimated_price_amd NUMERIC(16, 2) NOT NULL,
    estimated_price_stddev_amd NUMERIC(16, 2),

    model_version VARCHAR(100) NOT NULL,
    input_features JSONB NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_valuation_transaction
        CHECK (transaction_type IN ('sale', 'rent')),

    CONSTRAINT chk_valuation_rental_period
        CHECK (
            (transaction_type = 'sale' AND rental_period = 'not_applicable')
            OR
            (transaction_type = 'rent'
             AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly'))
        ),

    CONSTRAINT chk_valuation_price
        CHECK (estimated_price_amd > 0),

    CONSTRAINT chk_valuation_stddev
        CHECK (
            estimated_price_stddev_amd IS NULL
            OR estimated_price_stddev_amd >= 0
        ),

    CONSTRAINT chk_valuation_latitude
        CHECK (latitude BETWEEN -90 AND 90),

    CONSTRAINT chk_valuation_longitude
        CHECK (longitude BETWEEN -180 AND 180),

    CONSTRAINT chk_valuation_features
        CHECK (jsonb_typeof(input_features) = 'object')
);


-- =========================================
-- 18. ANOMALY RECORDS
-- =========================================

CREATE TABLE anomaly_records (
    anomaly_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    listing_id BIGINT NOT NULL
        REFERENCES listings(listing_id) ON DELETE CASCADE,

    anomaly_type VARCHAR(50) NOT NULL,

    anomaly_score NUMERIC(6, 5),
    severity VARCHAR(20) NOT NULL DEFAULT 'medium',

    review_status VARCHAR(20) NOT NULL DEFAULT 'open',

    details JSONB NOT NULL DEFAULT '{}'::jsonb,

    detected_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMPTZ,

    CONSTRAINT chk_anomaly_type
        CHECK (
            anomaly_type IN (
                'unusual_price',
                'price_deviation',
                'inconsistent_attributes',
                'possible_duplicate',
                'suspicious_listing_pattern',
                'other'
            )
        ),

    CONSTRAINT chk_anomaly_score
        CHECK (
            anomaly_score IS NULL
            OR anomaly_score BETWEEN 0 AND 1
        ),

    CONSTRAINT chk_anomaly_severity
        CHECK (severity IN ('low', 'medium', 'high')),

    CONSTRAINT chk_anomaly_review_status
        CHECK (
            review_status IN (
                'open',
                'under_review',
                'confirmed',
                'false_positive',
                'resolved'
            )
        ),

    CONSTRAINT chk_anomaly_details
        CHECK (jsonb_typeof(details) = 'object')
);


-- -- =========================================
-- -- 19. LISTING ATTRIBUTES
-- -- =========================================

-- CREATE TABLE listing_attributes (
--     listing_id BIGINT PRIMARY KEY
--         REFERENCES listings(listing_id) ON DELETE CASCADE,

--     property_type_id BIGINT
--         REFERENCES property_types(property_type_id),

--     district_id BIGINT
--         REFERENCES districts(district_id),

--     address TEXT,

--     rooms NUMERIC(3, 1),
--     bedrooms SMALLINT,
--     bathrooms SMALLINT,

--     area_sqm NUMERIC(10, 2),
--     floor SMALLINT,
--     total_floors SMALLINT,

--     construction_type VARCHAR(50),
--     year_built SMALLINT,
--     is_new_build BOOLEAN,

--     latitude NUMERIC(9, 6),
--     longitude NUMERIC(9, 6),

--     updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

--     CONSTRAINT chk_listing_attributes_rooms
--         CHECK (rooms IS NULL OR rooms >= 0),

--     CONSTRAINT chk_listing_attributes_area
--         CHECK (area_sqm IS NULL OR area_sqm > 0),

--     CONSTRAINT chk_listing_attributes_floors
--         CHECK (
--             (floor IS NULL OR floor > 0)
--             AND
--             (total_floors IS NULL OR total_floors > 0)
--             AND
--             (floor IS NULL OR total_floors IS NULL OR floor <= total_floors)
--         ),

--     CONSTRAINT chk_listing_attributes_coordinates
--         CHECK (
--             (latitude IS NULL OR latitude BETWEEN -90 AND 90)
--             AND
--             (longitude IS NULL OR longitude BETWEEN -180 AND 180)
--         ),

--     CONSTRAINT chk_listing_attributes_coordinate_pair
--         CHECK (
--             (latitude IS NULL AND longitude IS NULL)
--             OR
--             (latitude IS NOT NULL AND longitude IS NOT NULL)
--         )
-- );


-- -- =========================================
-- -- 20. LISTING AMENITIES
-- -- =========================================

-- CREATE TABLE listing_amenities (
--     listing_id BIGINT NOT NULL
--         REFERENCES listings(listing_id) ON DELETE CASCADE,

--     amenity_id BIGINT NOT NULL
--         REFERENCES amenities(amenity_id),

--     PRIMARY KEY (listing_id, amenity_id)
-- );


-- =========================================
-- 21. DATA INTEGRITY IMPROVEMENTS
-- =========================================

-- A specified price must have a real positive amount.
ALTER TABLE listing_prices
    DROP CONSTRAINT chk_price_amount;

ALTER TABLE listing_prices
    ADD CONSTRAINT chk_price_amount
    CHECK (
        (
            price_status = 'specified'
            AND amount IS NOT NULL
            AND amount > 0
            AND currency_code IS NOT NULL
        )
        OR
        (
            price_status <> 'specified'
            AND amount IS NULL
            AND currency_code IS NULL
        )
    );

-- Property attribute validation is defined on the properties table above.


-- =========================================
-- 22. PHOTO INTEGRITY
-- =========================================

-- A listing can have at most one primary photo.
CREATE UNIQUE INDEX uq_listing_primary_photo
    ON listing_photos (listing_id)
    WHERE is_primary = TRUE;


-- =========================================
-- 23. PERFORMANCE INDEXES
-- =========================================

-- Properties and locations
CREATE INDEX idx_properties_location
    ON properties (location_id);

CREATE INDEX idx_properties_type
    ON properties (property_type_id);

CREATE INDEX idx_locations_district
    ON locations (district_id);

-- Listings
CREATE INDEX idx_listings_property
    ON listings (property_id);

CREATE INDEX idx_listings_status
    ON listings (status);

CREATE INDEX idx_listings_transaction_type
    ON listings (transaction_type);

CREATE INDEX idx_listings_last_seen
    ON listings (last_seen_at);

-- Prices
CREATE INDEX idx_listing_prices_observed
    ON listing_prices (observed_at DESC);


-- Photos
CREATE INDEX idx_listing_photos_hash
    ON listing_photos (image_hash)
    WHERE image_hash IS NOT NULL;

-- Amenities
CREATE INDEX idx_property_amenities_amenity
    ON property_amenities (amenity_id);


-- Scraping history
CREATE INDEX idx_scrape_runs_source
    ON scrape_runs (source_id, started_at DESC);

CREATE INDEX idx_snapshots_run
    ON raw_listing_snapshots (scrape_run_id);

CREATE INDEX idx_snapshots_listing
    ON raw_listing_snapshots (listing_id, captured_at DESC);

CREATE INDEX idx_status_history_listing
    ON listing_status_history (listing_id, changed_at DESC);

-- Geographical reference points
CREATE INDEX idx_poi_district
    ON points_of_interest (district_id);

CREATE INDEX idx_poi_category
    ON points_of_interest (category);

-- Analytics
CREATE INDEX idx_neighborhood_stats_lookup
    ON neighborhood_price_statistics (
        district_id,
        property_type_id,
        transaction_type,
        period_end DESC
    );

CREATE INDEX idx_valuation_property
    ON valuation_results (property_id, created_at DESC);

CREATE INDEX idx_valuation_district
    ON valuation_results (district_id, created_at DESC);

CREATE INDEX idx_anomaly_review_queue
    ON anomaly_records (review_status, severity, detected_at DESC);

CREATE INDEX idx_anomaly_listing
    ON anomaly_records (listing_id, detected_at DESC);



-- =========================================
-- 24. FINAL DATA INTEGRITY CORRECTIONS
-- =========================================

-- Rental listings must have an explicit rental period.
ALTER TABLE listings
    DROP CONSTRAINT chk_rental_period;

ALTER TABLE listings
    ADD CONSTRAINT chk_rental_period
    CHECK (
        (transaction_type = 'sale' AND rental_period IS NULL)
        OR
        (
            transaction_type = 'rent'
            AND rental_period IS NOT NULL
            AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly')
        )
    );


-- Apply the same protection to neighborhood statistics.
ALTER TABLE neighborhood_price_statistics
    DROP CONSTRAINT chk_stat_rental_period;

ALTER TABLE neighborhood_price_statistics
    ADD CONSTRAINT chk_stat_rental_period
    CHECK (
        (
            transaction_type = 'sale'
            AND rental_period = 'not_applicable'
        )
        OR
        (
            transaction_type = 'rent'
            AND rental_period IS NOT NULL
            AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly')
        )
    );


-- Apply the same protection to valuation results.
ALTER TABLE valuation_results
    DROP CONSTRAINT chk_valuation_rental_period;

ALTER TABLE valuation_results
    ADD CONSTRAINT chk_valuation_rental_period
    CHECK (
        (
            transaction_type = 'sale'
            AND rental_period = 'not_applicable'
        )
        OR
        (
            transaction_type = 'rent'
            AND rental_period IS NOT NULL
            AND rental_period IN ('daily', 'weekly', 'monthly', 'yearly')
        )
    );


-- Allow ground-floor properties.
ALTER TABLE properties
    DROP CONSTRAINT chk_property_floors;

ALTER TABLE properties
    ADD CONSTRAINT chk_property_floors
    CHECK (
        (floor IS NULL OR floor >= 0)
        AND
        (total_floors IS NULL OR total_floors > 0)
        AND
        (floor IS NULL OR total_floors IS NULL OR floor <= total_floors)
    );






-- =========================================
-- 15. PRICE HISTORY AND VALUATION GUARDS
-- =========================================
-- Also shipped as database/migrations/001_price_history_and_rent_limits.sql
-- for databases that are already loaded.

-- Monthly rent valuations stay inside the plausible band taken from the
-- dataset's own price statistics; see ml-engine/rentscope_ml/limits.py.
-- Sale valuations are a different order of magnitude and are not bounded here.
ALTER TABLE valuation_results
    ADD CONSTRAINT chk_valuation_monthly_rent_band
    CHECK (
        transaction_type <> 'rent'
        OR rental_period <> 'monthly'
        OR estimated_price_amd BETWEEN 30000 AND 5000000
    );
