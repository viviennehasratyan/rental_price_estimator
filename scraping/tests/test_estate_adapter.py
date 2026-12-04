"""Estate.am adapter, tested on pages saved on 2026-12-02 (contact blocks removed)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from main import main
from scraper.adapters.estate import EstateScraper, price_wording_status
from scraper.http_client import FetchResult
from scraper.models import ListingRecord, split_multi
from scraper.runner import EXIT_ACCESS_NOT_APPROVED, EXIT_OK, run_scraper

FIXTURES = Path(__file__).parent / "fixtures" / "estate"
BASE = "https://www.estate.am"

# Exact price text of the 5 listings the 2026-12-02 run marked partial.
BY_AGREEMENT_CASES = json.loads((FIXTURES / "by_agreement_prices_2026-12-02.json").read_text(encoding="utf-8"))["cases"]
# The price as it appears in the saved listing_1047.html.
PRICE_1047 = '- 360,000 Դ/<span lang="hy">ամիս</span>'


def page(name: str, url: str) -> FetchResult:
    return FetchResult(url, url, 200, (FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def scraper(settings) -> EstateScraper:
    return EstateScraper(settings)


def parse(scraper: EstateScraper, name: str, slug: str) -> ListingRecord:
    url = f"{BASE}/{slug}"
    record = ListingRecord(source="estate.am", listing_url=url, scraped_at="t", external_id=scraper.external_id_from_url(url))
    scraper.parse_listing(page(name, url), record)
    return record


def test_search_page_keeps_only_rental_listings(scraper):
    urls = scraper.extract_listing_urls(page("search_page_1.html", f"{BASE}/x-s619"))
    assert len(urls) == 17  # 20 cards, 3 of them sale listings
    assert all("վարձ" in url for url in urls)
    assert not any("վաճառք" in url for url in urls)


def test_pagination_stops_at_the_last_page(scraper):
    first = page("search_page_1.html", f"{BASE}/x-s619")
    assert scraper.next_page_url(first).endswith("-s620?page=2")
    # The real last page still has a "next" link to page 5; the adapter must ignore it.
    last = page("search_page_4.html", f"{BASE}/x-s620?page=4")
    assert scraper.next_page_url(last) is None


def test_full_listing(scraper):
    r = parse(scraper, "listing_122596.html", "վարձով-2-սենյականոց-բնակարան-աջափնյակում-երևան-d122596")
    assert r.external_id == "122596"
    assert r.title == "Բնակարան, 2 սենյականոց, Աջափնյակ, Երևան"
    assert r.published_at == "Այսօր"  # kept as displayed; not converted to a date
    assert (r.transaction_type, r.rental_period, r.property_type) == ("Վարձակալություն", "ամիս", "Վարձով բնակարաններ")
    assert (r.district, r.address) == ("Աջափնյակ", "Ֆուչիկ 1/3")
    assert (r.rooms, r.bedrooms, r.bathrooms) == (2, 1, 1)
    assert (r.area_value, r.area_unit) == (58, "մ2")
    assert (r.floor, r.total_floors) == (11, 14)
    assert (r.construction_type, r.year_built, r.is_new_build) == ("մոնոլիտ", None, True)
    assert (r.price_status, r.price_amount, r.currency) == ("specified", 340000, "AMD")
    assert r.price_original_text == "Վարձակալություն - 340,000 Դ/ամիս"
    assert r.amenities[:2] == ["Վերելակ", "Դոմոֆոն"] and "Մարզասրահ" not in r.amenities  # unticked items excluded
    assert len(r.images) == 12 and r.images[0].position == 1
    assert r.source_specific["currency_raw"] == "Դ"
    assert r.source_specific["Վիճակը"] == "եվրո վերանորոգված"
    assert r.parse_warnings == []


def test_listing_without_new_build_label_is_not_guessed(scraper):
    r = parse(scraper, "listing_1047.html", "վարձով-1-սենյականոց-բնակարան-փոքր-կենտրոնում-երևան-d1047")
    assert r.published_at == "01 Դեկտեմբեր 2026"
    assert r.is_new_build is None  # no explicit label: unknown, not False
    assert r.bedrooms is None  # shown as "-" on the page
    assert (r.area_value, r.floor, r.total_floors, r.price_amount) == (44, 4, 10, 360000)
    assert r.parse_warnings == []


def test_no_personal_data_is_extracted(scraper):
    r = parse(scraper, "listing_122596.html", "վարձով-2-սենյականոց-բնակարան-աջափնյակում-երևան-d122596")
    text = str(r.to_json_dict())
    assert "+374 55" not in text and "tel:" not in text and "Հասմիկ" not in text


def test_contact_block_is_never_read_even_if_present(scraper):
    html = (FIXTURES / "listing_1047.html").read_text(encoding="utf-8").replace(
        '<div class="lcol">',
        '<div class="contacts"><strong>Անուն</strong><a href="tel:+37499111222">+374 99 111 222</a></div><div class="lcol">',
    )
    url = f"{BASE}/վարձով-x-d1047"
    record = ListingRecord(source="estate.am", listing_url=url, scraped_at="t", external_id="1047")
    scraper.parse_listing(FetchResult(url, url, 200, html), record)
    assert "111 222" not in str(record.to_json_dict()) and "Անուն" not in str(record.to_json_dict())


def test_price_by_agreement_wording(scraper):
    # Seen on 5 of 67 listings in the 2026-12-02 run: "Վարձակալություն - պայման."
    html = (FIXTURES / "listing_1047.html").read_text(encoding="utf-8").replace("360,000 Դ/", "պայման.<!--").replace(
        '<span lang="hy">ամիս</span>', "-->", 1
    )
    url = f"{BASE}/վարձով-x-d1047"
    record = ListingRecord(source="estate.am", listing_url=url, scraped_at="t", external_id="1047")
    scraper.parse_listing(FetchResult(url, url, 200, html), record)
    assert record.price_original_text == "Վարձակալություն - պայման."
    assert (record.price_status, record.price_amount, record.currency) == ("by_agreement", None, None)
    assert record.parse_warnings == []


# ----------------------------------------------- by-agreement price (review item 3)
def listing_1047_with_price(price_html: str) -> str:
    """listing_1047.html with its price replaced, keeping the page's real price-box markup."""
    html = (FIXTURES / "listing_1047.html").read_text(encoding="utf-8")
    assert html.count(PRICE_1047) == 1
    return html.replace(PRICE_1047, price_html)


