"""Plausible monthly rent bounds, shared by the model, the API and the UI.

The bounds are a sanity filter on money, not a market judgement, so they are
expressed in AMD and never recomputed from a live exchange rate. A USD figure
the user types is converted to AMD once, with the rate the API publishes, and
checked here.

HARD bounds sit outside everything the dataset contains, so no real listing and
no sound prediction is rejected. They catch impossible values: a rent typed
without its thousands, a figure inflated a thousandfold, a model extrapolating
far past its training data.

TYPICAL bounds are the 1.5 x IQR fences from the committed data-quality report
(reports/data_quality/outlier_summary_iqr.csv). Values inside the hard bounds
but outside this band are accepted and flagged, never refused: unusual rents
are real, and the Listing Risk page exists to show them.

Every bound can be overridden with an environment variable when the dataset is
replaced.
"""

from __future__ import annotations

import os

RENT_MIN_AMD = float(os.getenv("RENT_MIN_AMD", "30000"))
RENT_MAX_AMD = float(os.getenv("RENT_MAX_AMD", "5000000"))
RENT_TYPICAL_MIN_AMD = float(os.getenv("RENT_TYPICAL_MIN_AMD", "50000"))
RENT_TYPICAL_MAX_AMD = float(os.getenv("RENT_TYPICAL_MAX_AMD", "770000"))


def format_amd(value: float) -> str:
    return f"{value:,.0f} AMD"


def rejection(amount_amd: float | None, label: str = "Monthly rent") -> str | None:
    """Reason the amount cannot be a monthly rent in Yerevan, or None."""
    if amount_amd is None:
        return None
    if amount_amd != amount_amd or amount_amd in (float("inf"), float("-inf")):  # NaN / inf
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
