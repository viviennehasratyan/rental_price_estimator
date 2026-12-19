"""Small, strict helpers that adapters use to turn HTML into field values.

Rule for every helper here: extract, never interpret. If a value cannot be read
without guessing, the helper returns None and the adapter records the original
text in `source_specific` plus a warning.
"""

from __future__ import annotations

import re

from bs4 import Tag

# Symbols that identify one currency without ambiguity. A plain number with no
# symbol never gets a currency (guideline: do not guess).
CURRENCY_SYMBOLS: dict[str, str] = {
    "$": "USD",
    "֏": "AMD",
    "€": "EUR",
    "₽": "RUB",
}

_PLAIN_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# 1,420 or 1 420 000 or 1 420.50 (groups of exactly three digits)
_GROUPED_NUMBER = re.compile(r"\d{1,3}(?:[ ,  ]\d{3})+(?:\.\d+)?")
_GROUP_SEPARATORS = re.compile(r"[ ,  ]")
_FLOOR = re.compile(r"(\d+)\s*/\s*(\d+)")

# Armenian phone numbers: +374 / 00374 / 374 / leading 0, then 8 digits that may
# be split by spaces, dashes, dots or brackets.
_PHONE = re.compile(
    r"\(?(?<!\d)(?:\+374|00374|374|0)[\s\-().]*\d{2}[\s\-().]*\d{2}[\s\-().]*\d{2}[\s\-().]*\d{2}(?!\d)"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def collapse_spaces(text: str | None) -> str | None:
    """Collapse whitespace runs the way a browser does when it displays HTML."""
    if text is None:
        return None
    collapsed = " ".join(text.split())
    return collapsed or None


def element_text(element: Tag | None, separator: str = " ") -> str | None:
    """Visible text of an element on one line, or None if missing or empty.

    separator=" " keeps neighbouring block elements apart ("Rooms 2").
    separator="" joins inline pieces exactly as a browser shows them
    (<span>$</span><span>700</span> is displayed as "$700").
    """
    if element is None:
        return None
    return collapse_spaces(element.get_text(separator))


def multiline_text(element: Tag | None) -> str | None:
    """Text that keeps line breaks (<br>, paragraphs). Used for descriptions."""
    if element is None:
        return None
    for br in element.find_all("br"):
        br.replace_with("\n")
    lines = [" ".join(line.split()) for line in element.get_text().splitlines()]
    text = "\n".join(line for line in lines if line)
    return text or None


def parse_number_lossless(text: str | None) -> int | float | None:
    """Return the number only when `text` is exactly one unambiguous number.

    Allowed: "700", "1,420", "1 420 000", "70.5".
    Returns None for: "4+", "41,5" (decimal comma or thousands?), "10-12", "".
    """
    if text is None:
        return None
    value = text.strip()
    if _PLAIN_NUMBER.fullmatch(value):
        pass
    elif _GROUPED_NUMBER.fullmatch(value):
        value = _GROUP_SEPARATORS.sub("", value)
    else:
        return None
    return float(value) if "." in value else int(value)


def parse_int_lossless(text: str | None) -> int | None:
    number = parse_number_lossless(text)
    return number if isinstance(number, int) else None


def split_floor(text: str | None) -> tuple[int | None, int | None]:
    """'10/10' -> (10, 10). Anything else -> (None, None)."""
    if text is None:
        return None, None
    match = _FLOOR.fullmatch(text.strip())
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def currency_from_symbol(symbol: str | None) -> str | None:
    if symbol is None:
        return None
    return CURRENCY_SYMBOLS.get(symbol.strip())


def redact_contacts(text: str) -> tuple[str, int, int]:
    """Replace phone numbers and emails. Returns (new_text, phones, emails)."""
    text, emails = _EMAIL.subn("[EMAIL]", text)
    text, phones = _PHONE.subn("[PHONE]", text)
    return text, phones, emails
