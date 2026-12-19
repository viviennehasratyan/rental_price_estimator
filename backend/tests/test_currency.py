"""Exchange-rate service: parsing, validation, refresh, cache and fallback.

No test here reaches the network. The Central Bank is stubbed, so a failing
build means our code changed, not that Yerevan is offline.
"""

import json
import sys
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml-engine"))

from app import currency as currency_module  # noqa: E402
from app.currency import CurrencyService, RateUnavailable, _parse_rate, _validate  # noqa: E402

SOAP_USD = """<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
 <soap:Body><ExchangeRatesLatestByISOResponse xmlns="http://www.cba.am/">
  <ExchangeRatesLatestByISOResult>
   <CurrentDate>2026-12-14T00:00:00</CurrentDate>
   <PreviousAvailableDate>2026-12-11T00:00:00</PreviousAvailableDate>
   <Rates><ExchangeRate><ISO>USD</ISO><Amount>1</Amount><Rate>359.29</Rate>
   <Difference>0.09</Difference></ExchangeRate></Rates>
  </ExchangeRatesLatestByISOResult></ExchangeRatesLatestByISOResponse></soap:Body></soap:Envelope>"""

# The bank quotes some currencies per 10 or per 100 units.
SOAP_JPY = SOAP_USD.replace("<ISO>USD</ISO><Amount>1</Amount><Rate>359.29</Rate>",
                            "<ISO>JPY</ISO><Amount>10</Amount><Rate>22.184</Rate>")


def test_parses_rate_and_effective_date():
    rate, effective = _parse_rate(SOAP_USD, "USD")
    assert rate == pytest.approx(359.29)
    assert effective == "2026-12-14"


def test_divides_by_quoted_amount():
    rate, _ = _parse_rate(SOAP_JPY, "JPY")
    assert rate == pytest.approx(2.2184)


def test_missing_currency_is_an_error():
    with pytest.raises(ValueError):
        _parse_rate(SOAP_USD, "EUR")


@pytest.mark.parametrize("bad", [0, -5, 1e9, float("nan"), float("inf")])
def test_implausible_rates_are_rejected(bad):
    with pytest.raises(ValueError):
        _validate(bad)


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    """Never touch the real cache file from a test run."""
    monkeypatch.setattr(currency_module, "CACHE_FILE", str(tmp_path / "rate.json"))
    return tmp_path / "rate.json"


def stub_fetch(monkeypatch, value=(359.29, "2026-12-14")):
    calls = {"n": 0}

    def fake(*_args, **_kwargs):
        calls["n"] += 1
        return value

    monkeypatch.setattr(currency_module, "fetch_rate", fake)
    return calls


def stub_outage(monkeypatch):
    def fake(*_args, **_kwargs):
        raise urllib.error.URLError("simulated outage")

    monkeypatch.setattr(currency_module, "fetch_rate", fake)


def test_live_snapshot_reports_source_and_date(monkeypatch):
    stub_fetch(monkeypatch)
    snap = CurrencyService().snapshot()
    assert snap.status == "live"
    assert snap.amd_per_usd == pytest.approx(359.29)
    assert snap.source == "Central Bank of Armenia"
    assert snap.effective_date == "2026-12-14"
    assert snap.is_fresh


def test_rate_is_cached_between_reads(monkeypatch):
    calls = stub_fetch(monkeypatch)
    service = CurrencyService(refresh_seconds=900)
    for _ in range(5):
        service.snapshot()
    assert calls["n"] == 1, "a cached rate must not hit the bank on every read"


def test_expired_cache_triggers_one_refresh(monkeypatch):
    calls = stub_fetch(monkeypatch)
    service = CurrencyService(refresh_seconds=0)
    service.snapshot()
    service.snapshot()
    assert calls["n"] == 2


def test_falls_back_to_last_successful_rate(monkeypatch):
    stub_fetch(monkeypatch)
    service = CurrencyService(refresh_seconds=900)
    assert service.snapshot().status == "live"
    # The window expires and the bank is now unreachable.
    service.refresh_seconds = 0
    stub_outage(monkeypatch)
    snap = service.snapshot()
    assert snap.status == "cached"
    assert snap.amd_per_usd == pytest.approx(359.29), "the last good rate must survive an outage"
    assert "could not be reached" in snap.detail


def test_falls_back_to_dataset_rate_when_never_reached(monkeypatch):
    stub_outage(monkeypatch)
    service = CurrencyService()
    service.set_dataset_fallback(385.0, "2026-12-04")
    snap = service.snapshot()
    assert snap.status == "dataset"
    assert snap.amd_per_usd == pytest.approx(385.0)
    assert snap.effective_date == "2026-12-04"
    assert snap.is_fresh is False


