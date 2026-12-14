"""The one place the application learns what a US dollar is worth in dram.

Source of truth is the Central Bank of Armenia's own service,
``https://api.cba.am/exchangerates.asmx`` (SOAP; the plain HTTP GET binding is
disabled on that host). The bank publishes one official rate per business day,
so a 15-minute refresh is about noticing a new publication and recovering from
a failed call, not about intraday movement. The effective date is reported next
to the rate so nobody mistakes a Friday rate read on Sunday for a Sunday rate.

What this module deliberately does NOT do:

* It never touches stored prices. Listings, price history and the model's
  training target are AMD and stay AMD. A rate that moves must never restate
  what a landlord asked last month.
* It never converts twice. Callers convert from AMD once, for display or for
  comparing a figure the user typed. There is no AMD -> USD -> AMD round trip
  to accumulate rounding error in.

Fallback order, each step reported honestly to the caller:

1. ``live``     a rate fetched from the bank within the refresh window
2. ``cached``   the last rate successfully fetched, including one restored from
                disk after a restart
3. ``dataset``  the historical reference rate carried by the cleaned data
4. ``unavailable``  no rate at all; the app stays in AMD rather than guessing

The last good rate is written to disk, so a container restart during a bank
outage resumes from the real rate instead of dropping to the dataset reference.

Only the standard library is used, so the Docker image gains no dependency.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

log = logging.getLogger("rentscope.currency")

CBA_ENDPOINT = os.getenv("CBA_ENDPOINT", "https://api.cba.am/exchangerates.asmx")
CBA_NAMESPACE = "http://www.cba.am/"
REFRESH_SECONDS = max(1, int(os.getenv("EXCHANGE_RATE_REFRESH_SECONDS", "900")))  # 15 minutes
TIMEOUT_SECONDS = float(os.getenv("EXCHANGE_RATE_TIMEOUT_SECONDS", "6"))
RETRIES = int(os.getenv("EXCHANGE_RATE_RETRIES", "2"))

# A published USD rate outside this band is a parsing or upstream fault, not a
# market move: the dram has never been near either edge. Rejecting it keeps a
# corrupt number from reaching the UI.
RATE_MIN = float(os.getenv("EXCHANGE_RATE_MIN", "100"))
RATE_MAX = float(os.getenv("EXCHANGE_RATE_MAX", "1000"))

# Where the last good rate survives a restart. Set EXCHANGE_RATE_CACHE_FILE to
# an empty string to turn persistence off.
_CACHE_DEFAULT = str(Path(tempfile.gettempdir()) / "rentscope_exchange_rate.json")
CACHE_FILE = os.getenv("EXCHANGE_RATE_CACHE_FILE", _CACHE_DEFAULT)
# A rate older than this is not worth restoring; the dataset reference is at
# least honest about being historical.
MAX_CACHE_AGE_SECONDS = float(os.getenv("EXCHANGE_RATE_MAX_CACHE_AGE_SECONDS", str(30 * 24 * 3600)))

_SOAP_TEMPLATE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' xmlns:xsd="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    '<soap:Body><ExchangeRatesLatestByISO xmlns="{ns}"><ISO>{iso}</ISO>'
    '</ExchangeRatesLatestByISO></soap:Body></soap:Envelope>'
)


class RateUnavailable(RuntimeError):
    """No usable exchange rate from any source."""


@dataclass(frozen=True)
class RateSnapshot:
    """One rate, with everything the UI needs to say where it came from."""

    amd_per_usd: float
    source: str                 # human-readable provider
    status: str                 # live | cached | dataset
    effective_date: str | None  # the date the rate is official for (YYYY-MM-DD)
    fetched_at: str | None      # when this process last read it (ISO 8601)
    age_seconds: float | None   # since fetched_at
    is_fresh: bool              # fetched within two refresh windows
    detail: str | None = None   # why a fallback is in use

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_rate(xml_text: str, iso: str) -> tuple[float, str | None]:
    """Pull (rate, effective date) out of the bank's SOAP envelope."""
    root = ElementTree.fromstring(xml_text)
    ns = {"cba": CBA_NAMESPACE}
    current = root.find(".//cba:CurrentDate", ns)
    effective = None
    if current is not None and current.text:
        try:
            effective = datetime.fromisoformat(current.text).date().isoformat()
        except ValueError:
            effective = None

    for entry in root.findall(".//cba:ExchangeRate", ns):
        code = entry.findtext("cba:ISO", default="", namespaces=ns).strip().upper()
        if code != iso.upper():
            continue
        rate_text = entry.findtext("cba:Rate", default="", namespaces=ns)
        amount_text = entry.findtext("cba:Amount", default="1", namespaces=ns)
        rate, amount = float(rate_text), float(amount_text or 1)
        if amount <= 0:
            raise ValueError(f"{iso}: non-positive Amount {amount_text!r}")
        # The bank quotes some currencies per 10 or per 100 units.
        return rate / amount, effective
    raise ValueError(f"{iso} is not in the published table")


