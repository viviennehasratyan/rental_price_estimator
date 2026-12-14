"""Load the saved model and produce fair-rent estimates.

Building characteristics are optional on every call. The predictor reads from
the model card whether the loaded artifact was trained with them, so a model
trained without them keeps working unchanged and a building-aware model is
never fed a feature set it was not fitted on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import limits
from .features import UNKNOWN, category_label, make_features, split_building_type


@dataclass
class Estimate:
    estimate_amd: float
    low_amd: float
    high_amd: float
    interval_level: float
    warnings: list[str] = field(default_factory=list)
    refusal: str | None = None


class Predictor:
    def __init__(self, model_dir: str | Path):
        model_dir = Path(model_dir)
        self.pipeline = joblib.load(model_dir / "rentscope_model.joblib")
        self.card = json.loads((model_dir / "model_card.json").read_text())
        self.version = self.card["model_version"]
        # Older cards predate the building features; absent means "base".
        self.uses_building = bool(self.card.get("uses_building_features", False))

    # ------------------------------------------------------------------ meta
    def building_type_options(self) -> list[dict]:
        """Categories the loaded model was actually trained on, commonest first."""
        options = self.card.get("building_type_options", [])
        # Tolerate the older plain-list shape.
        return [{"value": o, "training_rows": None, "well_evidenced": True} if isinstance(o, str) else o
                for o in options]

    def known_building_types(self) -> set[str]:
        return {o["value"] for o in self.building_type_options()}

    # ------------------------------------------------------------- validation
    def check_inputs(self, district: str, area_sqm: float, rooms: float | None,
                     floor: int | None, total_floors: int | None,
                     building_type: str | None = None) -> tuple[list[str], str | None]:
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

        # An unknown or thinly-evidenced building type is accepted, never refused.
        label = category_label(building_type)
        if self.uses_building and label != UNKNOWN:
            match = next((o for o in self.building_type_options() if o["value"] == label), None)
            if match is None:
                warnings.append(
                    f"The training data holds no {label.lower()} rentals, so the estimate is made "
                    "without the building type.")
            elif not match.get("well_evidenced", True):
                warnings.append(
                    f"Only {match['training_rows']} training listings are {label.lower()}; "
                    "treat this building-specific estimate with extra care.")
        return warnings, None

    # ------------------------------------------------------------- prediction
    def predict(self, district: str, area_sqm: float, rooms: float | None,
                floor: int | None, total_floors: int | None,
                building_type: str | None = None,
                renovation_condition: str | None = None,
                construction_type: str | None = None, is_new_build: bool | None = None) -> Estimate:
        row: dict = {"district": district, "area_sqm": area_sqm, "rooms": rooms,
                     "floor": floor, "total_floors": total_floors}
        if getattr(self, "uses_building", False):
            # One dropdown answer fills the three columns training saw together.
            label = category_label(building_type)
            if label != UNKNOWN and label not in self.known_building_types():
                label = UNKNOWN  # a category the model never saw adds nothing
            construction, is_new = split_building_type(label)
            coverage = self.card.get("building_feature_coverage", {})
            def known(field, value):
                return value if value in coverage.get(field, {}).get("categories", {}) else UNKNOWN
            if construction == UNKNOWN:
                construction = known("construction_type", category_label(construction_type))
            if is_new == UNKNOWN and is_new_build is not None:
                is_new = str(is_new_build)
            renovation_condition = known("renovation_condition", category_label(renovation_condition))
            row.update({"building_type": label, "construction_type": construction,
                        "is_new_build": is_new,
                        "renovation_condition": category_label(renovation_condition)})

        frame = pd.DataFrame([row])
        log_pred = float(self.pipeline.predict(make_features(frame, include_building=getattr(self, "uses_building", False)))[0])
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
