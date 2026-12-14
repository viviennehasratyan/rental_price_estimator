"""RentScope Armenia REST API."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime, timezone
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from . import config
from .currency import RateUnavailable, currency
from .market import (DataUnavailable, apply_filters, comparables, detect_anomalies, district_table,
                     histogram, market, rooms_breakdown, summary)
from rentscope_ml import limits
from rentscope_ml.features import RENOVATION_LABELS

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("rentscope.api")

@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    """Keep the published exchange rate current for as long as the API runs.

    The bank publishes once per business day; the loop is here to notice a new
    publication quickly and to recover from a failed call, not to track ticks.
    """
    async def refresher():
        while True:
            try:
                await asyncio.to_thread(currency.refresh, True)
            except Exception as exc:  # a rate failure must never stop the API
                log.warning("Scheduled exchange-rate refresh failed: %s", exc)
            await asyncio.sleep(currency.refresh_seconds)

    currency.scheduled = True
    task = asyncio.create_task(refresher())
    try:
        yield
    finally:
        task.cancel()
        currency.scheduled = False
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="RentScope Armenia API", version="1.0.0", docs_url="/api/docs",
              openapi_url="/api/openapi.json", lifespan=lifespan)
if config.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"],
                       allow_headers=["*"])

# ---------------------------------------------------------------- model load
predictor = None
model_error: str | None = None
try:
    from rentscope_ml.predictor import Predictor

    predictor = Predictor(config.MODEL_DIR)
    log.info("Loaded model %s", predictor.version)
except Exception as exc:  # the API still serves market data without a model
    model_error = f"Model not loaded: {exc}"
    log.error(model_error)


@app.exception_handler(DataUnavailable)
async def data_unavailable(_, exc: DataUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(RateUnavailable)
async def rate_unavailable(_, exc: RateUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


def rate_payload() -> dict | None:
    """The one exchange-rate snapshot every money-bearing response carries, so
    the frontend and the backend can never be converting with different rates."""
    snap = currency.snapshot()
    return {**snap.to_dict(), "as_of": snap.effective_date} if snap else None


def money_fields():
    rate = rate_payload()
    return {"exchange_rate": rate, "usd_rate_amd": rate["amd_per_usd"] if rate else None}


def convert(amount, unit, rate):
    if unit == "AMD" or amount is None:
        return amount
    if not rate:
        raise RateUnavailable("No USD exchange rate available")
    return round(amount * rate["amd_per_usd"], 8)


def frame() -> pd.DataFrame:
    return market.snapshot().frame


def clean(obj):
    """Make numpy/pandas values JSON-safe (NaN -> null)."""
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def all_districts(df: pd.DataFrame) -> list[str]:
    return sorted(df["district"].dropna().unique().tolist())


# ---------------------------------------------------------------- health/meta
@app.get("/api/health")
def health():
    db_ok, rows = True, None
    try:
        rows = len(frame())
    except DataUnavailable:
        db_ok = False
    rate = currency.snapshot()
    status = "ok" if db_ok and predictor else "degraded"
    return {"status": status, "database": db_ok, "market_rows": rows,
            "model_loaded": predictor is not None,
            "model_version": predictor.version if predictor else None,
            "model_uses_building_features": bool(predictor and predictor.uses_building),
            "exchange_rate_status": rate.status if rate else "unavailable"}


@app.get("/api/meta")
def meta():
    snap = market.snapshot()
    df = snap.frame
    rate = rate_payload()
    return clean({
        "districts": [{"name": d, "listings": int((df["district"] == d).sum())} for d in all_districts(df)],
        "min_district_records": config.MIN_DISTRICT_RECORDS,
        "exchange_rate": rate,
        # Kept for older clients; the authoritative figure is exchange_rate.
        "usd_rate_amd": rate["amd_per_usd"] if rate else None,
        "building_types": predictor.building_type_options() if predictor else [],
        "renovation_conditions": RENOVATION_LABELS,
        "model_uses_building_features": bool(predictor and predictor.uses_building),
        "limits": limits.payload(),
        "model": predictor.card if predictor else None,
        "model_error": model_error,
        "loaded_at": datetime.fromtimestamp(snap.loaded_at, timezone.utc).isoformat(),
    })


@app.get("/api/exchange-rate")
def exchange_rate():
    """The rate in force, with its source, effective date and freshness."""
    rate = rate_payload()
    if rate is None:
        raise HTTPException(503, "No AMD/USD exchange rate is available right now.")
    return rate


@app.get("/api/model")
def model_info():
    if not predictor:
        raise HTTPException(503, model_error or "Model not available")
    return predictor.card


# ---------------------------------------------------------------- market
@app.get("/api/market/overview")
def market_overview():
    snap = market.snapshot()
    df = snap.frame
    s = summary(df)
    rate = rate_payload()
    s.update({
        "raw_rent_records": snap.raw_rows,
        "districts_covered": int(df["district"].nunique()),
        "sources": df["source"].value_counts().to_dict(),
        "exchange_rate": rate,
        "usd_rate_amd": rate["amd_per_usd"] if rate else None,
    })
    return clean(s)


@app.get("/api/market/districts")
def market_districts(rooms: Literal["1", "2", "3", "4+"] | None = None,
                     min_area: float | None = Query(None, ge=0), max_area: float | None = Query(None, ge=0)):
    df = frame()
    sub = apply_filters(df, rooms, min_area, max_area)
    return clean({**money_fields(), "filters": {"rooms": rooms, "min_area": min_area, "max_area": max_area},
                  "total_listings": int(len(sub)),
                  "city_median_rent_per_sqm_amd": float(sub["price_per_sqm"].median()) if len(sub) else None,
                  "min_district_records": config.MIN_DISTRICT_RECORDS,
                  "districts": district_table(sub, all_districts(df))})


@app.get("/api/market/districts/{district}")
def market_district(district: str, rooms: Literal["1", "2", "3", "4+"] | None = None,
                    min_area: float | None = Query(None, ge=0), max_area: float | None = Query(None, ge=0)):
    df = frame()
    if district not in all_districts(df):
        raise HTTPException(404, f"No listings for district '{district}'")
    sub = apply_filters(df[df["district"] == district], rooms, min_area, max_area)
    s = summary(sub)
    return clean({**money_fields(), "district": district, **s, "sufficient": s["listings"] >= config.MIN_DISTRICT_RECORDS,
                  "rent_histogram": histogram(sub["price_amd"]),
                  "rent_per_sqm_histogram": histogram(sub["price_per_sqm"]),
                  "rooms": rooms_breakdown(sub)})


@app.get("/api/market/distribution")
def market_distribution(district: str | None = None):
    df = frame()
    sub = df[df["district"] == district] if district else df
    return clean({**money_fields(), "district": district, "listings": int(len(sub)),
                  "rent_histogram": histogram(sub["price_amd"]),
                  "rent_per_sqm_histogram": histogram(sub["price_per_sqm"]),
                  "rooms": rooms_breakdown(sub)})


@app.get("/api/market/trends")
def market_trends():
    """Monthly medians only when real dated observations span enough months."""
    df = frame()
    dates = df["published_at"].dropna() if "published_at" in df else pd.Series(dtype="datetime64[ns, UTC]")
    if len(dates) < 0.5 * len(df) or dates.empty:
        return {"available": False,
                "reason": f"Only {len(dates)} of {len(df)} listings carry a publication date, "
                          "so a price trend would not be representative."}
    by_month = df.dropna(subset=["published_at"]).groupby(df["published_at"].dt.strftime("%Y-%m"))
    points = [{"month": m, "listings": int(len(g)), "median_rent_per_sqm_amd": float(g["price_per_sqm"].median())}
              for m, g in by_month if len(g) >= 30]
    if len(points) < 3:
        return {"available": False,
                "reason": "The listings were collected in one short period; at least three months with 30+ "
                          "listings each are needed to show a trend."}
    return {"available": True, "points": points}


# ---------------------------------------------------------------- estimator
class EstimateIn(BaseModel):
    district: str
    area_sqm: float = Field(gt=0, le=2000)
    rooms: float | None = Field(None, ge=1, le=20)
    floor: int | None = Field(None, ge=1, le=60)
    total_floors: int | None = Field(None, ge=1, le=60)
    # Optional throughout: a listing with no stated building type stays usable.
    building_type: str | None = None
    renovation_condition: str | None = None
    construction_type: str | None = None
    is_new_build: bool | None = None
    advertised_price: float | None = Field(None, gt=0)
    currency: Literal["AMD", "USD"] = "AMD"

    @model_validator(mode="after")
    def floors(self):
        if self.floor and self.total_floors and self.floor > self.total_floors:
            raise ValueError("Floor cannot be higher than the building's total floors")
        return self


@app.post("/api/estimate")
def estimate(body: EstimateIn):
    if not predictor:
        raise HTTPException(503, "The prediction model is not available right now.")
    snap = market.snapshot()
    df = snap.frame
    if body.district not in all_districts(df):
        raise HTTPException(422, f"District '{body.district}' is not in the dataset.")

    warnings, refusal = predictor.check_inputs(body.district, body.area_sqm, body.rooms, body.floor,
                                               body.total_floors, body.building_type)
    comps, considered = comparables(df, body.district, body.area_sqm, body.rooms, body.floor, body.total_floors)
    district_stats = summary(df[df["district"] == body.district])
    rate = rate_payload()
    advertised_amd = convert(body.advertised_price, body.currency, rate)
    if bad := limits.rejection(advertised_amd, "The advertised rent"):
        raise HTTPException(422, bad)
    if note := limits.warning(advertised_amd, "The advertised rent"):
        warnings.append(note)
    base = {"limits": limits.payload(), "model_version": predictor.version, "predicted_at": datetime.now(timezone.utc).isoformat(),
            "input": body.model_dump(), "comparables": comps, "comparables_considered": considered,
            "district_stats": district_stats, "exchange_rate": rate,
            "usd_rate_amd": rate["amd_per_usd"] if rate else None,
            "model_uses_building_features": predictor.uses_building}
    if refusal:
        return clean({**base, "estimate": None, "refusal": refusal, "warnings": warnings})

    est = predictor.predict(body.district, body.area_sqm, body.rooms, body.floor, body.total_floors,
                            body.building_type, body.renovation_condition, body.construction_type, body.is_new_build)
    if est.refusal:
        return clean({**base, "estimate": None, "refusal": est.refusal, "warnings": warnings})
    warnings = warnings + est.warnings
    result = {
        "estimate_amd": est.estimate_amd, "low_amd": est.low_amd, "high_amd": est.high_amd,
        "interval_level": est.interval_level,
        "rent_per_sqm_amd": est.estimate_amd / body.area_sqm,
        "building_type": body.building_type,
    }

    comparison = None
    if body.advertised_price:
        diff = advertised_amd - est.estimate_amd
        if advertised_amd < est.low_amd:
            verdict = "below"
        elif advertised_amd > est.high_amd:
            verdict = "above"
        else:
            verdict = "within"
        comparison = {"advertised_amd": advertised_amd, "difference_amd": diff,
                      "difference_pct": diff / est.estimate_amd * 100, "assessment": verdict,
                      "advertised_per_sqm_amd": advertised_amd / body.area_sqm}

    return clean({**base, "estimate": result, "comparison": comparison, "refusal": None, "warnings": warnings})


@app.get("/api/listings/comparable")
def listings_comparable(district: str, area_sqm: float = Query(gt=0), rooms: float | None = None,
                        floor: float | None = None, total_floors: float | None = None,
                        limit: int = Query(5, ge=1, le=20)):
    comps, considered = comparables(frame(), district, area_sqm, rooms, floor, total_floors, limit)
    return clean({"records": comps, "considered": considered})


# ---------------------------------------------------------------- risk
@app.get("/api/listings/anomalies")
def listings_anomalies(category: str | None = None, district: str | None = None,
                       limit: int = Query(50, ge=1, le=500)):
    df = frame()
    flagged = detect_anomalies(df)
    counts = flagged["category"].value_counts().to_dict() if not flagged.empty else {}
    if category:
        flagged = flagged[flagged["category"] == category]
    if district:
        flagged = flagged[flagged["district"] == district]
    if not flagged.empty:
        flagged = flagged.reindex(flagged["deviation_pct"].abs().sort_values(ascending=False, na_position="last").index)
    rows = []
    for _, r in flagged.head(limit).iterrows():
        rows.append({
            "listing_id": int(r["listing_id"]), "source": r["source"], "district": r["district"],
            "rooms": None if pd.isna(r["rooms"]) else float(r["rooms"]), "area_sqm": float(r["area_sqm"]),
            "asking_rent_amd": float(r["price_amd"]),
            "market_rent_amd": None if pd.isna(r["market_rent_amd"]) else float(r["market_rent_amd"]),
            "deviation_pct": None if pd.isna(r["deviation_pct"]) else float(r["deviation_pct"]),
            "category": r["category"], "reason": r["reason"], "method": r["method"],
            "review_status": "not reviewed",
            "listing_url": r.get("listing_url") if config.SHOW_LISTING_LINKS else None,
        })
    return clean({"total_listings": int(len(df)), "counts": counts, "total_matching": int(len(flagged)),
                  "records": rows})


class AnalyzeIn(BaseModel):
    district: str
    area_sqm: float = Field(gt=0, le=2000)
    rooms: float = Field(ge=1, le=20)
    asking_price: float = Field(gt=0)
    currency: Literal["AMD", "USD"] = "AMD"
    building_type: str | None = None


@app.post("/api/listings/analyze")
def listings_analyze(body: AnalyzeIn):
    snap = market.snapshot()
    df = snap.frame
    fx = money_fields()
    price = convert(body.asking_price, body.currency, fx["exchange_rate"])
    bad = limits.rejection(price, "The asking rent")
    if bad:
        raise HTTPException(422, bad)
    bucket = "4+" if body.rooms >= 4 else str(int(body.rooms))
    group = df[(df["district"] == body.district)]
    group = group[group["rooms"] >= 4] if bucket == "4+" else group[group["rooms"] == float(bucket)]
    if body.building_type:
        matching = group[group["building_type"].eq(body.building_type)]
        if len(matching) >= 10:
            group = matching
            fx["building_type_used"] = body.building_type
    fx["warnings"] = [w for w in [limits.warning(price, "The asking rent")] if w]
    if len(group) < 10:
        return {**fx, "asking_rent_amd": price, "assessment": "insufficient_data", "group_size": int(len(group)),
                "message": "Not enough comparable listings in this district and room count to judge the price."}
    lp = np.log(group["price_per_sqm"])
    q1, q3 = lp.quantile([0.25, 0.75])
    iqr = q3 - q1
    own = np.log(price / body.area_sqm)
    median_ppsqm = float(np.exp(lp.median()))
    market_rent = median_ppsqm * body.area_sqm
    if own > q3 + 1.5 * iqr:
        assessment = "unusually_high"
    elif own < q1 - 1.5 * iqr:
        assessment = "unusually_low"
    else:
        assessment = "typical"
    return clean({"assessment": assessment, "group_size": int(len(group)), "asking_rent_amd": price,
                  **fx,
                  "market_rent_amd": market_rent, "median_rent_per_sqm_amd": median_ppsqm,
                  "deviation_pct": (price - market_rent) / market_rent * 100,
                  "typical_low_per_sqm_amd": float(np.exp(q1 - 1.5 * iqr)),
                  "typical_high_per_sqm_amd": float(np.exp(q3 + 1.5 * iqr)),
                  "method": "IQR (1.5x) on log rent per sqm among listings with the same district and room count"})
