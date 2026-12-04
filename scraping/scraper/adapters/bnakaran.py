"""Bnakaran.com adapter.

Access: written permission from the Bnakaran.com team, received 2026-12-02, for a
ONE-TIME automated collection of rental-apartment listings in Yerevan. Allowed
use: rent, district, area, number of rooms and floor, for the university
project's rental-market analysis and rent-estimation model. Conditions: a
request rate that does not disturb the site, and no names or contact details of
the people who posted the listings. See docs/permissions/bnakaran.md.

Bnakaran.com runs on the same platform as Estate.am (same listing IDs, images on
pic.estate.am), but its pages use a different template, so it has its own adapter.

Collected fields are limited to what the permission allows, plus identity and the
context needed to show that a row is a Yerevan rental: source, external_id,
listing_url, scraped_at, transaction_type, property_type, rental_period, district,
rooms, area, floor, total_floors and the price fields. Titles, descriptions,
addresses, images, amenities and coordinates are NOT collected.

Page structure verified on 2026-12-02 (fixtures in tests/fixtures/bnakaran/):
  search page   .listings-container .listing-item          (18 cards per page)
                card a.price: the LEASE price, e.g. "340,000 ֏ ամսական" or "պայմ."
                #infinite-scroll-state data-current-page / data-total-pages
                next page = same URL with ?page=N (server-rendered; the JavaScript
                endpoint /listing/items is disallowed by robots.txt and never used)
  listing page  #breadcrumbs li        site > category > rooms > city > district
                ul.prop-grid li        icons ph-door (rooms), ph-arrows-out (area),
                                       ph-buildings (floor "11 / 14")
                .estate-price-main     main price of the listing's OWN category; a
                                       listing that is also for sale shows the SALE
                                       price here, so the lease price comes from the card
  personal data .agent-widget, .cmodal-overlay (owner name, phones) and the JSON-LD
                block (broker name and phone): removed before anything is read
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from scraper.adapters.estate import _wording_key  # same platform, same price wording rules
from scraper.base import BaseScraper
from scraper.http_client import FetchResult
from scraper.models import ListingRecord
from scraper.parsing import element_text, parse_number_lossless, split_floor

_LISTING_ID = re.compile(r"-d(\d+)$")
_ROOMS = re.compile(r"(\d+)\s*սենյակ")
_AREA = re.compile(r"(\d[\d,.]*)\s+(\D.*)")
# "340,000 ֏ ամսական", "$1,250 ամսական", "€900 ամսական"
_PRICE = re.compile(r"(?P<pre>[$€֏]?)\s*(?P<amount>\d[\d,]*)\s*(?P<post>[$€֏]?)\s*(?P<period>\D.*)?")

CURRENCY_MARKS = {"֏": "AMD", "$": "USD", "€": "EUR"}
# Price wording without an amount, as displayed on 2026-12-02 ("պայմ." = by agreement).
PRICE_WORDING = {"պայմ.": "by_agreement", "պայման.": "by_agreement", "պայմանագրային": "by_agreement"}
_PRICE_WORDING_KEYS = {_wording_key(wording): status for wording, status in PRICE_WORDING.items()}

# Elements that hold the poster's name or phone numbers. Removed before parsing.
PERSONAL_DATA_SELECTORS = '.agent-widget, .cmodal-overlay, script[type="application/ld+json"]'


def _query_value(url: str, key: str) -> str | None:
    values = parse_qs(urlsplit(url).query).get(key)
    return values[0] if values else None


class BnakaranScraper(BaseScraper):
    name = "bnakaran"
    source_id = "bnakaran.com"
    access_approved = True
    access_reference = (
        "Written permission from the Bnakaran.com team received 2026-12-02: one-time automated collection of "
        "Yerevan rental-apartment listings; use of rent, district, area, rooms and floor for the university "
        "project; non-disruptive request rate; no names or contact details of posters (docs/permissions/bnakaran.md)."
    )
    one_time_permission = True
    # The permitted collection (run 2026-12-02 20:51 to 20:55 Asia/Yerevan, 58 listings). Clear or change
    # this only after renewed written permission is stored in docs/permissions/bnakaran.md.
    one_time_collection_done_on = "2026-12-02"

    # Redirects to "Վարձով բնակարաններ Երևանում" (rental apartments in Yerevan).
    # deal=lease is long-term rent; deal=vacation (daily rent) is not collected.
    START_URL = "https://www.bnakaran.com/hy/listing?ctype=apartment&deal=lease&city=1"

    def __init__(self, settings) -> None:
        super().__init__(settings)
        # Lease price text from the search card, by listing ID (filled during discovery).
        self.lease_price_by_id: dict[str, str] = {}

    def start_urls(self) -> list[str]:
        return [self.START_URL]

    # ------------------------------------------------------------ discovery
    def extract_listing_urls(self, page: FetchResult) -> list[str]:
        soup = BeautifulSoup(page.text, "lxml")
        urls = []
        for card in soup.select(".listings-container .listing-item"):
            link = card.select_one("a[href]")
            if link is None:
                continue
            url = link["href"]
            listing_id = self.external_id_from_url(url)
            price = element_text(card.select_one("a.price"))
            if listing_id and price:
                self.lease_price_by_id[listing_id] = price
            urls.append(url)
        return urls

    def next_page_url(self, page: FetchResult) -> str | None:
        state = BeautifulSoup(page.text, "lxml").select_one("#infinite-scroll-state")
        if state is None:
            return None
        current_text, total_text = state.get("data-current-page", ""), state.get("data-total-pages", "")
        if not (current_text.isdigit() and total_text.isdigit()):
            return None
        # The first page reports 0; page N (from ?page=N) reports N.
        current = max(int(current_text), 1)
        if current >= int(total_text):
            return None
        parts = urlsplit(page.final_url)
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        query["page"] = str(current + 1)
        return urlunsplit(parts._replace(query=urlencode(query)))

    def external_id_from_url(self, url: str) -> str | None:
        match = _LISTING_ID.search(unquote(urlsplit(url).path))
        return match.group(1) if match else None

    # -------------------------------------------------------------- parsing
    def parse_listing(self, page: FetchResult, record: ListingRecord) -> None:
        soup = BeautifulSoup(page.text, "lxml")
        for element in soup.select(PERSONAL_DATA_SELECTORS):
            element.decompose()
        grid = soup.select_one("ul.prop-grid")
        if grid is None:
            raise ValueError("listing grid 'ul.prop-grid' not found")

        self._parse_breadcrumb(soup, record)
        self._parse_grid(grid, record)
        self._parse_price(grid, record)

    def _parse_breadcrumb(self, soup: BeautifulSoup, record: ListingRecord) -> None:
        items = soup.select("#breadcrumbs li")
        if len(items) >= 2:
            category = items[1]
            # e.g. "Բնակարան վարձակալություն" (apartment, lease): category and deal as displayed
            record.property_type = record.transaction_type = element_text(category)
            link = category.select_one("a[href]")
            deal = _query_value(link["href"], "deal") if link else None
            if deal:
                record.source_specific["listing_category_deal"] = deal
        for item in items:
            link = item.select_one("a[href]")
            if link and _query_value(link["href"], "city") and not _query_value(link["href"], "community"):
                record.source_specific["city"] = element_text(item)
        if items and items[-1].select_one("a") is None:
            record.district = element_text(items[-1])  # last crumb, not a link: the district

    def _parse_grid(self, grid: Tag, record: ListingRecord) -> None:
        for item in grid.select("li"):
            icon = item.select_one("i.ph")
            icon_classes = set(icon.get("class") or []) if icon else set()
            text = element_text(item)
            if not text:
                continue
            if "ph-door" in icon_classes:  # "2 սենյակ"
                match = _ROOMS.fullmatch(text)
                record.rooms = int(match.group(1)) if match else None
                if not match:
                    record.warn(f"rooms: unexpected format {text!r}")
                    record.source_specific["rooms_text"] = text
            elif "ph-arrows-out" in icon_classes:  # "58 ք.մ."
                match = _AREA.fullmatch(text)
                if match:
                    record.area_value = parse_number_lossless(match.group(1))
                    record.area_unit = match.group(2).strip()
                if record.area_value is None:
                    record.warn(f"area_value: unexpected format {text!r}")
                    record.source_specific["area_text"] = text
            elif "ph-buildings" in icon_classes:  # "11 / 14"
                record.floor, record.total_floors = split_floor(text)
                if record.floor is None:
                    record.warn(f"floor: unexpected format {text!r}")
                    record.source_specific["floor_text"] = text
            # Bedrooms, bathrooms, balconies and the address are not collected (not in the permission).

    def _parse_price(self, grid: Tag, record: ListingRecord) -> None:
        listing_id = record.external_id or ""
        card_price = self.lease_price_by_id.get(listing_id)
        if card_price is not None:
            record.source_specific["price_source"] = "lease search card"
            if record.source_specific.get("listing_category_deal") not in {None, "lease"}:
                # e.g. a flat offered for sale AND for rent: its page category says sale.
                record.note(
                    f"transaction_type: the listing page category is {record.transaction_type!r}, but the listing "
                    "is in the lease search; the price is its lease price from that search"
                )
            self._apply_price_text(card_price, record)
            return
        # Not found through the lease search (e.g. a single page parsed in a test).
        # The page's main price belongs to the listing's own category, so it is the
        # lease price only for a lease listing that shows no other prices.
        main = grid.select_one(".estate-price-main")
        is_lease = record.source_specific.get("listing_category_deal") == "lease"
        has_other_prices = grid.select_one(".estate-price-has-more") is not None
        if main is None:
            record.price_status = "not_provided"
        elif is_lease and not has_other_prices:
            record.source_specific["price_source"] = "listing page"
            self._apply_price_text(element_text(main) or "", record)
        else:
            record.warn("price: lease price not identifiable on the listing page (several unlabelled prices)")

    def _apply_price_text(self, text: str, record: ListingRecord) -> None:
        record.price_original_text = text
        match = _PRICE.fullmatch(text)
        if match is None:
            record.price_status = _PRICE_WORDING_KEYS.get(_wording_key(text))
            if record.price_status is None:
                record.warn(f"price: unexpected format {text!r}")
            return
        record.price_status = "specified"
        record.price_amount = parse_number_lossless(match.group("amount"))
        if record.price_amount is None:
            record.warn(f"price_amount: unexpected format {match.group('amount')!r}")
        mark = match.group("pre") or match.group("post")
        record.source_specific["currency_raw"] = mark or None
        record.currency = CURRENCY_MARKS.get(mark) if mark else None
        if mark and record.currency is None:
            record.warn(f"currency: unknown mark {mark!r}")
        if match.group("period"):
            record.rental_period = match.group("period").strip()  # "ամսական", kept as displayed