def parse_html(scraper: EstateScraper, html: str) -> ListingRecord:
    url = f"{BASE}/վարձով-x-d1047"
    record = ListingRecord(source="estate.am", listing_url=url, scraped_at="t", external_id="1047")
    scraper.parse_listing(FetchResult(url, url, 200, html), record)
    return record


def test_fixture_holds_the_five_cases_from_the_run():
    assert [c["external_id"] for c in BY_AGREEMENT_CASES] == ["121214", "118041", "73131", "82205", "49418"]
    assert {c["price_original_text"] for c in BY_AGREEMENT_CASES} == {"Վարձակալություն - պայման."}


@pytest.mark.parametrize("case", BY_AGREEMENT_CASES, ids=lambda case: case["external_id"])
def test_the_five_by_agreement_prices_from_the_run(scraper, case):
    original = case["price_original_text"]
    assert price_wording_status(original) == "by_agreement"
    wording = original.split(" - ", 1)[1]  # "պայման." exactly as displayed
    record = parse_html(scraper, listing_1047_with_price(f"- {wording}"))
    assert record.price_original_text == original  # kept exactly as displayed
    assert record.price_status == "by_agreement"
    assert record.price_amount is None and record.currency is None  # never guessed
    assert record.transaction_type == case["transaction_type"]
    assert record.rental_period is None
    assert record.parse_warnings == [] and not record.has_problems  # not partial


@pytest.mark.parametrize(
    "text",
    [
        "Վարձակալություն - պայման.",  # exact wording of 2026-12-02
        "Վարձակալություն - պայման.",  # non-breaking spaces
        "Վարձակալություն  -   պայման. ",  # extra spaces
        "Վարձակալություն ֊ պայման.",  # Armenian hyphen
        "Վարձակալություն – պայման.",  # en dash
        "Վարձակալություն - պայման։",  # Armenian full stop
        "Վարձակալություն - պայման․",  # one-dot leader (Armenian keyboard)
        "Վարձակալություն - պայման",  # no full stop
        "Վարձակալություն - Պայման.",  # capital letter
        "Վարձակալություն - ​պայման.​",  # zero-width spaces
        "Վարձակալություն - պայմանագրային",
    ],
)
def test_by_agreement_wording_is_found_despite_spacing_and_punctuation(text):
    assert price_wording_status(text) == "by_agreement"


@pytest.mark.parametrize(
    "price_html",
    ["- զանգահարեք", "- պայմանով 300", "-"],  # "call us", "by agreement 300" (no guessing), nothing
)
def test_unknown_price_wording_is_still_a_warning(scraper, price_html):
    record = parse_html(scraper, listing_1047_with_price(price_html))
    assert record.price_status is None and record.price_amount is None and record.currency is None
    assert record.has_problems
    assert record.parse_warnings == [f"price: unexpected format {record.price_original_text!r}"]


def test_amount_after_an_armenian_hyphen_is_read(scraper):
    record = parse_html(scraper, listing_1047_with_price(PRICE_1047.replace("-", "֊", 1)))
    assert (record.price_status, record.price_amount, record.currency, record.rental_period) == (
        "specified", 360000, "AMD", "ամիս"
    )
    assert record.parse_warnings == []


