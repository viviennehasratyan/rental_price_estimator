BEGIN;

CREATE TABLE IF NOT EXISTS listing_prices_removed_duplicates (
    price_id BIGINT PRIMARY KEY,
    listing_id BIGINT NOT NULL,
    price_status VARCHAR(30) NOT NULL,
    amount NUMERIC(14,2),
    currency_code CHAR(3),
    amount_amd NUMERIC(16,2),
    exchange_rate NUMERIC(16,6),
    exchange_rate_date DATE,
    observed_at TIMESTAMPTZ NOT NULL,
    removed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DROP TRIGGER IF EXISTS
    trg_skip_repeated_price_observation ON listing_prices;

DROP FUNCTION IF EXISTS skip_repeated_price_observation();

ALTER TABLE valuation_results
    DROP CONSTRAINT IF EXISTS chk_valuation_monthly_rent_band;

ALTER TABLE valuation_results
    ADD CONSTRAINT chk_valuation_monthly_rent_band
    CHECK (
        transaction_type <> 'rent'
        OR rental_period <> 'monthly'
        OR estimated_price_amd BETWEEN 30000 AND 5000000
    );

COMMIT;
