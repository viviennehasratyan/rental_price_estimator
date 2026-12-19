"""Runs one scraping job from start to finish (the orchestration layer).

Order of work:
  1. Access gate: refuse sources without documented approval.
  2. No-overwrite check and run lock.
  3. Discover listing URLs through bounded pagination.
  4. Fetch and parse each listing once.
  5. Always write the four handoff files, even when the run stopped early.
  6. Validate the files and write the run summary.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import unquote, urljoin
from zoneinfo import ZoneInfo

from scraper import __version__
from scraper.base import BaseScraper
from scraper.config import PROJECT_ROOT, Settings
from scraper.exporters import write_errors_csv, write_listings_csv, write_listings_jsonl, write_text
from scraper.http_client import AccessRestrictedError, FetchFailedError, Fetcher
from scraper.models import PRICE_STATUSES, ErrorRecord, ListingRecord
from scraper.output_files import OutputFiles, RunLock, RunLockedError
from scraper.parsing import redact_contacts
from scraper.summary import ACCESS_STOP_REASONS, RunStats, SummaryInput, render_run_summary
from scraper.validation import CheckResult, validate_outputs

logger = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_ERROR = 1  # unexpected program error or failed validation
EXIT_OUTPUT_EXISTS = 2
EXIT_LOCKED = 3
EXIT_ACCESS_NOT_APPROVED = 4
EXIT_STOPPED_EARLY = 5  # site restriction or too many failures


@dataclass
class RunResult:
    exit_code: int
    message: str
    stats: RunStats | None = None
    files: OutputFiles | None = None
    checks: list[CheckResult] = field(default_factory=list)


class _TooManyFailures(Exception):
    pass


def scraper_version() -> str:
    """Package version plus the git commit, so every output can be traced to its code."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "."],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return f"{__version__} (not a git checkout)"
    return f"{__version__} (git {commit}{', uncommitted changes' if dirty else ''})"


def run_scraper(
    scraper: BaseScraper,
    settings: Settings,
    limit: int | None = None,
    max_pages: int | None = None,
    fetcher: Fetcher | None = None,
    now_fn: Callable[[], datetime] | None = None,
) -> RunResult:
    tz = ZoneInfo(settings.timezone)
    clock = now_fn or (lambda: datetime.now(tz))
    started = clock()
    files = OutputFiles.for_run(settings.output_dir, scraper.name, started.date().isoformat())

    # Access gate, before any request: no approval, or a one-time permission already used.
    refusal = scraper.access_refusal(settings.output_dir)
    if refusal is not None:
        logger.error(refusal)
        return RunResult(EXIT_ACCESS_NOT_APPROVED, refusal)

    existing = files.existing()
    if existing:
        message = (
            "Output files for this source and date already exist; refusing to overwrite: "
            + ", ".join(path.name for path in existing)
        )
        logger.error(message)
        return RunResult(EXIT_OUTPUT_EXISTS, message)

    try:
        with RunLock(files.lock):
            job = _Job(scraper, settings, fetcher or scraper.create_fetcher(), clock, started,
                       limit or settings.default_limit, max_pages or settings.max_pages)
            return job.execute(files)
    except RunLockedError as exc:
        logger.error(str(exc))
        return RunResult(EXIT_LOCKED, str(exc))


