"""Command-line entry point for the rental listing scraper.

Examples:
    python main.py --list-sources
    python main.py --source demo --limit 3
    python main.py --source myrealty --limit 10

Exit codes (useful for cron):
    0  run finished normally
    1  unexpected error or failed structural validation
    2  output files for this source and date already exist (nothing overwritten)
    3  another run for this source is active (lock file present)
    4  source not approved for automated collection, or its one-time permission is already used (access gate)
    5  run stopped early: site restriction (403, 429, CAPTCHA, login) or too many failures
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from scraper.config import load_settings
from scraper.logging_setup import setup_logging
from scraper.registry import SCRAPERS
from scraper.runner import run_scraper


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect rental listings from approved websites (collection and extraction only)."
    )
    parser.add_argument("--source", choices=sorted(SCRAPERS), help="website adapter to run")
    parser.add_argument("--limit", type=positive_int, help="maximum number of listings (default: 10)")
    parser.add_argument("--max-pages", type=positive_int, help="maximum number of search pages (default: 5)")
    parser.add_argument("--list-sources", action="store_true", help="show adapters and their access status")
    parser.add_argument("--verbose", action="store_true", help="show debug messages in the terminal")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()

    if args.list_sources:
        for name, scraper_cls in sorted(SCRAPERS.items()):
            refusal = scraper_cls.access_refusal(settings.output_dir)
            status = "approved" if refusal is None else "NOT APPROVED"
            if refusal is not None and scraper_cls.access_approved:
                status += " (one-time permission already used)"
            print(f"{name:10} {scraper_cls.source_id:16} {status}")
            print(f"{'':10} {refusal or scraper_cls.access_reference}\n")
        return 0
    if not args.source:
        parser.error("--source is required (or use --list-sources)")

    scraper = SCRAPERS[args.source](settings)
    run_date = datetime.now(ZoneInfo(settings.timezone)).date().isoformat()
    log_path = setup_logging(settings.log_dir, scraper.name, run_date, verbose=args.verbose)

    # The runner logs its own result message, so it is not printed again here.
    result = run_scraper(scraper, settings, limit=args.limit, max_pages=args.max_pages)
    print(f"Exit code {result.exit_code}. Developer log: {log_path}")
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
