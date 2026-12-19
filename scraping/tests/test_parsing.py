"""Parsing helpers: extract exactly, never guess."""

from __future__ import annotations

import re

import pytest
from bs4 import BeautifulSoup

from scraper.models import join_multi, split_multi
from scraper.parsing import (
    currency_from_symbol,
    element_text,
    multiline_text,
    parse_int_lossless,
    parse_number_lossless,
    redact_contacts,
    split_floor,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("700", 700),
        ("1,420", 1420),
        ("1 420 000", 1420000),
        ("70.5", 70.5),
        (" 41 ", 41),
        ("4+", None),
        ("41,5", None),  # decimal comma or thousands separator? Ambiguous, so None.
        ("1,42", None),
        ("10-12", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_number_lossless(text, expected):
    assert parse_number_lossless(text) == expected


def test_parse_int_lossless_rejects_decimals():
    assert parse_int_lossless("3") == 3
    assert parse_int_lossless("70.5") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("10/10", (10, 10)), (" 5 / 9 ", (5, 9)), ("Նկուղ/5", (None, None)), ("5", (None, None)), (None, (None, None))],
)
def test_split_floor(text, expected):
    assert split_floor(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Զանգահարեք 091 12 34 56",
        "tel: +374 91 123456",
        "(010) 55-55-55",
        "+37477123456",
        "00374 93 11 22 33",
    ],
)
def test_redact_contacts_replaces_phone_numbers(text):
    redacted, phones, emails = redact_contacts(text)
    assert (phones, emails) == (1, 0)
    assert "[PHONE]" in redacted
    assert re.search(r"\d{4}", redacted.replace(" ", "").replace("-", "")) is None


def test_redact_contacts_leaves_prices_years_and_floors_alone():
    text = "Գինը 350,000 դրամ, կառուցված 2018 թ., հարկ 5/9, 0.5 կմ մետրոյից, ID 162595"
    assert redact_contacts(text) == (text, 0, 0)


def test_redact_contacts_replaces_email():
    redacted, phones, emails = redact_contacts("գրեք owner.name+rent@mail.am")
    assert (redacted, phones, emails) == ("գրեք [EMAIL]", 0, 1)


def test_element_text_and_multiline_text():
    soup = BeautifulSoup("<div id='a'>  Վարձ <b>2</b>\n սենյակ </div><div id='b'>Տող 1<br>Տող  2</div>", "lxml")
    assert element_text(soup.select_one("#a")) == "Վարձ 2 սենյակ"
    assert multiline_text(soup.select_one("#b")) == "Տող 1\nՏող 2"
    assert element_text(None) is None


def test_currency_only_from_known_symbols():
    assert currency_from_symbol("$") == "USD"
    assert currency_from_symbol("֏") == "AMD"
    assert currency_from_symbol("դր.") is None  # unknown wording is not guessed


def test_multi_value_round_trip_with_delimiter_and_backslash():
    values = ["a|b", "c\\d", "", "Վերելակ"]
    assert split_multi(join_multi(values)) == values
    assert split_multi("") == []
