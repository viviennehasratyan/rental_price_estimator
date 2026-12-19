"""Offline demo adapter.

It reads synthetic HTML pages bundled in demo_site/ and never touches the
internet. Use it to see the whole pipeline (discovery, pagination, parsing,
the four handoff files, validation) while the real websites are not approved.

It is also the template for real adapters: the parse_listing() method shows how
to read each guideline field without guessing.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from scraper.base import BaseScraper
from scraper.http_client import FetchFailedError, FetchResult, Fetcher, RobotsRules
from scraper.models import ImageRef, ListingRecord
from scraper.parsing import (
    currency_from_symbol,
    element_text,
    multiline_text,
    parse_int_lossless,
    parse_number_lossless,
    split_floor,
)

DEMO_SITE_DIR = Path(__file__).resolve().parent / "demo_site"
_LISTING_ID = re.compile(r"/listing/(\d+)$")
_COORDINATE = re.compile(r"-?\d{1,3}\.\d+")

# Source wording -> guideline price_status (guideline section 4, "based on the source wording").
PRICE_WORDING = {
    "Պայմանագրային": "by_agreement",
    "Ըստ պահանջի": "upon_request",
}
# Explicit yes/no labels for new-build status. Anything else is not interpreted.
YES_NO = {"Այո": True, "Ոչ": False}
# Parameter keys that map to guideline fields; all others go to source_specific.
KNOWN_PARAMS = {"rooms", "bedrooms", "bathrooms", "area", "floor", "construction", "year", "new_build"}


class LocalSiteFetcher:
    """Serves demo_site/*.html as if they came from https://demo.invalid."""

    def __init__(self, site_dir: Path) -> None:
        self.site_dir = site_dir
        # Same rule evaluation as the real HTTP client, so "Disallow: /admin/" holds on every Python version.
        self._robots = RobotsRules.parse((site_dir / "robots.txt").read_text(encoding="utf-8").splitlines())

    def is_allowed(self, url: str) -> bool:
        return self._robots.can_fetch("*", url)

    def fetch(self, url: str) -> FetchResult:
        parts = urlsplit(url)
        name = parts.path.strip("/").replace("/", "_") or "index"
        if parts.query:
            name += "_" + parts.query.replace("=", "_").replace("&", "_")
        path = self.site_dir / f"{name}.html"
        if ".." in name or not path.is_file():
            raise FetchFailedError(url, "HTTP_404", "HTTP 404 (demo page does not exist)", 404)
        return FetchResult(
            requested_url=url,
            final_url=url,
            status_code=200,
            text=path.read_text(encoding="utf-8"),
            headers={"content-type": "text/html; charset=utf-8"},
        )


class DemoScraper(BaseScraper):
    name = "demo"
    source_id = "demo.invalid"
    access_approved = True
    access_reference = "Offline demo: synthetic pages bundled in scraper/adapters/demo_site/. No website is contacted."

    BASE_URL = "https://demo.invalid"

    def create_fetcher(self) -> Fetcher:
        return LocalSiteFetcher(DEMO_SITE_DIR)

    # ------------------------------------------------------------ discovery
    def start_urls(self) -> list[str]:
        return [f"{self.BASE_URL}/rent?page=1"]

    def extract_listing_urls(self, page: FetchResult) -> list[str]:
        soup = BeautifulSoup(page.text, "lxml")
        return [link["href"] for link in soup.select("a.listing-card[href]")]

    def next_page_url(self, page: FetchResult) -> str | None:
        link = BeautifulSoup(page.text, "lxml").select_one("a.next-page[href]")
        return link["href"] if link else None

    def external_id_from_url(self, url: str) -> str | None:
        match = _LISTING_ID.search(urlsplit(url).path)
        return match.group(1) if match else None

    # -------------------------------------------------------------- parsing
    def parse_listing(self, page: FetchResult, record: ListingRecord) -> None:
        soup = BeautifulSoup(page.text, "lxml")
        article = soup.select_one("article.listing")
        if article is None:
            raise ValueError("listing container 'article.listing' not found")

        record.external_id = article.get("data-id") or record.external_id
        record.title = element_text(article.select_one("h1.title"))
        record.status = element_text(article.select_one(".status"))
        record.published_at = element_text(article.select_one(".published time"))
        record.transaction_type = element_text(article.select_one(".deal"))
        record.property_type = element_text(article.select_one(".type"))
        record.district = element_text(article.select_one(".district"))
        record.address = element_text(article.select_one(".address"))
        record.description = multiline_text(article.select_one(".description"))

        self._parse_price(article, record)
        self._parse_params(article, record)
        self._parse_coordinates(article, record)

        amenities = article.select_one("ul.amenities")
        if amenities is not None:
            record.amenities = [text for li in amenities.select("li") if (text := element_text(li))]

        for position, img in enumerate(article.select(".gallery img[src]"), start=1):
            record.images.append(
                ImageRef(
                    image_url=urljoin(page.final_url, img["src"]),
                    position=position,
                    is_primary=img.has_attr("data-main"),
                )
            )

    def _parse_price(self, article: Tag, record: ListingRecord) -> None:
        box = article.select_one(".price")
        if box is None:
            record.price_status = "not_provided"
            return
        record.price_original_text = element_text(box, separator="")
        record.rental_period = element_text(box.select_one(".period"))

        amount_text = element_text(box.select_one(".amount"))
        if amount_text is None:
            wording = element_text(box.select_one(".text"))
            record.price_status = PRICE_WORDING.get(wording or "")
            if record.price_status is None:
                record.warn(f"price_status: unknown price wording {wording!r}")
            return

        record.price_status = "specified"
        record.price_amount = parse_number_lossless(amount_text)
        if record.price_amount is None:
            record.warn(f"price_amount: unexpected format {amount_text!r}")
            record.source_specific["price_amount_text"] = amount_text
        symbol = element_text(box.select_one(".symbol"))
        if symbol is not None:
            record.source_specific["currency_raw"] = symbol
            record.currency = currency_from_symbol(symbol)
            if record.currency is None:
                record.warn(f"currency: unknown symbol {symbol!r}")

    def _parse_params(self, article: Tag, record: ListingRecord) -> None:
        params: dict[str, Tag] = {
            li["data-key"]: li for li in article.select("ul.params li[data-key]")
        }

        def value(key: str) -> str | None:
            li = params.get(key)
            return element_text(li.select_one(".value")) if li else None

        for key, field_name in (("rooms", "rooms"), ("bedrooms", "bedrooms"), ("bathrooms", "bathrooms"), ("year", "year_built")):
            text = value(key)
            number = parse_int_lossless(text)
            setattr(record, field_name, number)
            if text is not None and number is None:
                record.warn(f"{field_name}: unexpected format {text!r}")
                record.source_specific[f"{field_name}_text"] = text

        area_text = value("area")
        record.area_value = parse_number_lossless(area_text)
        if "area" in params:
            record.area_unit = element_text(params["area"].select_one(".unit"))
        if area_text is not None and record.area_value is None:
            record.warn(f"area_value: unexpected format {area_text!r}")
            record.source_specific["area_text"] = area_text

        floor_text = value("floor")
        record.floor, record.total_floors = split_floor(floor_text)
        if floor_text is not None and record.floor is None:
            record.warn(f"floor: unexpected format {floor_text!r}")
            record.source_specific["floor_text"] = floor_text

        record.construction_type = value("construction")

        new_build_text = value("new_build")
        record.is_new_build = YES_NO.get(new_build_text or "")
        if new_build_text is not None and record.is_new_build is None:
            record.warn(f"is_new_build: unexpected label {new_build_text!r}")
            record.source_specific["new_build_text"] = new_build_text

        # Guideline section 7: keep attributes that have no common field.
        for key, li in params.items():
            if key not in KNOWN_PARAMS:
                record.source_specific[key] = element_text(li)

    def _parse_coordinates(self, article: Tag, record: ListingRecord) -> None:
        map_box = article.select_one(".map")
        if map_box is None:
            return
        lat, lng = map_box.get("data-lat", ""), map_box.get("data-lng", "")
        if _COORDINATE.fullmatch(lat) and _COORDINATE.fullmatch(lng):
            record.latitude, record.longitude = float(lat), float(lng)
        else:
            record.warn(f"coordinates: unexpected format lat={lat!r} lng={lng!r}")
            record.source_specific["coordinates_text"] = f"{lat},{lng}"
