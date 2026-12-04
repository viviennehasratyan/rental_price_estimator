"""Run statistics and the Markdown run summary (guideline section 9)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from scraper.config import Settings
from scraper.models import CSV_COLUMNS, MULTI_VALUE_COLUMNS, ErrorRecord, ListingRecord
from scraper.output_files import OutputFiles
from scraper.validation import CheckResult

STOP_REASONS: dict[str, str] = {
    "completed": "All discovered listings were processed and pagination ended.",
    "limit_reached": "Stopped after reaching the --limit listing count.",
    "max_pages_reached": "Stopped after reaching the --max-pages search-page cap.",
    "blocked_403": "The site returned HTTP 403 (access blocked). Run stopped; escalate to the team (guideline section 2).",
    "rate_limited_429": "The site returned HTTP 429 (rate limit). Run stopped; it is not retried automatically.",
    "captcha_detected": "A CAPTCHA or bot-challenge page appeared. Run stopped; it must not be bypassed.",
    "login_required": "The site asked for a login. Run stopped; the scraper never logs in.",
    "robots_disallowed": "robots.txt disallows a URL the scraper needed. Run stopped.",
    "robots_unavailable": "robots.txt could not be read, so all paths are treated as disallowed. Run stopped.",
    "too_many_failures": "Too many listing pages failed in a row. Run stopped to avoid useless load.",
    "fatal_error": "Unexpected program error. See the errors file and the developer log.",
}

ACCESS_STOP_REASONS = frozenset(
    {"blocked_403", "rate_limited_429", "captcha_detected", "login_required", "robots_disallowed", "robots_unavailable"}
)


@dataclass
class RunStats:
    started_at: datetime
    limit: int
    max_pages: int
    finished_at: datetime | None = None
    search_pages_retrieved: int = 0
    listing_urls_discovered: int = 0
    duplicate_links_skipped: int = 0
    listings_attempted: int = 0
    listing_pages_retrieved: int = 0
    records_success: int = 0
    records_partial: int = 0
    retrieval_failures: int = 0
    parsing_failures: int = 0
    stop_reason: str = "completed"
    stop_detail: str = ""


@dataclass
class SummaryInput:
    source_name: str
    source_id: str
    access_reference: str
    version: str
    settings: Settings
    stats: RunStats
    records: list[ListingRecord]
    errors: list[ErrorRecord]
    files: OutputFiles
    checks: list[CheckResult] = field(default_factory=list)


def _field_coverage(records: list[ListingRecord]) -> list[tuple[str, int]]:
    extracted = [r for r in records if r.retrieval_status in {"success", "partial"}]
    rows = [r.to_csv_row() for r in extracted]
    # parse_warnings describes the extraction; it is not a listing field, so it has no coverage.
    return [
        (column, sum(1 for row in rows if row[column] != ""))
        for column in CSV_COLUMNS
        if column != "parse_warnings"
    ]


def render_run_summary(data: SummaryInput) -> str:
    s = data.stats
    finished = s.finished_at or s.started_at
    duration = (finished - s.started_at).total_seconds()
    extracted = s.records_success + s.records_partial
    not_attempted = s.listing_urls_discovered - s.listings_attempted
    coverage = _field_coverage(data.records)
    never = [col for col, n in coverage if n == 0]
    sometimes = [f"{col} ({n}/{extracted})" for col, n in coverage if 0 < n < extracted]
    warnings = [
        f"{r.external_id or r.listing_url}: {w}" for r in data.records for w in r.parse_warnings if not w.startswith("note:")
    ]
    notes = [f"{r.external_id or r.listing_url}: {w[6:]}" for r in data.records for w in r.parse_warnings if w.startswith("note:")]
    cfg = data.settings

    lines: list[str] = [
        f"# Run summary: {data.source_name}, {s.started_at.date().isoformat()}",
        "",
        "## Run",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Source website | {data.source_id} |",
        f"| Run started | {s.started_at.isoformat(timespec='seconds')} ({cfg.timezone}) |",
        f"| Run finished | {finished.isoformat(timespec='seconds')} ({cfg.timezone}) |",
        f"| Duration | {duration:.0f} s |",
        f"| Scraper version | {data.version} |",
        f"| Limits | limit={s.limit} listings, max_pages={s.max_pages} search pages |",
        f"| Request settings | delay {cfg.request_delay_seconds:g} s + up to {cfg.request_jitter_seconds:g} s jitter, "
        f"timeout {cfg.request_timeout_seconds:g} s, retries {cfg.max_retries} (server errors and timeouts only) |",
        f"| Access approval | {data.access_reference} |",
        "",
        "## Outcome",
        "",
        f"Stop reason: `{s.stop_reason}`. {STOP_REASONS.get(s.stop_reason, '')}",
    ]
    if s.stop_detail:
        lines.append(f"Detail: {s.stop_detail}")
    lines += [
        "",
        "## Counts",
        "",
        "| Measure | Count |",
        "|---|---|",
        f"| Search pages retrieved | {s.search_pages_retrieved} |",
        f"| Listing URLs discovered | {s.listing_urls_discovered} |",
        f"| Repeated links skipped (each URL is fetched once per run) | {s.duplicate_links_skipped} |",
        f"| Listing pages successfully retrieved | {s.listing_pages_retrieved} |",
        f"| Records successfully extracted | {extracted} ({s.records_success} success, {s.records_partial} partial) |",
        f"| Retrieval failures | {s.retrieval_failures} |",
        f"| Parsing failures | {s.parsing_failures} |",
        f"| Discovered but not attempted (run stopped early) | {max(not_attempted, 0)} |",
        "",
        "## Fields that could not be extracted reliably",
        "",
        f"Based on {extracted} extracted records.",
        "",
        f"- Never available in this run: {', '.join(never) if never else 'none'}",
        f"- Available for only some records: {', '.join(sometimes) if sometimes else 'none'}",
        f"- Parse warnings ({len(warnings)}): " + ("; ".join(warnings) if warnings else "none"),
        f"- Intentional changes ({len(notes)}): " + ("; ".join(notes) if notes else "none"),
        "",
        "## Access restrictions and issues",
        "",
    ]
    issues = [
        f"- `{e.stage}` / `{e.error_type}`: {e.error_message}" + (f" ({e.listing_url})" if e.listing_url else "")
        for e in data.errors
    ]
    lines += issues or ["- none"]
    lines += [
        "",
        "## Structural validation",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    lines += [f"| {c.name} | {'pass' if c.passed else 'FAIL'} | {c.detail} |" for c in data.checks]
    lines += [
        "",
        "## Output files",
        "",
        f"- `{data.files.listings_csv.name}` ({len(data.records)} rows)",
        f"- `{data.files.listings_jsonl.name}` ({len(data.records)} lines)",
        f"- `{data.files.errors_csv.name}` ({len(data.errors)} rows)",
        f"- `{data.files.run_summary.name}` (this file)",
        "",
        "## Data dictionary notes",
        "",
        "- Multi-value CSV columns ("
        + ", ".join(f"`{name}`" for name in MULTI_VALUE_COLUMNS)
        + ") separate values with `|`. "
        "A literal `|` inside a value is written as `\\|` and a literal backslash as `\\\\`. An empty cell means no values.",
        "- CSV files are UTF-8 with a byte-order mark, so Excel shows Armenian correctly; pandas reads them with default settings.",
        "- Timestamps are ISO 8601 with a UTC offset.",
        "- `retrieval_status`: `success` (all fields read as expected), `partial` (see `parse_warnings` in the CSV "
        "or JSONL), `failed` (page could not be retrieved or parsed; see the errors file).",
        "- Phone numbers and email addresses inside titles and descriptions are replaced with `[PHONE]` and `[EMAIL]`; "
        "each replacement is recorded in `parse_warnings` (CSV and JSONL) as a `note:` entry, which does not make "
        "the record partial.",
        "- Values are kept as displayed by the source; nothing is translated, converted or normalized.",
        "",
    ]
    return "\n".join(lines)
