-- Additive, repeatable building-feature migration for the existing RentScope DB.
-- Does not drop tables, delete records, recreate the database, or change raw data.
BEGIN;

ALTER TABLE properties
    ADD COLUMN IF NOT EXISTS construction_type_raw VARCHAR(100);
ALTER TABLE properties
    ADD COLUMN IF NOT EXISTS renovation_condition VARCHAR(50);
ALTER TABLE properties
    ADD COLUMN IF NOT EXISTS building_type VARCHAR(100);

-- Preserve source wording before normalizing known construction labels.
UPDATE properties
SET construction_type_raw = construction_type
WHERE construction_type IS NOT NULL
  AND construction_type_raw IS NULL AND building_type IS NULL;

-- Normalize known labels but preserve unfamiliar existing values for review.
UPDATE properties
SET construction_type = CASE lower(trim(construction_type))
    WHEN 'մոնոլիտ' THEN 'Monolithic'
    WHEN 'монолит' THEN 'Monolithic'
    WHEN 'monolithic' THEN 'Monolithic'
    WHEN 'monolith' THEN 'Monolithic'
    WHEN 'քարե' THEN 'Stone'
    WHEN 'քարե շենք' THEN 'Stone'
    WHEN 'stone' THEN 'Stone'
    WHEN 'панельный' THEN 'Panel'
    WHEN 'պանելային' THEN 'Panel'
    WHEN 'panel' THEN 'Panel'
    WHEN 'աղյուսե' THEN 'Brick'
    WHEN 'աղյուսային' THEN 'Brick'
    WHEN 'brick' THEN 'Brick'
    WHEN 'խառը' THEN 'Mixed'
    WHEN 'mixed' THEN 'Mixed'
    WHEN 'other' THEN 'Other'
    ELSE construction_type
END
WHERE construction_type IS NOT NULL AND construction_type IS NOT DISTINCT FROM construction_type_raw AND building_type IS NULL;

-- Initial labels use structured evidence. Text backfill enriches them later.
UPDATE properties
SET building_type = CASE
    WHEN is_new_build IS TRUE AND construction_type = 'Monolithic' THEN 'New Build - Monolithic Building'
    WHEN is_new_build IS TRUE AND construction_type = 'Stone' THEN 'New Build - Stone Building'
    WHEN is_new_build IS TRUE AND construction_type = 'Panel' THEN 'New Build - Panel Building'
    WHEN is_new_build IS TRUE AND construction_type = 'Brick' THEN 'New Build - Brick Building'
    WHEN is_new_build IS TRUE AND construction_type = 'Mixed' THEN 'New Build - Other Construction'
    WHEN is_new_build IS TRUE THEN 'New Build'
    WHEN construction_type = 'Monolithic' THEN 'Monolithic Building'
    WHEN construction_type = 'Stone' THEN 'Stone Building'
    WHEN construction_type = 'Panel' THEN 'Panel Building'
    WHEN construction_type = 'Brick' THEN 'Brick Building'
    WHEN construction_type = 'Mixed' THEN 'Mixed-Construction Building'
    WHEN construction_type = 'Other' THEN 'Other Building Type'
    ELSE NULL
END
WHERE building_type IS NULL AND (is_new_build OR construction_type IN ('Stone','Brick','Mixed','Other','Monolithic','Panel'));

COMMENT ON COLUMN properties.building_type IS
    'ML-facing building category. New-build status is combined with known construction material; NULL means unknown.';
COMMENT ON COLUMN properties.construction_type IS
    'Standardized construction material/type, e.g. Stone, Monolithic, Panel.';
COMMENT ON COLUMN properties.construction_type_raw IS
    'Original source construction label retained for provenance.';
COMMENT ON COLUMN properties.renovation_condition IS
    'Standardized apartment condition; NULL means not stated.';

CREATE INDEX IF NOT EXISTS idx_properties_building_type
    ON properties (building_type);

-- Keep existing view columns in their original order and append the two
-- additional feature columns so CREATE OR REPLACE remains compatible.
CREATE OR REPLACE VIEW ml_rental_training_data AS
SELECT
    l.listing_id,
    p.property_id,
    p.area_sqm,
    p.rooms,
    p.floor,
    p.total_floors,
    d.name AS district,
    p.building_type,
    p.renovation_condition,
    latest_price.amount_amd AS price_amount,
    latest_price.observed_at AS price_observed_at,
    p.construction_type,
    p.is_new_build
FROM listings AS l
JOIN properties AS p ON p.property_id = l.property_id
LEFT JOIN locations AS loc ON loc.location_id = p.location_id
LEFT JOIN districts AS d ON d.district_id = loc.district_id
JOIN LATERAL (
    SELECT lp.amount_amd, lp.observed_at
    FROM listing_prices AS lp
    WHERE lp.listing_id = l.listing_id
      AND lp.price_status = 'specified'
      AND lp.amount_amd > 0
    ORDER BY lp.observed_at DESC, lp.price_id DESC
    LIMIT 1
) AS latest_price ON TRUE
WHERE l.transaction_type = 'rent'
  AND l.rental_period = 'monthly'
  AND p.area_sqm > 0
  AND latest_price.amount_amd > 0;

COMMIT;
