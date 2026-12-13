"""RentScope Armenia REST API."""

from __future__ import annotations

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
from .market import (DataUnavailable, apply_filters, comparables, detect_anomalies, district_table,
                     histogram, market, rooms_breakdown, summary)
from rentscope_ml import limits

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("rentscope.api")

app = FastAPI(title="RentScope Armenia API", version="1.0.0", docs_url="/api/docs",
              openapi_url="/api/openapi.json")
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
    status = "ok" if db_ok and predictor else "degraded"
    return {"status": status, "database": db_ok, "market_rows": rows,
            "model_loaded": predictor is not None, "model_version": predictor.version if predictor else None}


@app.get("/api/meta")
def meta():
    snap = market.snapshot()
    df = snap.frame
    return clean({
        "districts": [{"name": d, "listings": int((df["district"] == d).sum())} for d in all_districts(df)],
        "min_district_records": config.MIN_DISTRICT_RECORDS,
        "usd_rate_amd": snap.usd_rate,
        "exchange_rate": snap.rate.payload(),
        "limits": limits.payload(),
        "model": predictor.card if predictor else None,
        "model_error": model_error,
        "loaded_at": datetime.fromtimestamp(snap.loaded_at, timezone.utc).isoformat(),
    })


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
    s.update({
        "raw_rent_records": snap.raw_rows,
        "districts_covered": int(df["district"].nunique()),
        "sources": df["source"].value_counts().to_dict(),
        "usd_rate_amd": snap.usd_rate,
        "exchange_rate": snap.rate.payload(),
    })
    return clean(s)


@app.get("/api/market/districts")
def market_districts(rooms: Literal["1", "2", "3", "4+"] | None = None,
                     min_area: float | None = Query(None, ge=0), max_area: float | None = Query(None, ge=0)):
    snap = market.snapshot()
    df = snap.frame
    sub = apply_filters(df, rooms, min_area, max_area)
    return clean({"filters": {"rooms": rooms, "min_area": min_area, "max_area": max_area},
                  "total_listings": int(len(sub)),
                  "city_median_rent_per_sqm_amd": float(sub["price_per_sqm"].median()) if len(sub) else None,
                  "min_district_records": config.MIN_DISTRICT_RECORDS,
                  "usd_rate_amd": snap.usd_rate,
                  "exchange_rate": snap.rate.payload(),
                  "districts": district_table(sub, all_districts(df))})


@app.get("/api/market/districts/{district}")
def market_district(district: str, rooms: Literal["1", "2", "3", "4+"] | None = None,
                    min_area: float | None = Query(None, ge=0), max_area: float | None = Query(None, ge=0)):
    snap = market.snapshot()
    df = snap.frame
    if district not in all_districts(df):
        raise HTTPException(404, f"No listings for district '{district}'")
    sub = apply_filters(df[df["district"] == district], rooms, min_area, max_area)
    s = summary(sub)
    return clean({"district": district, **s, "sufficient": s["listings"] >= config.MIN_DISTRICT_RECORDS,
                  "usd_rate_amd": snap.usd_rate, "exchange_rate": snap.rate.payload(),
                  "rent_histogram": histogram(sub["price_amd"]),
                  "rent_per_sqm_histogram": histogram(sub["price_per_sqm"]),
                  "rooms": rooms_breakdown(sub)})


@app.get("/api/market/distribution")
def market_distribution(district: str | None = None):
    snap = market.snapshot()
    df = snap.frame
    sub = df[df["district"] == district] if district else df
    return clean({"district": district, "listings": int(len(sub)),
                  "usd_rate_amd": snap.usd_rate, "exchange_rate": snap.rate.payload(),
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
                                               body.total_floors)
    comps, considered = comparables(df, body.district, body.area_sqm, body.rooms, body.floor, body.total_floors)
    district_stats = summary(df[df["district"] == body.district])
    # The advertised price is converted once, with the snapshot's rate, before
    # anything is compared against it.
    advertised_amd = (snap.rate.to_amd(body.advertised_price, body.currency)
                      if body.advertised_price else None)
    bad_price = limits.rejection(advertised_amd, "The advertised rent")
    if bad_price:
        raise HTTPException(422, bad_price)
    price_note = limits.warning(advertised_amd, "The advertised rent")
    if price_note:
        warnings = [*warnings, price_note]

    base = {"model_version": predictor.version, "predicted_at": datetime.now(timezone.utc).isoformat(),
            "input": body.model_dump(), "comparables": comps, "comparables_considered": considered,
            "district_stats": district_stats, "usd_rate_amd": snap.usd_rate,
            "exchange_rate": snap.rate.payload(), "limits": limits.payload()}
    if refusal:
        return clean({**base, "estimate": None, "refusal": refusal, "warnings": warnings})

    est = predictor.predict(body.district, body.area_sqm, body.rooms, body.floor, body.total_floors)
    if est.refusal:
        return clean({**base, "estimate": None, "refusal": est.refusal, "warnings": warnings})
    warnings = [*warnings, *est.warnings]
    result = {
        "estimate_amd": est.estimate_amd, "low_amd": est.low_amd, "high_amd": est.high_amd,
        "interval_level": est.interval_level,
        "rent_per_sqm_amd": est.estimate_amd / body.area_sqm,
    }

    comparison = None
    if advertised_amd is not None:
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


@app.post("/api/listings/analyze")
def listings_analyze(body: AnalyzeIn):
    snap = market.snapshot()
    df = snap.frame
    price = snap.rate.to_amd(body.asking_price, body.currency)
    bad_price = limits.rejection(price, "The asking rent")
    if bad_price:
        raise HTTPException(422, bad_price)
    bucket = "4+" if body.rooms >= 4 else str(int(body.rooms))
    group = df[(df["district"] == body.district)]
    group = group[group["rooms"] >= 4] if bucket == "4+" else group[group["rooms"] == float(bucket)]
    if len(group) < 10:
        return clean({"assessment": "insufficient_data", "group_size": int(len(group)),
                      "asking_rent_amd": price, "usd_rate_amd": snap.usd_rate,
                      "exchange_rate": snap.rate.payload(),
                      "message": "Not enough comparable listings in this district and room count "
                                 "to judge the price."})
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
                  "usd_rate_amd": snap.usd_rate, "exchange_rate": snap.rate.payload(),
                  "warnings": [w for w in (limits.warning(price, "The asking rent"),) if w],
                  "market_rent_amd": market_rent, "median_rent_per_sqm_amd": median_ppsqm,
                  "deviation_pct": (price - market_rent) / market_rent * 100,
                  "typical_low_per_sqm_amd": float(np.exp(q1 - 1.5 * iqr)),
                  "typical_high_per_sqm_amd": float(np.exp(q3 + 1.5 * iqr)),
                  "method": "IQR (1.5x) on log rent per sqm among listings with the same district and room count"})
