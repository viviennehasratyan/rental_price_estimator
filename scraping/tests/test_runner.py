"""End-to-end runs with the offline demo site and with simulated website behaviour."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from main import main
from scraper.adapters.demo import DEMO_SITE_DIR, DemoScraper, LocalSiteFetcher
from scraper.adapters.myrealty import MyRealtyScraper
from scraper.http_client import AccessRestrictedError, FetchFailedError
from scraper.runner import (
    EXIT_ACCESS_NOT_APPROVED,
    EXIT_LOCKED,
    EXIT_OK,
    EXIT_OUTPUT_EXISTS,
    EXIT_STOPPED_EARLY,
    run_scraper,
)


def rows_by_id(path: Path) -> dict[str, dict[str, str]]:
    rows = csv.DictReader(path.open(encoding="utf-8-sig", newline=""))
    return {row["listing_url"].rsplit("/", 1)[-1]: row for row in rows}


def jsonl_by_id(path: Path) -> dict[str, dict]:
    objects = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return {obj["listing_url"].rsplit("/", 1)[-1]: obj for obj in objects}


class ScriptedFetcher(LocalSiteFetcher):
    """Demo pages, plus a block or failure on chosen URLs."""

    def __init__(self, block: dict[str, str] | None = None, fail_listings: bool = False, disallow: bool = False):
        super().__init__(DEMO_SITE_DIR)
        self.block = block or {}
        self.fail_listings = fail_listings
        self.disallow = disallow

    def is_allowed(self, url):
        return not self.disallow and super().is_allowed(url)

    def fetch(self, url):
        for fragment, reason in self.block.items():
            if url.endswith(fragment):
                raise AccessRestrictedError(reason, url, 403)
        if self.fail_listings and "/listing/" in url:
            raise FetchFailedError(url, "TIMEOUT", "No response", None)
        return super().fetch(url)


# --------------------------------------------------------------- normal runs
def test_demo_run_produces_four_valid_files(settings, clock):
    result = run_scraper(DemoScraper(settings), settings, now_fn=clock)

    assert result.exit_code == EXIT_OK
    assert result.stats.stop_reason == "completed"
    assert all(path.exists() for path in result.files.handoff_files())
    assert all(check.passed for check in result.checks)

    rows = rows_by_id(result.files.listings_csv)
    statuses = {listing_id: row["retrieval_status"] for listing_id, row in rows.items()}
    assert statuses == {"1001": "success", "1002": "success", "1003": "partial", "1004": "failed", "1005": "success"}
    assert result.stats.duplicate_links_skipped == 1  # 1002 appears on both search pages

    full = rows["1001"]
    assert (full["price_amount"], full["currency"], full["price_original_text"]) == ("700", "USD", "$700 Ամսական")
    assert (full["floor"], full["total_floors"], full["area_value"], full["area_unit"]) == ("5", "9", "70", "ք.մ.")
    assert full["scraped_at"] == "2026-12-03T10:30:00+04:00"
    assert rows["1002"]["price_status"] == "by_agreement" and rows["1002"]["price_amount"] == ""
    assert (rows["1005"]["currency"], rows["1005"]["price_amount"], rows["1005"]["rental_period"]) == ("AMD", "35000", "Օրական")


def test_demo_run_never_guesses_and_keeps_originals(settings, clock):
    result = run_scraper(DemoScraper(settings), settings, now_fn=clock)
    records = jsonl_by_id(result.files.listings_jsonl)

    odd = records["1003"]
    assert odd["property"]["rooms"] is None and odd["property"]["floor"] is None
    assert odd["source_specific"] == {"currency_raw": "$", "rooms_text": "4+", "area_text": "41,5", "floor_text": "Նկուղ/5"}
    assert len(odd["parse_warnings"]) == 3

    assert records["1002"]["amenities"] is None  # no amenities section on the page
    assert records["1005"]["amenities"] == []  # section present but empty
    assert records["1001"]["source_specific"]["ceiling"] == "Առաստաղի բարձրություն 3 մ"


def test_contact_details_are_redacted_and_recorded(settings, clock):
    result = run_scraper(DemoScraper(settings), settings, now_fn=clock)
    record = jsonl_by_id(result.files.listings_jsonl)["1001"]
    assert "091" not in record["description"] and "@" not in record["description"]
    assert "[PHONE]" in record["description"] and "[EMAIL]" in record["description"]
    assert record["parse_warnings"] == ["note: description: replaced 1 phone number(s) and 1 email address(es)"]
    assert record["retrieval_status"] == "success"  # a redaction note does not make the record partial


def test_failed_listing_is_in_errors_file(settings, clock):
    result = run_scraper(DemoScraper(settings), settings, now_fn=clock)
    errors = list(csv.DictReader(result.files.errors_csv.open(encoding="utf-8-sig", newline="")))
    assert [(e["stage"], e["http_status"], e["error_type"]) for e in errors] == [("fetch", "404", "HTTP_404")]
    assert errors[0]["listing_url"].endswith("/listing/1004")


@pytest.mark.parametrize(
    ("limit", "max_pages", "reason", "rows"),
    [(2, None, "limit_reached", 2), (10, 1, "max_pages_reached", 3)],
)
def test_limits_bound_the_run(settings, clock, limit, max_pages, reason, rows):
    result = run_scraper(DemoScraper(settings), settings, limit=limit, max_pages=max_pages, now_fn=clock)
    assert result.exit_code == EXIT_OK
    assert result.stats.stop_reason == reason
    assert len(rows_by_id(result.files.listings_csv)) == rows


# ------------------------------------------------------------ safety rules
def test_second_run_same_day_never_overwrites(settings, clock):
    first = run_scraper(DemoScraper(settings), settings, now_fn=clock)
    before = first.files.listings_csv.read_bytes()
    second = run_scraper(DemoScraper(settings), settings, limit=1, now_fn=clock)
    assert second.exit_code == EXIT_OUTPUT_EXISTS
    assert first.files.listings_csv.read_bytes() == before


def test_active_lock_blocks_a_second_run(settings, clock):
    lock = settings.output_dir / "demo" / ".lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("pid=1")
    assert run_scraper(DemoScraper(settings), settings, now_fn=clock).exit_code == EXIT_LOCKED


def test_unapproved_source_sends_no_request(settings, clock, monkeypatch):
    def forbidden(self):
        raise AssertionError("no fetcher may be created for an unapproved source")

    monkeypatch.setattr(MyRealtyScraper, "create_fetcher", forbidden)
    result = run_scraper(MyRealtyScraper(settings), settings, now_fn=clock)
    assert result.exit_code == EXIT_ACCESS_NOT_APPROVED
    assert not (settings.output_dir / "myrealty").exists()


def test_block_mid_run_stops_and_still_writes_files(settings, clock):
    fetcher = ScriptedFetcher(block={"/listing/1002": "blocked_403"})
    result = run_scraper(DemoScraper(settings), settings, fetcher=fetcher, now_fn=clock)

    assert result.exit_code == EXIT_STOPPED_EARLY
    assert result.stats.stop_reason == "blocked_403"
    rows = rows_by_id(result.files.listings_csv)
    assert {k: v["retrieval_status"] for k, v in rows.items()} == {"1001": "success", "1002": "failed"}
    errors = list(csv.DictReader(result.files.errors_csv.open(encoding="utf-8-sig", newline="")))
    assert errors[-1]["error_type"] == "BLOCKED_403"
    summary = result.files.run_summary.read_text(encoding="utf-8")
    assert "`blocked_403`" in summary and "| Discovered but not attempted (run stopped early) | 3 |" in summary


def test_robots_disallow_stops_before_any_page(settings, clock):
    result = run_scraper(DemoScraper(settings), settings, fetcher=ScriptedFetcher(disallow=True), now_fn=clock)
    assert result.exit_code == EXIT_STOPPED_EARLY
    assert result.stats.stop_reason == "robots_disallowed"
    assert result.stats.search_pages_retrieved == 0


def test_too_many_failures_in_a_row_stops_the_run(settings, clock):
    strict = replace(settings, max_consecutive_failures=2)
    result = run_scraper(DemoScraper(strict), strict, fetcher=ScriptedFetcher(fail_listings=True), now_fn=clock)
    assert result.exit_code == EXIT_STOPPED_EARLY
    assert result.stats.stop_reason == "too_many_failures"
    assert result.stats.retrieval_failures == 2


def test_parser_crash_on_one_page_does_not_stop_the_run(settings, clock):
    class BrokenOn1002(DemoScraper):
        def parse_listing(self, page, record):
            if page.requested_url.endswith("/1002"):
                raise KeyError("layout changed")
            super().parse_listing(page, record)

    result = run_scraper(BrokenOn1002(settings), settings, now_fn=clock)
    assert result.exit_code == EXIT_OK
    assert result.stats.parsing_failures == 1
    row = rows_by_id(result.files.listings_csv)["1002"]
    assert row["retrieval_status"] == "failed" and row["external_id"] == "1002"


# --------------------------------------------------------------------- CLI
def test_cli_access_gate_and_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    assert main(["--list-sources"]) == 0
    assert "NOT APPROVED" in capsys.readouterr().out
    assert main(["--source", "myrealty", "--limit", "10"]) == EXIT_ACCESS_NOT_APPROVED
