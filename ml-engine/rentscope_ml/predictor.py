"""Load the saved model and produce fair-rent estimates."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import limits
from .features import make_features


@dataclass
class Estimate:
    estimate_amd: float
    low_amd: float
    high_amd: float
    interval_level: float
    warnings: list[str]
    refusal: str | None = None


class Predictor:
    def __init__(self, model_dir: str | Path):
        model_dir = Path(model_dir)
        self.pipeline = joblib.load(model_dir / "rentscope_model.joblib")
        self.card = json.loads((model_dir / "model_card.json").read_text())
        self.version = self.card["model_version"]

    def check_inputs(self, district: str, area_sqm: float, rooms: float | None,
                     floor: int | None, total_floors: int | None) -> tuple[list[str], str | None]:
        """Return (warnings, refusal reason). A refusal means no estimate is given."""
        warnings: list[str] = []
        counts = self.card["district_counts"]
        n = counts.get(district, 0)
        if n == 0:
            return warnings, f"The training data has no listings in {district}, so no estimate can be made there."
        if n < self.card.get("min_district_records", 15):
            return warnings, (f"Only {n} listings from {district} are in the training data, "
                              "too few for a reliable estimate.")
        values = {"area_sqm": area_sqm, "rooms": rooms, "floor": floor, "total_floors": total_floors}
        labels = {"area_sqm": "Area", "rooms": "Room count", "floor": "Floor", "total_floors": "Building height"}
        for key, value in values.items():
            if value is None:
                continue
            r = self.card["input_ranges"][key]
            if value < r["min"] or value > r["max"]:
                return warnings, (f"{labels[key]} {value:g} is outside the range seen in the data "
                                  f"({r['min']:g} to {r['max']:g}).")
            if value < r["p01"] or value > r["p99"]:
                warnings.append(f"{labels[key]} {value:g} is rare in the data; treat the estimate with extra care.")
        return warnings, None

    def predict(self, district: str, area_sqm: float, rooms: float | None,
                floor: int | None, total_floors: int | None) -> Estimate:
        row = pd.DataFrame([{"district": district, "area_sqm": area_sqm, "rooms": rooms,
                             "floor": floor, "total_floors": total_floors}])
        log_pred = float(self.pipeline.predict(make_features(row))[0])
        iv = self.card["interval"]
        estimate = float(np.exp(log_pred))
        low = float(np.exp(log_pred + iv["log_residual_low"]))
        high = float(np.exp(log_pred + iv["log_residual_high"]))

        # A prediction outside the plausible rent band means the model ran past
        # what its data supports, so no figure is shown rather than a wrong one.
        refusal = limits.rejection(estimate, "The estimated rent")
        if refusal:
            refusal += " No estimate is shown for this apartment."
            return Estimate(estimate, low, high, float(iv["level"]), [], refusal)

        warnings: list[str] = []
        clamped_low, clamped_high = limits.clamp(low), limits.clamp(high)
        if (clamped_low, clamped_high) != (low, high):
            warnings.append(
                f"The range was cut at the plausible rent limits "
                f"({limits.format_amd(limits.RENT_MIN_AMD)} to {limits.format_amd(limits.RENT_MAX_AMD)})."
            )
        note = limits.warning(estimate, "The estimated rent")
        if note:
            warnings.append(note)
        return Estimate(estimate, clamped_low, clamped_high, float(iv["level"]), warnings)
