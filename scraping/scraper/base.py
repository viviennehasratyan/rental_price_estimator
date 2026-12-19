"""BaseScraper: the contract every website adapter must fulfil.

An adapter knows WHERE the data sits on its website (URLs, CSS selectors, page
layout). It knows nothing about files, error logs, limits or stop rules; the
runner handles those the same way for every website. Adding a new website means
writing one new subclass, without touching the rest of the project.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from scraper.config import Settings
from scraper.http_client import FetchResult, Fetcher, PoliteHttpClient
from scraper.models import ListingRecord


class BaseScraper(ABC):
    # Short slug used in file names: listings_<name>_<date>.csv
    name: ClassVar[str]
    # Value of the `source` column, e.g. "myrealty.am" (guideline section 4)
    source_id: ClassVar[str]
    # Access gate (guideline section 2). The runner refuses to start when False.
    access_approved: ClassVar[bool] = False
    # Where the approval comes from: ToS link, permission file, or why it is blocked.
    access_reference: ClassVar[str] = ""
    # One-time permission: the site allowed ONE automated collection, not recurring runs.
    # The runner then refuses a run when output from an earlier run of this source exists,
    # and always once one_time_collection_done_on is set (ISO date of the completed collection).
    # A new collection needs renewed written permission in docs/permissions/<name>.md first;
    # only then may these two fields be updated.
    one_time_permission: ClassVar[bool] = False
    one_time_collection_done_on: ClassVar[str | None] = None

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @classmethod
    def access_refusal(cls, output_root: Path) -> str | None:
        """Why this source may not be collected now, or None when a run is allowed.

        Checked before any request is sent. Works on the class, so --list-sources can use it too.
        """
        if not cls.access_approved:
            return f"Source '{cls.name}' is not approved for automated collection. {cls.access_reference}"
        if not cls.one_time_permission:
            return None
        renew = (
            f"Another automated collection needs renewed written permission from the site, stored in "
            f"docs/permissions/{cls.name}.md, before the adapter's one-time fields are updated."
        )
        if cls.one_time_collection_done_on:
            return (
                f"Source '{cls.name}' had ONE-TIME permission, and that collection was completed on "
                f"{cls.one_time_collection_done_on}. {renew}"
            )
        earlier = sorted((output_root / cls.name).glob(f"listings_{cls.name}_*.csv"))
        if earlier:
            return (
                f"Source '{cls.name}' has ONE-TIME permission and an earlier run already produced "
                f"{earlier[0].name}. {renew}"
            )
        return None

    def create_fetcher(self) -> Fetcher:
        """Real websites use the polite HTTP client. The demo adapter overrides this."""
        return PoliteHttpClient(self.settings)

    @abstractmethod
    def start_urls(self) -> list[str]:
        """Search or category pages where listing discovery begins."""

    @abstractmethod
    def extract_listing_urls(self, page: FetchResult) -> list[str]:
        """Listing-page URLs found on one search page (relative URLs are fine)."""

    @abstractmethod
    def next_page_url(self, page: FetchResult) -> str | None:
        """URL of the next search page, or None on the last page."""

    @abstractmethod
    def parse_listing(self, page: FetchResult, record: ListingRecord) -> None:
        """Fill `record` from one listing page.

        Leave a field as None when the page does not show it. Call record.warn()
        when something is present but in an unexpected format, and keep the
        original text in record.source_specific.
        """

    def external_id_from_url(self, url: str) -> str | None:
        """Listing ID taken from the URL, used when the page itself cannot be parsed."""
        return None
