"""Handoff files: structure, encoding, quoting, validation, lock."""

from __future__ import annotations

import codecs
import csv
import json

import pytest

from scraper.exporters import write_errors_csv, write_listings_csv, write_listings_jsonl
from scraper.models import CSV_COLUMNS, ImageRef, ListingRecord, split_multi
from scraper.output_files import OutputFiles, RunLock, RunLockedError
from scraper.validation import validate_outputs

TRICKY_DESCRIPTION = 'Բնակարան, "եվրովերանորոգված"\nՆոր տող; 3/9 հարկ'


def sample_records() -> list[ListingRecord]:
    full = ListingRecord(
        source="demo.invalid", external_id="1", listing_url="https://demo.invalid/listing/1",
        scraped_at="2026-12-03T10:30:00+04:00", retrieval_status="success",
        description=TRICKY_DESCRIPTION, amenities=["Վերելակ", "A|B"], price_status="specified",
        price_amount=1420, currency="USD", is_new_build=False,
        images=[ImageRef("https://demo.invalid/1.jpg", 1, True), ImageRef("https://demo.invalid/2.jpg", 2)],
    )
    failed = ListingRecord(
        source="demo.invalid", external_id=None, listing_url="https://demo.invalid/listing/2",
        scraped_at="2026-12-03T10:30:05+04:00", retrieval_status="failed",
    )
    partial = ListingRecord(
        source="demo.invalid", external_id="3", listing_url="https://demo.invalid/listing/3",
        scraped_at="2026-12-03T10:30:10+04:00", retrieval_status="partial",
        parse_warnings=list(PARTIAL_WARNINGS),
    )
    return [full, failed, partial]


# A real problem, one containing the delimiter and a backslash, and a redaction note.
PARTIAL_WARNINGS = (
    "rooms: unexpected format '4+'",
    "floor: unexpected format 'Նկուղ|5 \\ ա'",
    "note: description: replaced 1 phone number(s) and 0 email address(es)",
)


@pytest.fixture
def files(tmp_path) -> OutputFiles:
    files = OutputFiles.for_run(tmp_path, "demo", "2026-12-03")
    write_listings_csv(files.listings_csv, sample_records())
    write_listings_jsonl(files.listings_jsonl, sample_records())
    write_errors_csv(files.errors_csv, [])
    return files


def test_file_names_follow_the_guideline(tmp_path):
    files = OutputFiles.for_run(tmp_path, "myrealty", "2026-12-03")
    assert [p.name for p in files.handoff_files()] == [
        "listings_myrealty_2026-12-03.csv",
        "listings_myrealty_2026-12-03.jsonl",
        "errors_myrealty_2026-12-03.csv",
        "run_summary_myrealty_2026-12-03.md",
    ]


def test_valid_files_pass_every_check(files):
    checks = validate_outputs(files)
    assert all(c.passed for c in checks), [c for c in checks if not c.passed]


def test_csv_round_trip_keeps_armenian_quotes_newlines_and_lists(files):
    raw = files.listings_csv.read_bytes()
    assert raw.startswith(codecs.BOM_UTF8)
    rows = list(csv.DictReader(files.listings_csv.open(encoding="utf-8-sig", newline="")))
    assert len(rows) == 3  # one row per listing even with a multi-line description
    assert list(rows[0]) == CSV_COLUMNS
    assert rows[0]["description"] == TRICKY_DESCRIPTION
    assert split_multi(rows[0]["amenities"]) == ["Վերելակ", "A|B"]
    assert rows[0]["image_positions"] == "1|2"
    assert rows[0]["primary_image_url"] == "https://demo.invalid/1.jpg"
    assert rows[0]["is_new_build"] == "false"
    assert rows[1]["retrieval_status"] == "failed" and rows[1]["external_id"] == ""


def test_jsonl_is_nested_and_keeps_types(files):
    first = json.loads(files.listings_jsonl.read_text(encoding="utf-8").splitlines()[0])
    assert first["price"] == {"status": "specified", "amount": 1420, "currency": "USD", "original_text": None}
    assert first["property"]["is_new_build"] is False
    assert first["images"][0] == {"image_url": "https://demo.invalid/1.jpg", "position": 1, "is_primary": True}


def test_pandas_reads_the_csv_without_bom_problems(files):
    pd = pytest.importorskip("pandas")
    frame = pd.read_csv(files.listings_csv, dtype=str)
    assert list(frame.columns) == CSV_COLUMNS
    assert frame.loc[0, "description"] == TRICKY_DESCRIPTION


def test_validation_detects_broken_csv_row(files):
    with files.listings_csv.open("a", encoding="utf-8") as handle:
        handle.write("only,three,fields\n")
    failed = {c.name for c in validate_outputs(files) if not c.passed}
    assert "Every CSV row has 36 fields" in failed
    assert "CSV row count equals JSONL line count" in failed


def test_csv_header_ends_with_parse_warnings(files):
    assert len(CSV_COLUMNS) == 36
    assert CSV_COLUMNS[-1] == "parse_warnings"
    assert CSV_COLUMNS[:-1][-1] == "primary_image_url"  # existing columns keep their positions
    header = next(csv.reader(files.listings_csv.open(encoding="utf-8-sig", newline="")))
    assert header == CSV_COLUMNS


def test_partial_record_warnings_are_in_csv_and_jsonl(files):
    rows = list(csv.DictReader(files.listings_csv.open(encoding="utf-8-sig", newline="")))
    objects = [json.loads(line) for line in files.listings_jsonl.read_text(encoding="utf-8").splitlines()]
    partial_row, partial_obj = rows[2], objects[2]
    assert partial_row["retrieval_status"] == "partial"
    # Same warnings in both files, in the same order; "|" and "\" survive the escaping.
    assert split_multi(partial_row["parse_warnings"]) == list(PARTIAL_WARNINGS)
    assert partial_obj["parse_warnings"] == list(PARTIAL_WARNINGS)
    assert "Նկուղ\\|5 \\\\ ա" in partial_row["parse_warnings"]
    # No warnings: empty cell, not "[]" or "None".
    assert rows[0]["parse_warnings"] == "" and rows[1]["parse_warnings"] == ""


def test_validation_detects_csv_warnings_that_differ_from_jsonl(files):
    text = files.listings_csv.read_text(encoding="utf-8-sig")
    files.listings_csv.write_text(text.replace("rooms: unexpected format", "rooms: changed"), encoding="utf-8-sig")
    failed = {c.name: c.detail for c in validate_outputs(files) if not c.passed}
    assert failed == {"CSV parse_warnings match the JSONL": "different warnings on CSV line 4"}


def test_validation_detects_invalid_jsonl(files):
    with files.listings_jsonl.open("a", encoding="utf-8") as handle:
        handle.write("{not json}\n")
    failed = {c.name for c in validate_outputs(files) if not c.passed}
    assert "JSONL has one valid JSON object per line with the expected keys" in failed


def test_lock_prevents_overlapping_runs(tmp_path):
    lock_path = tmp_path / "demo" / ".lock"
    with RunLock(lock_path):
        with pytest.raises(RunLockedError):
            with RunLock(lock_path):
                pass
    assert not lock_path.exists()
