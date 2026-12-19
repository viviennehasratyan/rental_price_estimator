 
import re
from typing import Any


def parse_price(value: Any) -> int | None:
    """Convert a rental price into a positive integer."""
    if value is None:
        return None

    text = str(value).strip()

    # Detect negative numeric values before removing formatting.
    if re.search(r"-\s*\d", text):
        raise ValueError("Price must be positive")

    digits = re.sub(r"[^\d]", "", text)

    if not digits:
        return None

    price = int(digits)

    if price <= 0:
        raise ValueError("Price must be positive")

    return price



def parse_currency(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip().upper()

    if "AMD" in text or "֏" in text or "ԴՐԱՄ" in text:
        return "AMD"

    if "USD" in text or "$" in text:
        return "USD"

    return None



def parse_area(value: Any) -> float | None:
    """Extract a positive property area in square meters."""
    if value is None:
        return None

    text = str(value).strip()
    match = re.search(r"-?\d+(?:[.,]\d+)?", text)

    if not match:
        return None

    area = float(match.group().replace(",", "."))

    if area <= 0:
        raise ValueError("Area must be positive")

    return area


def parse_integer(value: Any) -> int | None:
    """Extract an integer from a text value."""
    if value is None:
        return None

    match = re.search(r"\d+", str(value))

    if not match:
        return None

    return int(match.group())