def test_no_rate_at_all_is_reported_not_guessed(monkeypatch):
    stub_outage(monkeypatch)
    service = CurrencyService()
    assert service.snapshot() is None
    with pytest.raises(RateUnavailable):
        service.to_amd(500, "USD")


def test_implausible_dataset_rate_is_ignored(monkeypatch):
    stub_outage(monkeypatch)
    service = CurrencyService()
    service.set_dataset_fallback(0.0001, "2026-12-04")
    assert service.snapshot() is None


def test_usd_is_converted_amd_is_left_alone(monkeypatch):
    stub_fetch(monkeypatch)
    service = CurrencyService()
    assert service.to_amd(500, "USD") == pytest.approx(500 * 359.29)
    assert service.to_amd(500, "AMD") == 500.0


def test_round_trip_does_not_drift(monkeypatch):
    """Switching currency repeatedly must not walk the user's amount away."""
    stub_fetch(monkeypatch)
    service = CurrencyService()
    rate = service.rate()
    amount_amd = 450_000.0
    for _ in range(50):
        amount_amd = (amount_amd / rate) * rate
    assert amount_amd == pytest.approx(450_000.0, rel=1e-9)


# --------------------------------------------------------------- persistence
def test_successful_fetch_is_written_to_disk(monkeypatch, isolated_cache):
    stub_fetch(monkeypatch)
    CurrencyService().snapshot()
    saved = json.loads(isolated_cache.read_text())
    assert saved["amd_per_usd"] == pytest.approx(359.29)
    assert saved["effective_date"] == "2026-12-14"
    assert saved["iso"] == "USD"


def test_rate_survives_a_restart_during_an_outage(monkeypatch, isolated_cache):
    """A restart while the bank is down must not drop to the dataset rate."""
    stub_fetch(monkeypatch)
    CurrencyService().snapshot()  # first run fetches and persists

    stub_outage(monkeypatch)
    restarted = CurrencyService()  # a fresh process, bank still unreachable
    restarted.set_dataset_fallback(385.0, "2026-12-04")
    snap = restarted.snapshot()
    assert snap.status == "cached"
    assert snap.amd_per_usd == pytest.approx(359.29), "the persisted bank rate beats the dataset rate"
    assert "restart" in snap.detail.lower()


def test_persisted_rate_is_refreshed_when_the_bank_returns(monkeypatch, isolated_cache):
    stub_fetch(monkeypatch)
    CurrencyService().snapshot()
    stub_fetch(monkeypatch, value=(361.5, "2026-12-15"))
    restarted = CurrencyService(refresh_seconds=0)
    snap = restarted.snapshot()
    assert snap.amd_per_usd == pytest.approx(361.5)
    assert snap.effective_date == "2026-12-15"


def test_a_corrupt_cache_file_is_ignored(monkeypatch, isolated_cache):
    isolated_cache.write_text("{not json at all")
    stub_outage(monkeypatch)
    service = CurrencyService()
    service.set_dataset_fallback(385.0, "2026-12-04")
    assert service.snapshot().status == "dataset"


def test_an_implausible_cached_rate_is_ignored(monkeypatch, isolated_cache):
    isolated_cache.write_text(json.dumps({
        "iso": "USD", "amd_per_usd": 4.2, "effective_date": "2026-12-14",
        "fetched_at": datetime.now(timezone.utc).isoformat()}))
    stub_outage(monkeypatch)
    assert CurrencyService().snapshot() is None


def test_a_very_old_cached_rate_is_discarded(monkeypatch, isolated_cache):
    isolated_cache.write_text(json.dumps({
        "iso": "USD", "amd_per_usd": 359.29, "effective_date": "2025-01-01",
        "fetched_at": (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()}))
    stub_outage(monkeypatch)
    service = CurrencyService()
    service.set_dataset_fallback(385.0, "2026-12-04")
    assert service.snapshot().status == "dataset"


def test_persistence_can_be_turned_off(monkeypatch, isolated_cache):
    stub_fetch(monkeypatch)
    CurrencyService(cache_file="").snapshot()
    assert not isolated_cache.exists()


def test_an_unwritable_cache_path_does_not_break_the_rate(monkeypatch):
    stub_fetch(monkeypatch)
    service = CurrencyService(cache_file="/proc/definitely/not/writable/rate.json")
    assert service.snapshot().amd_per_usd == pytest.approx(359.29)
