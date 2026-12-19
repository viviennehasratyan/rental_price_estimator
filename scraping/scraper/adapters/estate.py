"""Estate.am adapter.

Access: written permission from the Estate.am team, received 2026-12-02, for a
ONE-TIME automated collection of public rental listings, academic and
non-commercial use only, no personal data, Estate.am credited as the source.
See docs/permissions/estate.md and docs/site_assessments/estate.md.

The one-time collection was completed on 2026-12-02 (67 listings). The runner
refuses every further Estate.am run, scheduled or manual. Do not add this source
to cron or any other scheduler. A new collection needs renewed written
permission first (see docs/permissions/README.md). Parser changes are tested
offline with the saved pages in tests/fixtures/estate/, never with a live run.

Page structure verified on 2026-12-02 (fixtures in tests/fixtures/estate/):
  search page   #listing .body.list .item a.img[href]      (20 cards per page)
  pagination    .paging a.next / .paging a.last            ("next" also exists on the last page)
  listing page  .body.tborder.rnd-6  (title, date, details, price, description)
                .body.features       (attributes, rooms, services, utilities)
                div.w.cfix a.bullet  (breadcrumb: category > city > district)
                .hs-gallery img      (photos)
                .contacts            (owner name and phones: NEVER read)
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from scraper.base import BaseScraper
from scraper.http_client import FetchResult
from scraper.models import ImageRef, ListingRecord
from scraper.parsing import element_text, parse_int_lossless, parse_number_lossless

_LISTING_ID = re.compile(r"-d(\d+)$")
_CODE = re.compile(r"Կոդ\W*(\d+)")
_ROOMS = re.compile(r"(\d+)\s*սենյակ")
# "58 մ2": number, space, unit (the unit itself contains the digit 2 from <sup>2</sup>)
_AREA = re.compile(r"(\d[\d,.]*)\s+(\D.*)")
_FLOOR = re.compile(r"հարկ\s*(\d+)\s*/\s*(\d+)")
# Dashes that can separate the transaction type from the price: ASCII hyphen (the
# one Estate.am used on 2026-12-02), Armenian hyphen U+058A, Unicode hyphens and
# dashes U+2010 to U+2014, and the minus sign U+2212.
_DASHES = "\\-\u058a\u2010-\u2014\u2212"
# "Վարձակալություն - 340,000 Դ/ամիս" or "... - $1,200/ամիս"
_PRICE = re.compile(
    rf"[{_DASHES}]\s*(?P<pre>[$€֏]?)\s*(?P<amount>\d[\d,\s]*)\s*(?P<post>[^\d\s/]*)\s*(?:/\s*(?P<period>.+))?$"
)

# Currency marks as Estate.am displays them. "Դ" is Estate.am's abbreviation for dram.
CURRENCY_MARKS = {"Դ": "AMD", "֏": "AMD", "$": "USD", "€": "EUR"}

# Price wording without an amount, as displayed. Exact text on 5 of 67 listings on
# 2026-12-02: "Վարձակալություն - պայման." ("պայման." is short for "պայմանագրային",
# i.e. price by agreement). No amount is ever derived from this wording.
PRICE_WORDING = {"պայման.": "by_agreement", "պայմանագրային": "by_agreement"}

# Invisible characters that can hide inside copied or typed text (zero-width
# space/joiners, word joiner, byte-order mark, soft hyphen).
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
# A final full stop in any of its forms: ASCII ".", Armenian full stop "։"
# (U+0589) and the one-dot leader "․" (U+2024) that Armenian keyboards type.
_FINAL_STOPS = ".\u0589\u2024"


def _wording_key(text: str) -> str:
    """Comparison form of price wording. Used only for the lookup, never stored."""
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE)
    return " ".join(text.split()).rstrip(_FINAL_STOPS).strip().lower()


_PRICE_WORDING_KEYS = {_wording_key(wording): status for wording, status in PRICE_WORDING.items()}


def price_wording_status(price_text: str) -> str | None:
    """price_status for a price shown as words, e.g. "Վարձակալություն - պայման.".

    The wording is the part after the first dash. Whitespace, invisible
    characters, the kind of dash, a final full stop and letter case do not
    prevent the match. Unknown wording returns None, so the caller warns.
    """
    wording = re.split(f"[{_DASHES}]", price_text, maxsplit=1)[-1]
    return _PRICE_WORDING_KEYS.get(_wording_key(wording))

# Feature labels on the listing page that map to guideline fields.
FEATURE_FIELDS = {
    "Շինության տիպը": "construction_type",
    "Կառուցման տարեթիվ": "year_built",
    "Ննջասենյակներ": "bedrooms",
    "Սանհանգույցներ": "bathrooms",
}
INTEGER_FIELDS = {"year_built", "bedrooms", "bathrooms"}
# Sections whose ticked items are amenities explicitly listed by the source.
AMENITY_SECTIONS = {"Ծառայություններ", "Կոմունալ հարմարություններ"}


def _page_number(url: str) -> int:
    values = parse_qs(urlsplit(url).query).get("page")
    return int(values[0]) if values and values[0].isdigit() else 1


class EstateScraper(BaseScraper):
    name = "estate"
    source_id = "estate.am"
    access_approved = True
    access_reference = (
        "Written permission from the Estate.am team received 2026-12-02: one-time automated collection, "
        "academic non-commercial use, no personal data, Estate.am credited as source "
        "(docs/permissions/estate.md)."
    )
    one_time_permission = True
    # The permitted collection (run 2026-12-02 12:51 to 12:55 Asia/Yerevan). Clear or change this only
    # after renewed written permission is stored in docs/permissions/estate.md.
    one_time_collection_done_on = "2026-12-02"

    # Redirects to "Վարձով բնակարաններ Երևանում" (rental apartments in Yerevan).
    START_URL = "https://www.estate.am/am/listing/link?contract=rent&type=1&cities=1"

    def start_urls(self) -> list[str]:
        return [self.START_URL]

    # ------------------------------------------------------------ discovery
    def extract_listing_urls(self, page: FetchResult) -> list[str]:
        soup = BeautifulSoup(page.text, "lxml")
        urls = []
        for link in soup.select("#listing .body.list .item a.img[href]"):
            slug = unquote(link["href"]).lower()
            # The rental search also shows some sale listings ("...-վաճառք-..."). The permission
            # covers rentals only, so sale listings are skipped before any request is made.
            if "վարձ" not in slug:
                continue
            urls.append(link["href"])
        return urls

    def next_page_url(self, page: FetchResult) -> str | None:
        soup = BeautifulSoup(page.text, "lxml")
        next_link = soup.select_one(".paging a.next[href]")
        last_link = soup.select_one(".paging a.last[href]")
        if next_link is None:
            return None
        # The site shows a "next" link even on the last page; the "last" link is reliable.
        if last_link is not None and _page_number(page.final_url) >= _page_number(last_link["href"]):
            return None
        return next_link["href"]

    def external_id_from_url(self, url: str) -> str | None:
        match = _LISTING_ID.search(unquote(urlsplit(url).path))
        return match.group(1) if match else None

    # -------------------------------------------------------------- parsing
    def parse_listing(self, page: FetchResult, record: ListingRecord) -> None:
        soup = BeautifulSoup(page.text, "lxml")
        body = soup.select_one(".body.tborder.rnd-6")
        if body is None:
            raise ValueError("listing container '.body.tborder.rnd-6' not found")
        # Owner name and phone numbers live in .contacts; remove it so nothing below can read it.
        for contact_block in soup.select(".contacts"):
            contact_block.decompose()

        details = body.select_one(".details")
        code_text = element_text(details.select_one(".id")) if details else None
        code = _CODE.search(code_text or "")
        if code:
            if record.external_id and record.external_id != code.group(1):
                record.warn(f"external_id: page code {code.group(1)} differs from URL id {record.external_id}")
            record.external_id = code.group(1)

        record.title = element_text(body.select_one("h1"))
        # Shown as displayed: "Այսօր" (today) or "01 Դեկտեմբեր 2026". Interpreting relative dates is downstream work.
        record.published_at = element_text(body.select_one(".date"))
        paragraphs = [p.get_text(" ", strip=True) for p in body.find_all("p", recursive=False)]
        record.description = "\n".join(text for text in paragraphs if text) or None

        self._parse_breadcrumb(soup, record)
        if details is not None:
            self._parse_details(details, record)
        self._parse_price(body.select_one(".price-w"), record)
        self._parse_features(soup.select_one(".body.features"), record)
        self._parse_images(soup, page, record)

        views = element_text(soup.select_one(".hits span span"))
        if views:
            record.source_specific["views"] = views

    def _parse_breadcrumb(self, soup: BeautifulSoup, record: ListingRecord) -> None:
        crumbs = [element_text(a) for a in soup.select("div.w.cfix a.bullet")]
        if len(crumbs) >= 1:
            record.property_type = crumbs[0]  # e.g. "Վարձով բնակարաններ" (source category wording)
        if len(crumbs) >= 2:
            record.source_specific["city"] = crumbs[1]
        if len(crumbs) >= 3:
            record.district = crumbs[2]
        if len(crumbs) > 3:
            record.source_specific["breadcrumb_extra"] = crumbs[3:]

    def _parse_details(self, details: Tag, record: ListingRecord) -> None:
        record.address = element_text(details.select_one(".addr"))

        rooms_text = element_text(details.select_one(".rooms"))
        match = _ROOMS.fullmatch(rooms_text or "")
        record.rooms = int(match.group(1)) if match else None
        if rooms_text and not match:
            record.warn(f"rooms: unexpected format {rooms_text!r}")
            record.source_specific["rooms_text"] = rooms_text

        area_text = element_text(details.select_one(".ruler"), separator="")  # "58 մ2"
        match = _AREA.fullmatch(area_text or "")
        if match:
            record.area_value = parse_number_lossless(match.group(1).strip())
            record.area_unit = match.group(2).strip()
        if area_text and record.area_value is None:
            record.warn(f"area_value: unexpected format {area_text!r}")
            record.source_specific["area_text"] = area_text

        floor_text = element_text(details.select_one(".floor"))  # "հարկ 11/14 , նորակառույց"
        match = _FLOOR.search(floor_text or "")
        if match:
            record.floor, record.total_floors = int(match.group(1)), int(match.group(2))
        elif floor_text:
            record.warn(f"floor: unexpected format {floor_text!r}")
            record.source_specific["floor_text"] = floor_text

    def _parse_price(self, box: Tag | None, record: ListingRecord) -> None:
        if box is None:
            record.price_status = "not_provided"
            return
        record.price_original_text = element_text(box, separator="")
        record.transaction_type = element_text(box.select_one(".icon"))
        match = _PRICE.search(record.price_original_text or "")
        if not match:
            # No amount on the page: price_amount and currency stay None (never guessed),
            # price_original_text keeps the wording exactly as displayed.
            record.price_status = price_wording_status(record.price_original_text or "")
            if record.price_status is None:
                record.warn(f"price: unexpected format {record.price_original_text!r}")
            return
        record.price_status = "specified"
        record.price_amount = parse_number_lossless(match.group("amount").strip())
        if record.price_amount is None:
            record.warn(f"price_amount: unexpected format {match.group('amount')!r}")
        mark = match.group("pre") or match.group("post")
        record.source_specific["currency_raw"] = mark or None
        record.currency = CURRENCY_MARKS.get(mark)
        if mark and record.currency is None:
            record.warn(f"currency: unknown mark {mark!r}")
        if match.group("period"):
            record.rental_period = match.group("period").strip()

    def _parse_features(self, features: Tag | None, record: ListingRecord) -> None:
        if features is None:
            return
        amenities: list[str] | None = None
        section = ""
        for element in features.find_all(["h5", "li"]):
            if element.name == "h5":
                section = element_text(element) or ""
                if section in AMENITY_SECTIONS and amenities is None:
                    amenities = []
                continue
            text = element_text(element) or ""
            active = "active" in (element.get("class") or [])
            if section in AMENITY_SECTIONS:
                if active:
                    amenities.append(text.rstrip(":").strip())  # type: ignore[union-attr]
                continue
            label, sep, value = text.partition(":")
            label, value = label.strip(), value.strip()
            if not sep:
                if active and label == "Նորակառույց":
                    record.is_new_build = True  # explicit label; absence is NOT read as False
                elif active:
                    record.source_specific[label] = True
                continue
            if value in {"", "-"}:
                continue  # the page shows "-" for "not provided"
            field = FEATURE_FIELDS.get(label)
            if field is None:
                record.source_specific[label] = value
            elif field in INTEGER_FIELDS:
                number = parse_int_lossless(value)
                setattr(record, field, number)
                if number is None:
                    record.warn(f"{field}: unexpected format {value!r}")
                    record.source_specific[f"{field}_text"] = value
            else:
                setattr(record, field, value)
        record.amenities = amenities

    def _parse_images(self, soup: BeautifulSoup, page: FetchResult, record: ListingRecord) -> None:
        for position, img in enumerate(soup.select(".hs-gallery a.photo img[src]"), start=1):
            # Thumbnail URLs only; images are never downloaded (guideline section 4).
            record.images.append(ImageRef(image_url=urljoin(page.final_url, img["src"]), position=position))
