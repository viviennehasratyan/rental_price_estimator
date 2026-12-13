"""One authoritative AMD/USD rate for the whole API.

Every price the app stores, models and returns is in AMD. USD is a display and
input convenience, so exactly one rate is used per response: the rate carried by
the data itself when the dataset has USD-priced listings, and the cleaning
pipeline's reference rate otherwise.

Before this module each endpoint derived its own rate, and endpoints that
derived none (district tables, distributions) could not be converted at all,
which is why parts of the UI stayed in AMD while others switched.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import config


@dataclass(frozen=True)
class Rate:
    """The AMD/USD rate used for one snapshot of the data."""

    amd_per_usd: float
    source: str
    as_of: str

    def to_amd(self, amount: float, currency: str) -> float:
        """Convert a user-entered amount into AMD."""
        if currency == "AMD":
            return float(amount)
        if currency == "USD":
            return float(amount) * self.amd_per_usd
        raise ValueError(f"Unsupported currency: {currency}")

    def from_amd(self, amount_amd: float, currency: str) -> float:
        """Convert an AMD amount into the currency asked for."""
        if currency == "AMD":
            return float(amount_amd)
        if currency == "USD":
            return float(amount_amd) / self.amd_per_usd
        raise ValueError(f"Unsupported currency: {currency}")

    def payload(self) -> dict:
        return {"amd_per_usd": self.amd_per_usd, "source": self.source, "as_of": self.as_of}


REFERENCE = Rate(
    amd_per_usd=config.REFERENCE_AMD_PER_USD,
    source="reference rate used by the cleaning pipeline",
    as_of=config.REFERENCE_RATE_DATE,
)


def resolve(frame: pd.DataFrame) -> Rate:
    """The rate for this snapshot.

    Prefer the median rate stored with the USD-priced listings, so displayed
    USD figures match the data. Sources whose prices were already converted to
    AMD upstream carry no original currency, so the dataset can hold no USD
    rows at all; the reference rate then keeps conversion working instead of
    disabling USD across the app.
    """
    if "currency_original" in frame.columns and "exchange_rate" in frame.columns:
        rates = pd.to_numeric(
            frame.loc[frame["currency_original"].eq("USD"), "exchange_rate"], errors="coerce"
        ).dropna()
        lo, hi = config.PLAUSIBLE_USD_RATE_AMD
        rates = rates[(rates >= lo) & (rates <= hi)]  # a corrupt row must not poison the rate
        if len(rates):
            observed = frame.loc[rates.index, "exchange_rate_date"] if "exchange_rate_date" in frame else None
            as_of = config.REFERENCE_RATE_DATE
            if observed is not None and observed.notna().any():
                as_of = str(pd.to_datetime(observed.dropna()).max().date())
            return Rate(
                amd_per_usd=float(rates.median()),
                source=f"median rate stored with {len(rates)} USD-priced listings",
                as_of=as_of,
            )
    return REFERENCE
