"""Safety-only placeholder for MyRealty.

The source has no documented approval for automated collection in this project.
This class exists so the runner's pre-request access gate can be tested. It is
not registered as an available scraper and contains no site-specific fetching
or parsing implementation.
"""
from __future__ import annotations

from scraper.base import BaseScraper
from scraper.http_client import FetchResult
from scraper.models import ListingRecord


class MyRealtyScraper(BaseScraper):
    name = "myrealty"
    source_id = "myrealty.am"
    access_approved = False
    access_reference = "No written permission or documented approval is recorded."

    def start_urls(self) -> list[str]:
        return []

    def extract_listing_urls(self, page: FetchResult) -> list[str]:
        return []

    def next_page_url(self, page: FetchResult) -> str | None:
        return None

    def parse_listing(self, page: FetchResult, record: ListingRecord) -> None:
        raise RuntimeError("MyRealty automated collection is not approved.")