def _validate(rate: float) -> float:
    if not (rate == rate) or rate in (float("inf"), float("-inf")):
        raise ValueError("rate is not a finite number")
    if not (RATE_MIN <= rate <= RATE_MAX):
        raise ValueError(f"rate {rate:g} is outside the plausible band {RATE_MIN:g}-{RATE_MAX:g}")
    return float(rate)


def fetch_rate(iso: str = "USD", endpoint: str | None = None,
               timeout: float | None = None) -> tuple[float, str | None]:
    """One validated rate straight from the bank. Raises on any problem."""
    body = _SOAP_TEMPLATE.format(ns=CBA_NAMESPACE, iso=iso.upper()).encode("utf-8")
    request = urllib.request.Request(
        endpoint or CBA_ENDPOINT,
        data=body,
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{CBA_NAMESPACE}ExchangeRatesLatestByISO"',
            "Content-Length": str(len(body)),
            "User-Agent": "RentScope/1.0 (+https://github.com/viviennehasratyan/rental_price_estimator)",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout or TIMEOUT_SECONDS) as response:
        payload = response.read().decode("utf-8", errors="replace")
    rate, effective = _parse_rate(payload, iso)
    return _validate(rate), effective


class CurrencyService:
    """Process-wide holder of the current rate.

    Reading is cheap and never blocks on the network once a rate is held: a
    refresh is attempted only when the cached rate is older than the refresh
    window, and a failed refresh keeps serving the last good value.
    """

    def __init__(self, iso: str = "USD", refresh_seconds: int = REFRESH_SECONDS,
                 cache_file: str | None = None):
        self.iso = iso
        self.refresh_seconds = refresh_seconds
        self.cache_file = CACHE_FILE if cache_file is None else cache_file
        self._lock = threading.Lock()
        self._rate: float | None = None
        self._effective: str | None = None
        self._fetched_monotonic: float | None = None
        self._fetched_at: datetime | None = None
        self._last_error: str | None = None
        self._restored = False
        self._dataset_rate: float | None = None
        self._dataset_date: str | None = None
        self._load_persisted()

    # ------------------------------------------------------------ persistence
    def _load_persisted(self) -> None:
        """Restore the last good rate written by an earlier run, if it is sane."""
        if not self.cache_file:
            return
        try:
            raw = json.loads(Path(self.cache_file).read_text())
            rate = _validate(float(raw["amd_per_usd"]))
            fetched_at = datetime.fromisoformat(raw["fetched_at"])
            if fetched_at.tzinfo is None:
                fetched_at = fetched_at.replace(tzinfo=timezone.utc)
            if raw.get("iso", "USD") != self.iso:
                return
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            log.warning("Ignoring unusable exchange-rate cache %s: %s", self.cache_file, exc)
            return

        age = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        if age < 0 or age > MAX_CACHE_AGE_SECONDS:
            log.info("Discarding exchange-rate cache aged %.0f s", age)
            return
        self._rate = rate
        self._effective = raw.get("effective_date")
        self._fetched_at = fetched_at
        # Encode the real elapsed time, so an expired cache refreshes at once.
        self._fetched_monotonic = time.monotonic() - age
        self._restored = True
        log.info("Restored %s/AMD = %s from cache (age %.0f s)", self.iso, rate, age)

    def _persist(self) -> None:
        """Write the rate out atomically; a failure here never breaks a request."""
        if not self.cache_file or self._rate is None or self._fetched_at is None:
            return
        payload = {"iso": self.iso, "amd_per_usd": self._rate,
                   "effective_date": self._effective,
                   "fetched_at": self._fetched_at.isoformat(),
                   "source": "Central Bank of Armenia"}
        target = Path(self.cache_file)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False,
                                             prefix=target.name + ".", suffix=".tmp") as handle:
                json.dump(payload, handle)
                temp_name = handle.name
            os.replace(temp_name, target)
        except OSError as exc:
            log.warning("Could not write exchange-rate cache %s: %s", self.cache_file, exc)

    # ----------------------------------------------------------- dataset tier
    def set_dataset_fallback(self, rate: float | None, as_of: str | date | None = None) -> None:
        """Register the historical reference rate carried by the cleaned data.

        This is the last resort for *display* only. It is also the rate the
        stored AMD prices were built with, so it is never used to restate them.
        """
        if rate is None:
            return
        try:
            self._dataset_rate = _validate(float(rate))
        except (TypeError, ValueError) as exc:
            log.warning("Ignoring implausible dataset exchange rate %r: %s", rate, exc)
            return
        if isinstance(as_of, date):
            as_of = as_of.isoformat()
        self._dataset_date = str(as_of) if as_of else None

    # --------------------------------------------------------------- refresh
    def refresh(self, force: bool = False) -> bool:
        """Try the bank. Returns True when a new rate was stored."""
        with self._lock:
            if not force and not self._needs_refresh():
                return False
        last_exc: Exception | None = None
        for attempt in range(1, RETRIES + 1):
            try:
                rate, effective = fetch_rate(self.iso)
            except (urllib.error.URLError, OSError, ValueError, ElementTree.ParseError) as exc:
                last_exc = exc
                log.warning("CBA rate fetch attempt %d/%d failed: %s", attempt, RETRIES, exc)
                continue
            with self._lock:
                self._rate = rate
                self._effective = effective
                self._fetched_monotonic = time.monotonic()
                self._fetched_at = datetime.now(timezone.utc)
                self._last_error = None
                self._restored = False
                self._persist()
            log.info("CBA rate %s/AMD = %s (effective %s)", self.iso, rate, effective)
            return True
        with self._lock:
            self._last_error = str(last_exc) if last_exc else "unknown error"
        return False

    def _needs_refresh(self) -> bool:
        if self._rate is None or self._fetched_monotonic is None:
            return True
        # A rate restored from disk has not been confirmed by this run yet, so
        # the first read still asks the bank.
        if self._restored:
            return True
        return (time.monotonic() - self._fetched_monotonic) >= self.refresh_seconds

    # ---------------------------------------------------------------- reading
    def snapshot(self) -> RateSnapshot | None:
        """The rate in force, or None when every source has failed."""
        with self._lock:
            needs = self._needs_refresh()
        if needs and not getattr(self, "scheduled", False):
            self.refresh()

        with self._lock:
            if (self._rate is not None and self._fetched_monotonic is not None
                    and time.monotonic() - self._fetched_monotonic <= MAX_CACHE_AGE_SECONDS):
                age = time.monotonic() - self._fetched_monotonic

                # "live" means this run read it from the bank. A value restored
                # from disk is reported as cached until that happens.
                live = age < self.refresh_seconds and self._last_error is None and not self._restored
                return RateSnapshot(
                    amd_per_usd=self._rate,
                    source="Central Bank of Armenia",
                    status="live" if live else "cached",
                    effective_date=self._effective,
                    fetched_at=self._fetched_at.isoformat() if self._fetched_at else None,
                    age_seconds=round(age, 1),
                    is_fresh=age < 2 * self.refresh_seconds,
                    detail=None if live else self._stale_detail(age),
                )
            if self._dataset_rate is not None:
                return RateSnapshot(
                    amd_per_usd=self._dataset_rate,
                    source=getattr(self, "dataset_source", "Historical dataset reference rate"),
                    status="dataset",
                    effective_date=self._dataset_date,
                    fetched_at=None,
                    age_seconds=None,
                    is_fresh=False,
                    detail=("The Central Bank rate is unavailable"
                            + (f" ({self._last_error})" if self._last_error else "")
                            + "; this is the reference rate the stored prices were converted with."),
                )
        return None

    def _stale_detail(self, age: float) -> str:
        minutes = int(age // 60)
        if self._restored:
            return (f"Restored from the saved rate after a restart ({minutes} minutes old); "
                    "the Central Bank has not been reached yet in this run.")
        reason = f" ({self._last_error})" if self._last_error else ""
        return (f"The Central Bank could not be reached at the last attempt{reason}; "
                f"showing the rate read {minutes} minutes ago.")

    def rate(self) -> float | None:
        snap = self.snapshot()
        return snap.amd_per_usd if snap else None

    def to_amd(self, amount: float, currency: str) -> float:
        """Convert a figure the user typed into AMD. One conversion, no round trip."""
        if currency.upper() == "AMD":
            return float(amount)
        snap = self.snapshot()
        if snap is None:
            raise RateUnavailable(
                "No AMD/USD exchange rate is available right now, so a USD amount cannot be "
                "converted. Enter the amount in AMD.")
        return float(amount) * snap.amd_per_usd


#: The single instance the API and the market layer share.
currency = CurrencyService()


from .historical import REFERENCE, Rate, resolve  # backward-compatible imports