class _Job:
    def __init__(
        self,
        scraper: BaseScraper,
        settings: Settings,
        fetcher: Fetcher,
        clock: Callable[[], datetime],
        started: datetime,
        limit: int,
        max_pages: int,
    ) -> None:
        self.scraper = scraper
        self.settings = settings
        self.fetcher = fetcher
        self.clock = clock
        self.stats = RunStats(started_at=started, limit=limit, max_pages=max_pages)
        self.records: list[ListingRecord] = []
        self.errors: list[ErrorRecord] = []
        self.stage = "discovery"
        self.consecutive_failures = 0

    # ---------------------------------------------------------------- helpers
    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def error(self, stage: str, url: str | None, error_type: str, message: str, http_status: int | None = None) -> None:
        self.errors.append(
            ErrorRecord(
                source=self.scraper.source_id, listing_url=url, attempted_at=self.now_iso(), stage=stage,
                error_type=error_type, error_message=message, http_status=http_status,
            )
        )

    def check_robots(self, url: str) -> None:
        self.stage = "robots"
        if not self.fetcher.is_allowed(url):
            raise AccessRestrictedError("robots_disallowed", url, detail="robots.txt disallows this URL")

    # --------------------------------------------------------------- the run
    def execute(self, files: OutputFiles) -> RunResult:
        logger.info("Run started: source=%s limit=%d max_pages=%d", self.scraper.name, self.stats.limit, self.stats.max_pages)
        try:
            for url in self.discover():
                self.process(url)
        except AccessRestrictedError as exc:
            self.stats.stop_reason = exc.reason
            self.stats.stop_detail = str(exc)
            self.error(self.stage, exc.url, exc.reason.upper(), str(exc), exc.http_status)
            logger.error("Run stopped by the website: %s", exc)
        except _TooManyFailures as exc:
            self.stats.stop_reason = "too_many_failures"
            self.stats.stop_detail = str(exc)
            logger.error("Run stopped: %s", exc)
        except Exception as exc:  # noqa: BLE001 - any bug must still produce the handoff files
            logger.exception("Unexpected error")
            self.stats.stop_reason = "fatal_error"
            self.stats.stop_detail = f"{type(exc).__name__}: {exc}"
            self.error(self.stage, None, "FATAL_ERROR", self.stats.stop_detail)
        self.stats.finished_at = self.clock()

        write_listings_csv(files.listings_csv, self.records)
        write_listings_jsonl(files.listings_jsonl, self.records)
        write_errors_csv(files.errors_csv, self.errors)
        checks = validate_outputs(files)
        summary = SummaryInput(
            source_name=self.scraper.name, source_id=self.scraper.source_id,
            access_reference=self.scraper.access_reference, version=scraper_version(),
            settings=self.settings, stats=self.stats, records=self.records, errors=self.errors,
            files=files, checks=checks,
        )
        write_text(files.run_summary, render_run_summary(summary))

        reason = self.stats.stop_reason
        if reason in ACCESS_STOP_REASONS or reason == "too_many_failures":
            exit_code = EXIT_STOPPED_EARLY
        elif reason == "fatal_error" or not all(check.passed for check in checks):
            exit_code = EXIT_ERROR
        else:
            exit_code = EXIT_OK
        message = (
            f"Run finished ({reason}): {len(self.records)} listing rows, {len(self.errors)} error rows, "
            f"files in {files.directory}"
        )
        logger.info(message)
        return RunResult(exit_code, message, self.stats, files, checks)

    def discover(self) -> list[str]:
        """Collect up to `limit` unique listing URLs, visiting at most `max_pages` search pages."""
        found: dict[str, None] = {}  # dict keeps insertion order and ignores repeats
        limit, max_pages = self.stats.limit, self.stats.max_pages
        try:
            for start_url in self.scraper.start_urls():
                page_url: str | None = start_url
                visited: set[str] = set()
                while page_url and len(found) < limit:
                    if self.stats.search_pages_retrieved >= max_pages:
                        self.stats.stop_reason = "max_pages_reached"
                        return list(found)
                    self.check_robots(page_url)
                    self.stage = "discovery"
                    visited.add(page_url)
                    try:
                        page = self.fetcher.fetch(page_url)
                    except FetchFailedError as exc:
                        self.error("discovery", page_url, exc.error_type, exc.message, exc.http_status)
                        break
                    self.stats.search_pages_retrieved += 1
                    try:
                        links = self.scraper.extract_listing_urls(page)
                        next_url = self.scraper.next_page_url(page)
                    except NotImplementedError:
                        raise  # the adapter is unfinished: stop the run
                    except Exception as exc:  # noqa: BLE001 - layout change on the site
                        self.error("discovery", page_url, "PARSE_EXCEPTION", f"{type(exc).__name__}: {exc}")
                        break
                    for link in links:
                        absolute = urljoin(page.final_url, link)
                        if absolute in found:
                            self.stats.duplicate_links_skipped += 1
                            continue
                        found[absolute] = None
                        if len(found) >= limit:
                            break
                    page_url = urljoin(page.final_url, next_url) if next_url else None
                    if page_url in visited:
                        self.error("discovery", page_url, "PAGINATION_LOOP", "Next-page link points to a page already visited")
                        page_url = None
                if len(found) >= limit:
                    break
            if len(found) >= limit:
                self.stats.stop_reason = "limit_reached"
            return list(found)
        finally:
            self.stats.listing_urls_discovered = len(found)

    def process(self, url: str) -> None:
        """Fetch and parse one listing page. Failures become `failed` rows plus error rows."""
        record = ListingRecord(
            source=self.scraper.source_id, listing_url=url, scraped_at=self.now_iso(),
            external_id=self.scraper.external_id_from_url(url),
        )
        self.stats.listings_attempted += 1
        try:
            self.check_robots(url)
            self.stage = "fetch"
            page = self.fetcher.fetch(url)
        except AccessRestrictedError:
            self.records.append(record)
            raise
        except FetchFailedError as exc:
            self.records.append(record)
            self.stats.retrieval_failures += 1
            self.error("fetch", url, exc.error_type, exc.message, exc.http_status)
            self.consecutive_failures += 1
            if self.consecutive_failures >= self.settings.max_consecutive_failures:
                raise _TooManyFailures(f"{self.consecutive_failures} listing pages failed in a row") from exc
            return
        self.consecutive_failures = 0
        self.stats.listing_pages_retrieved += 1
        record.scraped_at = self.now_iso()
        # Compare decoded URLs: percent-encoding differences are not a real redirect.
        if unquote(page.final_url) != unquote(url):
            record.final_url = page.final_url

        self.stage = "parse"
        try:
            self.scraper.parse_listing(page, record)
        except NotImplementedError:
            raise
        except Exception as exc:  # noqa: BLE001 - one broken page must not stop the run
            logger.exception("Parser failed for %s", url)
            self.stats.parsing_failures += 1
            self.error("parse", url, "PARSE_EXCEPTION", f"{type(exc).__name__}: {exc}")
            self.records.append(
                ListingRecord(
                    source=self.scraper.source_id, listing_url=url, scraped_at=record.scraped_at,
                    external_id=self.scraper.external_id_from_url(url), final_url=record.final_url,
                )
            )
            return
        self._finish_record(record)
        self.records.append(record)

    def _finish_record(self, record: ListingRecord) -> None:
        record.source = self.scraper.source_id  # adapters may not change identity fields
        if self.settings.redact_contacts:
            for field_name in ("title", "description"):
                text = getattr(record, field_name)
                if not text:
                    continue
                redacted, phones, emails = redact_contacts(text)
                if phones or emails:
                    setattr(record, field_name, redacted)
                    record.note(f"{field_name}: replaced {phones} phone number(s) and {emails} email address(es)")
        if not record.external_id:
            record.warn("external_id: not found on the page or in the URL")
            self.error("parse", record.listing_url, "MISSING_REQUIRED_FIELD", "external_id not found")
        if record.price_status is not None and record.price_status not in PRICE_STATUSES:
            record.warn(f"price_status: adapter produced an invalid value {record.price_status!r}")
            record.source_specific["price_status_invalid"] = record.price_status
            record.price_status = None
        if record.has_problems:
            record.retrieval_status = "partial"
            self.stats.records_partial += 1
        else:
            record.retrieval_status = "success"
            self.stats.records_success += 1
