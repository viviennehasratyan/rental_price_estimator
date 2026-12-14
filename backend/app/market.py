"""Market dataset access and statistics, computed from the team's PostgreSQL data."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .currency import currency
from rentscope_ml.data import load_from_csv, load_from_database, prepare_market_frame

log = logging.getLogger("rentscope.market")


class DataUnavailable(RuntimeError):
    pass


@dataclass
class Snapshot:
    frame: pd.DataFrame
    loaded_at: float
    usd_rate: float | None
    raw_rows: int


class MarketData:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snap: Snapshot | None = None
        self.last_error: str | None = None

    def snapshot(self) -> Snapshot:
        with self._lock:
            fresh = self._snap and time.time() - self._snap.loaded_at < config.MARKET_CACHE_SECONDS
            if fresh:
                return self._snap
            try:
                if config.MARKET_DATA_SOURCE == "csv":
                    raw = load_from_csv(config.MARKET_CSV)
                else:
                    raw = load_from_database()
                frame = prepare_market_frame(raw)
                # The rate stored with the data is the one the AMD prices were
                # built with. It is history, not today's rate: it is handed to
                # the currency service only as the last-resort fallback, and it
                # never restates a stored price.
                usd = frame.loc[frame["currency_original"].eq("USD"), "exchange_rate"].dropna()
                dataset_rate = float(usd.median()) if len(usd) else None
                as_of = None
                if "exchange_rate_date" in frame.columns:
                    dates = pd.to_datetime(frame["exchange_rate_date"], errors="coerce").dropna()
                    as_of = dates.max().date().isoformat() if len(dates) else None
                currency.set_dataset_fallback(dataset_rate, as_of)
                self._snap = Snapshot(frame, time.time(), dataset_rate, len(raw))
                self.last_error = None
                log.info("Loaded %s market rows (%s raw)", len(frame), len(raw))
            except Exception as exc:  # keep serving the last good copy if there is one
                self.last_error = str(exc).splitlines()[0]
                log.error("Market data load failed: %s", self.last_error)
                if self._snap is None:
                    raise DataUnavailable("The rental dataset is not reachable right now.") from exc
            return self._snap


market = MarketData()


def apply_filters(df: pd.DataFrame, rooms: str | None = None, min_area: float | None = None,
                  max_area: float | None = None) -> pd.DataFrame:
    out = df
    if rooms:
        if rooms == "4+":
            out = out[out["rooms"] >= 4]
        else:
            out = out[out["rooms"] == float(rooms)]
    if min_area is not None:
        out = out[out["area_sqm"] >= min_area]
    if max_area is not None:
        out = out[out["area_sqm"] <= max_area]
    return out


def summary(df: pd.DataFrame) -> dict:
    n = int(len(df))
    if n == 0:
        return {"listings": 0}
    return {
        "listings": n,
        "median_rent_amd": float(df["price_amd"].median()),
        "mean_rent_amd": float(df["price_amd"].mean()),
        "median_rent_per_sqm_amd": float(df["price_per_sqm"].median()),
        "median_area_sqm": float(df["area_sqm"].median()),
        "p25_rent_amd": float(df["price_amd"].quantile(0.25)),
        "p75_rent_amd": float(df["price_amd"].quantile(0.75)),
    }


def district_table(df: pd.DataFrame, all_districts: list[str]) -> list[dict]:
    rows = []
    for name in all_districts:
        sub = df[df["district"] == name]
        s = summary(sub)
        s["district"] = name
        s["sufficient"] = s["listings"] >= config.MIN_DISTRICT_RECORDS
        rows.append(s)
    return rows


def histogram(values: pd.Series, bins: int = 24, clip_quantile: float = 0.98) -> list[dict]:
    """Histogram of the bulk of the distribution; the top 2% are counted in the
    last bin so a few extreme listings do not flatten the chart."""
    v = values.dropna()
    if v.empty:
        return []
    hi = float(v.quantile(clip_quantile))
    lo = float(v.min())
    if hi <= lo:
        hi = float(v.max()) or lo + 1
    edges = np.linspace(lo, hi, bins + 1)
    counts, _ = np.histogram(v.clip(upper=hi), bins=edges)
    return [{"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(c)} for i, c in enumerate(counts)]


def rooms_breakdown(df: pd.DataFrame) -> list[dict]:
    buckets = {"1": df["rooms"] == 1, "2": df["rooms"] == 2, "3": df["rooms"] == 3, "4+": df["rooms"] >= 4}
    out = []
    for label, mask in buckets.items():
        s = summary(df[mask])
        s["rooms"] = label
        out.append(s)
    return out


def comparables(df: pd.DataFrame, district: str, area: float, rooms: float | None,
                floor: float | None, total_floors: float | None, limit: int = 5) -> tuple[list[dict], int]:
    pool = df[(df["district"] == district) & df["area_sqm"].between(area * 0.75, area * 1.25)]
    if rooms is not None:
        pool = pool[pool["rooms"] == rooms]
    considered = int(len(pool))
    if pool.empty:
        return [], 0
    score = (pool["area_sqm"] - area).abs() / area
    if floor is not None:
        score = score + 0.02 * (pool["floor"].fillna(floor) - floor).abs()
    if total_floors is not None:
        score = score + 0.01 * (pool["total_floors"].fillna(total_floors) - total_floors).abs()
    # One record per apartment, so repeated listings do not fill the list.
    pool = pool.assign(_score=score).sort_values("_score").drop_duplicates("property_key")
    records = []
    for _, r in pool.head(limit).iterrows():
        records.append({
            "district": r["district"],
            "area_sqm": float(r["area_sqm"]),
            "rooms": None if pd.isna(r["rooms"]) else float(r["rooms"]),
            "floor": None if pd.isna(r["floor"]) else int(r["floor"]),
            "total_floors": None if pd.isna(r["total_floors"]) else int(r["total_floors"]),
            "rent_amd": float(r["price_amd"]),
            "rent_original": None if pd.isna(r.get("price_original")) else float(r["price_original"]),
            "currency_original": r.get("currency_original"),
            "rent_per_sqm_amd": float(r["price_per_sqm"]),
            "building_type": None if pd.isna(r.get("building_type")) else r.get("building_type"),
            "construction_type": None if pd.isna(r.get("construction_type")) else r.get("construction_type"),
            "is_new_build": None if pd.isna(r.get("is_new_build")) else bool(r.get("is_new_build")),
            "renovation_condition": (None if pd.isna(r.get("renovation_condition"))
                                     else r.get("renovation_condition")),
            "source": r["source"],
            "published_at": None if pd.isna(r.get("published_at")) else r["published_at"].date().isoformat(),
            "listing_url": r.get("listing_url") if config.SHOW_LISTING_LINKS else None,
        })
    return records, considered


def room_bucket(rooms: pd.Series) -> pd.Series:
    return rooms.map(lambda v: "unknown" if pd.isna(v) else ("4+" if v >= 4 else f"{int(v)}"))


def detect_anomalies(df: pd.DataFrame, min_group: int = 10) -> pd.DataFrame:
    """Flag statistically unusual listings. Price checks compare each listing
    with apartments of the same district and room count only (1.5 x IQR rule
    on log rent per sqm)."""
    work = df.copy()
    work["room_bucket"] = room_bucket(work["rooms"])
    work["log_ppsqm"] = np.log(work["price_per_sqm"])
    grp = work.groupby(["district", "room_bucket"])["log_ppsqm"]
    work["group_n"] = grp.transform("size")
    q1, q3 = grp.transform(lambda s: s.quantile(0.25)), grp.transform(lambda s: s.quantile(0.75))
    iqr = q3 - q1
    work["group_median_ppsqm"] = np.exp(grp.transform("median"))
    work["market_rent_amd"] = work["group_median_ppsqm"] * work["area_sqm"]
    enough = work["group_n"] >= min_group

    flags = []
    high = enough & (work["log_ppsqm"] > q3 + 1.5 * iqr)
    low = enough & (work["log_ppsqm"] < q1 - 1.5 * iqr)
    for mask, kind, reason in (
        (high, "unusually_high_price", "Rent per sqm is far above similar apartments in this district"),
        (low, "unusually_low_price", "Rent per sqm is far below similar apartments in this district"),
    ):
        f = work[mask].copy()
        f["category"], f["reason"], f["method"] = kind, reason, "IQR (1.5x) on log rent per sqm, district x rooms"
        flags.append(f)

    area_per_room = work["area_sqm"] / work["rooms"]
    odd = work[(area_per_room < 10) | (area_per_room > 150)].copy()
    odd["category"] = "inconsistent_information"
    odd["reason"] = odd.apply(lambda r: f"{r['area_sqm']:g} sqm listed with {r['rooms']:g} rooms", axis=1)
    odd["method"] = "Rule: area per room below 10 or above 150 sqm"
    flags.append(odd)

    dup_cols = ["property_key", "price_amd"]
    dups = work[work.duplicated(dup_cols, keep=False) & ~work["property_key"].str.contains("na")].copy()
    if not dups.empty:
        sizes = dups.groupby(dup_cols)["listing_id"].transform("size")
        dups["category"] = "potential_duplicate"
        dups["reason"] = sizes.map(lambda n: f"Same district, size, rooms, floor and price as {n - 1} other listing(s)")
        dups["method"] = "Exact match on apartment attributes and price"
        flags.append(dups)

    out = pd.concat(flags, ignore_index=True) if flags else work.iloc[0:0]
    if out.empty:
        return out
    out["deviation_pct"] = (out["price_amd"] - out["market_rent_amd"]) / out["market_rent_amd"] * 100
    out.loc[~(out["group_n"] >= min_group), ["market_rent_amd", "deviation_pct"]] = np.nan
    return out
