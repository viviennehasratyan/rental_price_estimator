"""Bnakaran.com adapter, tested on pages saved on 2026-12-02 (personal data removed)."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

from scraper.adapters.bnakaran import BnakaranScraper
from scraper.http_client import FetchResult
from scraper.models import ListingRecord
from scraper.runner import EXIT_ACCESS_NOT_APPROVED, EXIT_OK, run_scraper

FIXTURES = Path(__file__).parent / "fixtures" / "bnakaran"
BASE = "https://www.bnakaran.com"
SEARCH_URL = f"{BASE}/hy/vardzov-bnakaranner-yerevanum/AA1lp39"
URL_122596 = f"{BASE}/hy/vardzov-norakaruyc-bnakaran-ajapnyakum-yerevan-d122596"
URL_73132 = f"{BASE}/hy/norakaruyc-bnakaran-arabkirum-yerevan-d73132"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def page(name: str, url: str, requested: str | None = None) -> FetchResult:
    return FetchResult(requested or url, url, 200, fixture(name))


@pytest.fixture
def scraper(settings) -> BnakaranScraper:
    return BnakaranScraper(settings)


def parse(scraper: BnakaranScraper, html: str, url: str) -> ListingRecord:
    record = ListingRecord(source="bnakaran.com", listing_url=url, scraped_at="t", external_id=scraper.external_id_from_url(url))
    scraper.parse_listing(FetchResult(url, url, 200, html), record)
    return record


# ------------------------------------------------------------------ discovery
def test_search_page_cards_and_lease_prices(scraper):
    urls = scraper.extract_listing_urls(page("search_page_1.html", SEARCH_URL, BnakaranScraper.START_URL))
    assert len(urls) == 18
    assert all(re.search(r"-d\d+$", url) for url in urls)
    assert scraper.lease_price_by_id["122596"] == "340,000 ֏ ամսական"


def test_pagination_uses_server_pages_and_stops_at_the_total(scraper):
    first = page("search_page_1.html", SEARCH_URL, BnakaranScraper.START_URL)
    assert scraper.next_page_url(first) == f"{SEARCH_URL}?page=2"
    second = page("search_page_2.html", f"{SEARCH_URL}?page=2")
    assert scraper.next_page_url(second) == f"{SEARCH_URL}?page=3"
    last_html = fixture("search_page_2.html").replace('data-current-page="2"', 'data-current-page="5"')
    assert scraper.next_page_url(FetchResult("u", f"{SEARCH_URL}?page=5", 200, last_html)) is None
    no_state = re.sub(r'<div[^>]*id="infinite-scroll-state"[^>]*>', "<div>", fixture("search_page_2.html"))
    assert scraper.next_page_url(FetchResult("u", f"{SEARCH_URL}?page=2", 200, no_state)) is None


def test_robots_disallowed_ajax_endpoint_is_never_used(scraper):
    first = page("search_page_1.html", SEARCH_URL, BnakaranScraper.START_URL)
    assert "/listing/items" not in scraper.next_page_url(first)


# -------------------------------------------------------------------- parsing
def test_rental_listing_only_permitted_fields(scraper):
    scraper.extract_listing_urls(page("search_page_1.html", SEARCH_URL))
    r = parse(scraper, fixture("listing_122596.html"), URL_122596)
    assert r.external_id == "122596"
    assert (r.transaction_type, r.property_type, r.rental_period) == (
        "Բնակարան վարձակալություն", "Բնակարան վարձակալություն", "ամսական"
    )
    assert r.district == "Աջափնյակ" and r.source_specific["city"] == "Երևան"
    assert (r.rooms, r.area_value, r.area_unit, r.floor, r.total_floors) == (2, 58, "ք.մ.", 11, 14)
    assert (r.price_status, r.price_amount, r.currency, r.price_original_text) == (
        "specified", 340000, "AMD", "340,000 ֏ ամսական"
    )
    assert r.parse_warnings == []
    # Not in the permission, so never collected.
    assert r.title is None and r.description is None and r.address is None
    assert r.bedrooms is None and r.bathrooms is None and r.images == [] and r.amenities is None
    assert r.latitude is None and r.longitude is None


def test_listing_also_for_sale_gets_its_lease_price_from_the_card(scraper):
    scraper.extract_listing_urls(page("search_page_2.html", f"{SEARCH_URL}?page=2"))
    r = parse(scraper, fixture("listing_73132.html"), URL_73132)
    # The page's main price is the SALE price ($155,000); it must not be used.
    assert (r.price_status, r.price_amount, r.currency, r.price_original_text) == ("by_agreement", None, None, "պայմ.")
    assert r.source_specific["listing_category_deal"] == "sale"
    assert not r.has_problems and len(r.parse_warnings) == 1 and r.parse_warnings[0].startswith("note: ")
    assert "155" not in json.dumps(r.to_json_dict())


def test_without_a_card_a_sale_listing_price_is_not_guessed(scraper):
    r = parse(scraper, fixture("listing_73132.html"), URL_73132)
    assert r.price_status is None and r.price_amount is None and r.has_problems
    assert r.parse_warnings == ["price: lease price not identifiable on the listing page (several unlabelled prices)"]


def test_without_a_card_a_plain_lease_listing_uses_its_page_price(scraper):
    r = parse(scraper, fixture("listing_122596.html"), URL_122596)
    assert (r.price_status, r.price_amount, r.currency) == ("specified", 340000, "AMD")
    assert r.source_specific["price_source"] == "listing page"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1,250 ամսական", ("specified", 1250, "USD", "ամսական")),
        ("€900 ամսական", ("specified", 900, "EUR", "ամսական")),
        ("պայմ.", ("by_agreement", None, None, None)),
        ("պայման։", ("by_agreement", None, None, None)),
    ],
)
def test_price_texts(scraper, text, expected):
    scraper.lease_price_by_id["122596"] = text
    r = parse(scraper, fixture("listing_122596.html"), URL_122596)
    assert (r.price_status, r.price_amount, r.currency, r.rental_period) == expected
    assert r.price_original_text == text and r.parse_warnings == []


def test_unknown_price_wording_is_a_warning(scraper):
    scraper.lease_price_by_id["122596"] = "զանգահարեք"
    r = parse(scraper, fixture("listing_122596.html"), URL_122596)
    assert r.price_status is None and r.has_problems
    assert r.parse_warnings == ["price: unexpected format 'զանգահարեք'"]


def test_poster_name_and_phones_are_never_read(scraper):
    contact = (
        '<script type="application/ld+json">{"broker": {"name": "Աննա", "telephone": "+37491111222"}}</script>'
        '<div class="agent-widget">Աննա ( անհատ )</div>'
        '<div class="cmodal-overlay"><ul class="contact-phones-list"><li><a href="tel:+37491111222">'
        "+374 (91) 111-222</a></li></ul></div>"
    )
    html = fixture("listing_122596.html").replace('<ul class="prop-grid">', contact + '<ul class="prop-grid">', 1)
    text = json.dumps(parse(scraper, html, URL_122596).to_json_dict(), ensure_ascii=False)
    assert "111" not in text and "Աննա" not in text and "tel:" not in text


def test_fixtures_contain_no_personal_contact_data():
    for name in ("listing_122596.html", "listing_73132.html", "search_page_1.html", "search_page_2.html"):
        html = fixture(name)
        assert "agent-widget" not in html and "cmodal-overlay" not in html and "application/ld+json" not in html
        assert "անհատ" not in html


# --------------------------------------------- offline end-to-end, one-time rule
class SavedPagesFetcher:
    def __init__(self, pages: dict[str, tuple[str, str]]) -> None:
        self.pages = pages  # requested URL -> (final URL, fixture name)
        self.requested: list[str] = []

    def is_allowed(self, url: str) -> bool:
        return "/listing/items" not in url

    def fetch(self, url: str) -> FetchResult:
        self.requested.append(url)
        final_url, name = self.pages[url]
        return FetchResult(url, final_url, 200, fixture(name))


def two_listing_search_page() -> str:
    """Search page 1 cut down to the two saved listings, as the last page."""
    html = fixture("search_page_2.html").replace('data-current-page="2"', 'data-current-page="5"')
    cards = re.findall(r'<div class="listing-item">.*?</ul>\s*</div>\s*</div>', html, re.S)
    keep = [c for c in cards if "-d73132" in c] + [
        c for c in re.findall(r'<div class="listing-item">.*?</ul>\s*</div>\s*</div>', fixture("search_page_1.html"), re.S)
        if "-d122596" in c
    ]
    assert len(keep) == 2
    start, end = html.index(cards[0]), html.index(cards[-1]) + len(cards[-1])
    return html[:start] + "".join(keep) + html[end:]


class OfflineBnakaran(BnakaranScraper):
    """The adapter as it was before its one-time collection, for offline tests only."""

    one_time_collection_done_on = None


def test_offline_run_gives_valid_handoff_files(settings, clock, tmp_path):
    search = tmp_path / "search.html"
    search.write_text(two_listing_search_page(), encoding="utf-8")

    class Fetcher(SavedPagesFetcher):
        def fetch(self, url):
            if url == BnakaranScraper.START_URL:
                self.requested.append(url)
                return FetchResult(url, SEARCH_URL, 200, search.read_text(encoding="utf-8"))
            return super().fetch(url)

    fetcher = Fetcher({URL_122596: (URL_122596, "listing_122596.html"), URL_73132: (URL_73132, "listing_73132.html")})
    result = run_scraper(OfflineBnakaran(settings), settings, fetcher=fetcher, now_fn=clock)
    assert result.exit_code == EXIT_OK and all(check.passed for check in result.checks)
    rows = {row["external_id"]: row for row in csv.DictReader(result.files.listings_csv.open(encoding="utf-8-sig", newline=""))}
    assert set(rows) == {"122596", "73132"}
    assert all(row["source"] == "bnakaran.com" and row["retrieval_status"] == "success" for row in rows.values())
    assert rows["73132"]["price_status"] == "by_agreement" and rows["73132"]["price_amount"] == ""
    assert rows["73132"]["parse_warnings"].startswith("note: transaction_type:")
    assert not any("/listing/items" in url for url in fetcher.requested)


def test_completed_one_time_collection_cannot_run_again(settings, clock, monkeypatch):
    assert BnakaranScraper.one_time_permission and BnakaranScraper.one_time_collection_done_on == "2026-12-02"
    monkeypatch.setattr(BnakaranScraper, "create_fetcher", lambda self: pytest.fail("no request may be sent"))
    result = run_scraper(BnakaranScraper(settings), settings, now_fn=clock)
    assert result.exit_code == EXIT_ACCESS_NOT_APPROVED
    assert "ONE-TIME" in result.message and "2026-12-02" in result.message
    assert not (settings.output_dir / "bnakaran").exists()
