"""Database tests against a real PostgreSQL server.

They run only when one is reachable, so the suite still passes without it:

    DB_HOST=127.0.0.1 DB_PORT=5432 DB_USER=rental_user DB_PASSWORD=... \
        python -m pytest backend/tests/test_database.py -q

Each test session creates its own scratch database from
database/schema_corrected.sql and drops it afterwards. No existing database is
touched.
"""

import os
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cleaning"))

psycopg = pytest.importorskip("psycopg")

SCHEMA = ROOT / "database/schema_corrected.sql"
MIGRATION = ROOT / "database/migrations/001_price_history_and_rent_limits.sql"
FIXTURE = ROOT / "backend/tests/fixtures/listings_sample.csv"

ADMIN = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "user": os.getenv("DB_USER", "rental_user"),
    "dbname": os.getenv("DB_MAINTENANCE_NAME", "postgres"),
}
if os.getenv("DB_PASSWORD"):
    ADMIN["password"] = os.environ["DB_PASSWORD"]


def server_reachable():
    try:
        with psycopg.connect(**ADMIN, connect_timeout=3):
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not server_reachable(), reason="no PostgreSQL server reachable")


@pytest.fixture
def db():
    """A scratch database with the corrected schema applied."""
    name = f"rentscope_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(**ADMIN, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    settings = {**ADMIN, "dbname": name}
    try:
        with psycopg.connect(**settings, autocommit=True) as conn:
            conn.execute(SCHEMA.read_text())
        yield settings
    finally:
        with psycopg.connect(**ADMIN, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def run_import(settings, csv_path=FIXTURE, expected=3, monkeypatch=None):
    import import_to_db

    env = {"DB_HOST": str(settings["host"]), "DB_PORT": str(settings["port"]),
           "DB_NAME": settings["dbname"], "DB_USER": settings["user"],
           "DB_PASSWORD": settings.get("password", "")}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import_to_db.main(str(csv_path), expected, apply=True)


def scalar(settings, sql, params=None):
    with psycopg.connect(**settings) as conn:
        return conn.execute(sql, params).fetchone()[0]


# ---------------------------------------------------------------- the schema
def test_the_corrected_schema_applies_and_carries_the_guards(db):
    assert scalar(db, "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'") == 18
    assert scalar(db, "SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_skip_repeated_price_observation'") == 0
    assert scalar(db, "SELECT count(*) FROM pg_constraint WHERE conname = 'chk_valuation_monthly_rent_band'") == 1
    # The dataset's own sources and currencies are seeded, so an import needs no side script.
    assert scalar(db, "SELECT count(*) FROM sources") == 5
    assert scalar(db, "SELECT count(*) FROM currencies") == 4


# ------------------------------------------------- importing the same data
def test_importing_the_same_dataset_twice_adds_no_price_rows(db, monkeypatch):
    run_import(db, monkeypatch=monkeypatch)
    after_first = scalar(db, "SELECT count(*) FROM listing_prices")
    assert after_first == 3

    run_import(db, monkeypatch=monkeypatch)
    run_import(db, monkeypatch=monkeypatch)

    assert scalar(db, "SELECT count(*) FROM listing_prices") == after_first
    assert scalar(db, "SELECT count(*) FROM listings") == 3
    assert scalar(db, "SELECT count(*) FROM properties") == 3
    assert scalar(db, "SELECT count(*) FROM locations") == 3
    assert scalar(db, "SELECT count(*) FROM listing_photos") == 6
    # Including the row with no collection date, which used to get a new
    # observation stamped with the time of every run.
    assert scalar(db, "SELECT max(c) FROM (SELECT count(*) c FROM listing_prices GROUP BY listing_id) s") == 1


def test_the_area_of_every_listing_survives_a_reimport(db, monkeypatch):
    run_import(db, monkeypatch=monkeypatch)
    run_import(db, monkeypatch=monkeypatch)
    assert scalar(db, "SELECT count(*) FROM properties") == scalar(db, "SELECT count(area_sqm) FROM properties")


def test_a_changed_rent_is_added_to_the_history(db, monkeypatch, tmp_path):
    import csv

    run_import(db, monkeypatch=monkeypatch)

    rows = list(csv.DictReader(FIXTURE.open(encoding="utf-8-sig")))
    rows[0]["price_amount"] = "480000"
    rows[0]["price_amount_original"] = "480000"
    rows[0]["scraped_at"] = "2026-12-12T08:00:00+00:00"
    later = tmp_path / "later_collection.csv"
    with later.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    run_import(db, csv_path=later, monkeypatch=monkeypatch)

    history = scalar(db, """
        SELECT array_agg(amount_amd ORDER BY observed_at)
        FROM listing_prices p JOIN listings l USING (listing_id)
        WHERE l.external_id = '90000001'
    """)
    assert history == [Decimal("450000.00"), Decimal("480000.00")]
    assert scalar(db, "SELECT count(*) FROM listing_prices") == 4

    run_import(db, csv_path=later, monkeypatch=monkeypatch)
    assert scalar(db, "SELECT count(*) FROM listing_prices") == 4


# ---------------------------------------------------------------- the guards
def seed_one_listing(db):
    with psycopg.connect(**db, autocommit=True) as conn:
        conn.execute("INSERT INTO locations (district_id, address) VALUES (6, 'test street')")
        conn.execute("INSERT INTO properties (property_type_id, location_id, rooms, area_sqm, floor, total_floors)"
                     " VALUES (1, 1, 2, 70, 3, 9)")
        conn.execute("""
            INSERT INTO listings (source_id, property_id, external_id, listing_url, transaction_type,
                                  rental_period, status, first_seen_at, last_seen_at)
            SELECT source_id, 1, 'seed-1', 'https://example.test/seed-1', 'rent', 'monthly', 'active',
                   '2026-12-05', '2026-12-05' FROM sources WHERE name = 'List.am'
            RETURNING listing_id
        """)
        return conn.execute("SELECT listing_id FROM listings").fetchone()[0]


def add_price(db, listing_id, amount, observed_at):
    with psycopg.connect(**db, autocommit=True) as conn:
        conn.execute("""
            INSERT INTO listing_prices (listing_id, price_status, amount, currency_code, amount_amd,
                                        exchange_rate, exchange_rate_date, observed_at)
            VALUES (%s, 'specified', %s, 'AMD', %s, 1, '2026-12-04', %s)
        """, (listing_id, amount, amount, observed_at))



def test_different_observation_dates_are_preserved(db):
    listing_id = seed_one_listing(db)

    add_price(db, listing_id, 450000, "2026-12-05 08:00+00")
    add_price(db, listing_id, 450000, "2026-12-06 08:00+00")
    add_price(db, listing_id, 480000, "2026-12-07 08:00+00")
    add_price(db, listing_id, 420000, "2026-12-01 08:00+00")

    assert scalar(db, "SELECT count(*) FROM listing_prices") == 4

    with pytest.raises(psycopg.errors.UniqueViolation):
        add_price(db, listing_id, 450000, "2026-12-05 08:00+00")


def test_an_implausible_monthly_rent_valuation_is_rejected(db):
    def insert(transaction_type, rental_period, amount):
        with psycopg.connect(**db, autocommit=True) as conn:
            conn.execute("""
                INSERT INTO valuation_results (district_id, latitude, longitude, transaction_type,
                                               rental_period, estimated_price_amd, model_version, input_features)
                VALUES (6, 40.18, 44.51, %s, %s, %s, 'test', '{}'::jsonb)
            """, (transaction_type, rental_period, amount))

    insert("rent", "monthly", 450_000)        # ordinary
    insert("sale", "not_applicable", 95_000_000)  # a sale price is a different scale
    with pytest.raises(psycopg.errors.CheckViolation):
        insert("rent", "monthly", 900)
    with pytest.raises(psycopg.errors.CheckViolation):
        insert("rent", "monthly", 50_000_000)


# ---------------------------------------------------------------- migration

def test_migration_preserves_real_price_history(db):
    listing_id = seed_one_listing(db)

    for amount, day in [
        (450000, 5), (450000, 6), (450000, 7),
        (480000, 8), (480000, 9), (450000, 10)
    ]:
        add_price(db, listing_id, amount,
                  f"2026-12-{day:02d} 08:00+00")

    for _ in range(2):
        with psycopg.connect(**db, autocommit=True) as conn:
            conn.execute(MIGRATION.read_text())

        assert scalar(db, "SELECT count(*) FROM listing_prices") == 6
        assert scalar(db, "SELECT count(*) FROM listing_prices_removed_duplicates") == 0


def test_the_migration_leaves_listings_and_areas_alone(db, monkeypatch):
    run_import(db, monkeypatch=monkeypatch)
    before = (scalar(db, "SELECT count(*) FROM listings"),
              scalar(db, "SELECT count(*) FROM properties"),
              scalar(db, "SELECT count(area_sqm) FROM properties"),
              scalar(db, "SELECT count(*) FROM listing_photos"))

    with psycopg.connect(**db, autocommit=True) as conn:
        conn.execute(MIGRATION.read_text())

    assert (scalar(db, "SELECT count(*) FROM listings"),
            scalar(db, "SELECT count(*) FROM properties"),
            scalar(db, "SELECT count(area_sqm) FROM properties"),
            scalar(db, "SELECT count(*) FROM listing_photos")) == before

def write_history_sample(tmp_path, amount, observed_at):
    import csv
    with FIXTURE.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    rows[0]["price_amount"] = str(amount)
    rows[0]["price_amount_original"] = str(amount)
    rows[0]["scraped_at"] = observed_at
    path = tmp_path / "history_sample.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path

def test_import_preserves_same_price_on_new_date(db, monkeypatch, tmp_path):
    run_import(db, monkeypatch=monkeypatch)
    path = write_history_sample(tmp_path, 450000, "2026-12-12T08:00:00+00:00")
    run_import(db, csv_path=path, monkeypatch=monkeypatch)
    assert scalar(db, "SELECT count(*) FROM listing_prices") == 4
    run_import(db, csv_path=path, monkeypatch=monkeypatch)
    assert scalar(db, "SELECT count(*) FROM listing_prices") == 4

@pytest.mark.parametrize("missing_date", [False, True])
def test_import_rejects_conflicting_history(db, monkeypatch, tmp_path, missing_date):
    import csv
    run_import(db, monkeypatch=monkeypatch)
    with FIXTURE.open(encoding="utf-8-sig") as f:
        original = next(csv.DictReader(f))
    date = "" if missing_date else original["scraped_at"]
    path = write_history_sample(tmp_path, 480000, date)
    with pytest.raises(ValueError, match="Conflicting price observation|Missing collection date"):
        run_import(db, csv_path=path, monkeypatch=monkeypatch)
    assert scalar(db, "SELECT count(*) FROM listing_prices") == 3
    assert scalar(db, "SELECT count(*) FROM listing_prices WHERE amount_amd = 480000") == 0
