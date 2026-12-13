"""Plausible monthly rent bounds, shared by the model and the API.

The numbers come from the dataset the app serves - 14,949 Yerevan rental
listings in the team's PostgreSQL database - as summarised in the committed
exploratory reports:

    reports/exploratory_analysis/price_statistics_by_source.csv
        observed monthly rents   45,000 - 3,598,400 AMD
    reports/data_quality/outlier_summary_iqr.csv
        1.5 x IQR fences         50,000 -   770,000 AMD (1,291 listings outside)

HARD bounds sit outside everything observed, so no real listing or sound
prediction is rejected: the floor is about a third below the cheapest listing,
the ceiling about 1.4x the most expensive one. They catch impossible values -
a rent typed without its thousands, a price inflated a thousandfold, a model
extrapolating far past its training data - and nothing else.

TYPICAL bounds are the IQR fences. Values inside the hard bounds but outside
this band are accepted and flagged, never refused: unusual rents are real and
the Listing Risk page exists to show them.

Both can be overridden with environment variables when the dataset is replaced.
"""

from __future__ import annotations

import os

RENT_MIN_AMD = float(os.getenv("RENT_MIN_AMD", "30000"))
RENT_MAX_AMD = float(os.getenv("RENT_MAX_AMD", "5000000"))
RENT_TYPICAL_MIN_AMD = float(os.getenv("RENT_TYPICAL_MIN_AMD", "50000"))
RENT_TYPICAL_MAX_AMD = float(os.getenv("RENT_TYPICAL_MAX_AMD", "770000"))

_AMD = "{:,.0f}"


def format_amd(value: float) -> str:
    return f"{_AMD.format(value)} AMD"


def rejection(amount_amd: float | None, label: str = "Monthly rent") -> str | None:
    """Reason the amount cannot be a monthly rent in Yerevan, or None."""
    if amount_amd is None:
        return None
    if not (amount_amd == amount_amd) or amount_amd in (float("inf"), float("-inf")):  # NaN / inf
        return f"{label} is not a usable number."
    if amount_amd < RENT_MIN_AMD:
        return (f"{label} {format_amd(amount_amd)} is below the lowest plausible monthly rent "
                f"({format_amd(RENT_MIN_AMD)}). Check whether the amount is missing its thousands, "
                "or whether the currency is right.")
    if amount_amd > RENT_MAX_AMD:
        return (f"{label} {format_amd(amount_amd)} is above the highest plausible monthly rent "
                f"({format_amd(RENT_MAX_AMD)}). Check the amount and the currency.")
    return None


def warning(amount_amd: float | None, label: str = "Monthly rent") -> str | None:
    """Note that an accepted amount sits outside the usual market band, or None."""
    if amount_amd is None or rejection(amount_amd, label) is not None:
        return None
    if amount_amd < RENT_TYPICAL_MIN_AMD or amount_amd > RENT_TYPICAL_MAX_AMD:
        return (f"{label} {format_amd(amount_amd)} is outside the usual range for Yerevan "
                f"({format_amd(RENT_TYPICAL_MIN_AMD)} to {format_amd(RENT_TYPICAL_MAX_AMD)}); "
                "the figures still apply, but few listings sit there.")
    return None


def clamp(amount_amd: float) -> float:
    """Hold a value inside the hard bounds. Only for interval edges."""
    return min(max(float(amount_amd), RENT_MIN_AMD), RENT_MAX_AMD)


def payload() -> dict:
    """The limits, for the API to publish so the UI validates the same way."""
    return {
        "rent_min_amd": RENT_MIN_AMD,
        "rent_max_amd": RENT_MAX_AMD,
        "rent_typical_min_amd": RENT_TYPICAL_MIN_AMD,
        "rent_typical_max_amd": RENT_TYPICAL_MAX_AMD,
    }