# ------------------------------------------------- offline end-to-end with the runner
SEARCH_PAGE = """<html><head><title>Վարձով բնակարաններ</title></head><body><div id="listing">
<div class="body list"><div class="item"><a class="img" href="/վարձով-x-d1047">x</a></div></div>
</div></body></html>"""


class SavedPagesFetcher:
    """Serves saved pages by URL. No website is contacted."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.requested: list[str] = []

    def is_allowed(self, url: str) -> bool:
        return True

    def fetch(self, url: str) -> FetchResult:
        self.requested.append(url)
        return FetchResult(url, url, 200, self.pages[url])


class OfflineEstate(EstateScraper):
    """The Estate.am adapter as it was before its one-time collection, for offline tests only."""

    one_time_collection_done_on = None


def offline_fetcher(listing_html: str) -> SavedPagesFetcher:
    return SavedPagesFetcher({EstateScraper.START_URL: SEARCH_PAGE, f"{BASE}/վարձով-x-d1047": listing_html})


def test_by_agreement_listing_is_a_success_row_in_csv_and_jsonl(settings, clock):
    fetcher = offline_fetcher(listing_1047_with_price("- պայման."))
    result = run_scraper(OfflineEstate(settings), settings, fetcher=fetcher, now_fn=clock)
    assert result.exit_code == EXIT_OK and all(check.passed for check in result.checks)
    assert (result.stats.records_success, result.stats.records_partial) == (1, 0)

    [row] = list(csv.DictReader(result.files.listings_csv.open(encoding="utf-8-sig", newline="")))
    assert row["source"] == "estate.am"  # source attribution on every row
    assert row["retrieval_status"] == "success"
    assert (row["price_status"], row["price_amount"], row["currency"]) == ("by_agreement", "", "")
    assert row["price_original_text"] == "Վարձակալություն - պայման."
    assert row["parse_warnings"] == ""

    obj = json.loads(result.files.listings_jsonl.read_text(encoding="utf-8"))
    assert obj["price"] == {"status": "by_agreement", "amount": None, "currency": None,
                            "original_text": "Վարձակալություն - պայման."}
    assert obj["retrieval_status"] == "success" and obj["parse_warnings"] == []


def test_partial_estate_record_explains_itself_in_the_csv(settings, clock):
    fetcher = offline_fetcher(listing_1047_with_price("- զանգահարեք"))
    result = run_scraper(OfflineEstate(settings), settings, fetcher=fetcher, now_fn=clock)
    [row] = list(csv.DictReader(result.files.listings_csv.open(encoding="utf-8-sig", newline="")))
    obj = json.loads(result.files.listings_jsonl.read_text(encoding="utf-8"))
    assert row["retrieval_status"] == "partial"
    assert split_multi(row["parse_warnings"]) == obj["parse_warnings"] == [
        "price: unexpected format 'Վարձակալություն - զանգահարեք'"
    ]


# ------------------------------------------------ one-time permission (review item 4)
def test_completed_one_time_collection_cannot_run_again(settings, clock, monkeypatch):
    def forbidden(self):
        raise AssertionError("no request may be prepared after the one-time collection")

    monkeypatch.setattr(EstateScraper, "create_fetcher", forbidden)
    assert EstateScraper.one_time_permission and EstateScraper.one_time_collection_done_on == "2026-12-02"
    result = run_scraper(EstateScraper(settings), settings, now_fn=clock)
    assert result.exit_code == EXIT_ACCESS_NOT_APPROVED
    assert "ONE-TIME" in result.message and "2026-12-02" in result.message
    assert "renewed written permission" in result.message
    assert not (settings.output_dir / "estate").exists()


def test_one_time_source_refuses_a_second_run_on_a_later_day(settings, clock):
    first = run_scraper(OfflineEstate(settings), settings, fetcher=offline_fetcher(listing_1047_with_price("- պայման.")),
                        now_fn=clock)
    assert first.exit_code == EXIT_OK

    # A scheduler starting the same job the next day is refused before any request.
    later = clock().replace(day=clock().day + 1)
    second_fetcher = offline_fetcher(listing_1047_with_price("- պայման."))
    second = run_scraper(OfflineEstate(settings), settings, fetcher=second_fetcher, now_fn=lambda: later)
    assert second.exit_code == EXIT_ACCESS_NOT_APPROVED
    assert first.files.listings_csv.name in second.message
    assert second_fetcher.requested == []


def test_cli_refuses_estate_and_lists_it_as_used(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setattr(EstateScraper, "create_fetcher", lambda self: pytest.fail("no request may be sent"))
    assert main(["--source", "estate", "--limit", "500"]) == EXIT_ACCESS_NOT_APPROVED
    assert main(["--list-sources"]) == 0
    listing = capsys.readouterr().out
    assert "estate     estate.am        NOT APPROVED (one-time permission already used)" in listing
    assert "completed on 2026-12-02" in listing
