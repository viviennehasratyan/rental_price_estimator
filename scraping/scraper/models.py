"""Data structures for one scraping run, mirroring the scraping guideline.

ListingRecord   one source listing (guideline section 4)
ErrorRecord     one row of the errors file (guideline section 8)

The CSV column list below is copied from guideline section 5 and must not be
changed without updating the guideline. `parse_warnings` was added at the end on
2026-12-02 (review before merge): the CSV is the primary handoff file, so a
partial record must be explainable from the CSV alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Guideline section 5, in order.
CSV_COLUMNS: list[str] = [
    "source",
    "external_id",
    "listing_url",
    "scraped_at",
    "retrieval_status",
    "final_url",
    "published_at",
    "status",
    "title",
    "description",
    "transaction_type",
    "rental_period",
    "property_type",
    "district",
    "address",
    "rooms",
    "bedrooms",
    "bathrooms",
    "area_value",
    "area_unit",
    "floor",
    "total_floors",
    "construction_type",
    "year_built",
    "is_new_build",
    "latitude",
    "longitude",
    "price_status",
    "price_amount",
    "currency",
    "price_original_text",
    "amenities",
    "image_urls",
    "image_positions",
    "primary_image_url",
    # Added last so existing column positions do not move.
    "parse_warnings",
]

# Guideline section 8 ("recommended columns").
ERROR_COLUMNS: list[str] = [
    "source",
    "listing_url",
    "attempted_at",
    "stage",
    "http_status",
    "error_type",
    "error_message",
]

# Top-level keys of every JSONL object (guideline section 6, extended to all fields).
JSONL_KEYS: list[str] = [
    "source",
    "external_id",
    "listing_url",
    "final_url",
    "scraped_at",
    "retrieval_status",
    "published_at",
    "status",
    "title",
    "description",
    "transaction_type",
    "rental_period",
    "property",
    "price",
    "amenities",
    "images",
    "source_specific",
    "parse_warnings",
]

RETRIEVAL_STATUSES = frozenset({"success", "partial", "failed"})
PRICE_STATUSES = frozenset({"specified", "by_agreement", "upon_request", "not_provided"})
ERROR_STAGES = frozenset({"robots", "discovery", "fetch", "parse", "export"})

# Columns that must be filled for every successful record (guideline section 11).
REQUIRED_FOR_SUCCESS = ("source", "external_id", "listing_url", "scraped_at")

# ---------------------------------------------------------------------------
# Multi-value CSV cells (guideline section 5): values joined with "|".
# A literal "|" inside a value is written as "\|" and a backslash as "\\",
# so split_multi() can always recover the original list.
# ---------------------------------------------------------------------------
MULTI_VALUE_DELIMITER = "|"
MULTI_VALUE_COLUMNS: tuple[str, ...] = ("amenities", "image_urls", "image_positions", "parse_warnings")


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|")


def join_multi(values: list[str]) -> str:
    return MULTI_VALUE_DELIMITER.join(_escape(v) for v in values)


def split_multi(cell: str) -> list[str]:
    """Inverse of join_multi. An empty cell means "no values"."""
    if cell == "":
        return []
    values: list[str] = []
    current: list[str] = []
    chars = iter(cell)
    for ch in chars:
        if ch == "\\":
            current.append(next(chars, ""))
        elif ch == MULTI_VALUE_DELIMITER:
            values.append("".join(current))
            current = []
        else:
            current.append(ch)
    values.append("".join(current))
    return values


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


@dataclass
class ImageRef:
    image_url: str
    position: int | None = None
    is_primary: bool = False


@dataclass
class ListingRecord:
    # Identity and collection metadata
    source: str
    listing_url: str
    scraped_at: str
    external_id: str | None = None
    retrieval_status: str = "failed"
    final_url: str | None = None
    published_at: str | None = None
    status: str | None = None
    # Listing details
    title: str | None = None
    description: str | None = None
    transaction_type: str | None = None
    rental_period: str | None = None
    property_type: str | None = None
    district: str | None = None
    address: str | None = None
    # Property attributes
    rooms: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    area_value: int | float | None = None
    area_unit: str | None = None
    floor: int | None = None
    total_floors: int | None = None
    construction_type: str | None = None
    year_built: int | None = None
    is_new_build: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    # None = the page has no amenities section; [] = section exists but is empty.
    amenities: list[str] | None = None
    # Price
    price_status: str | None = None
    price_amount: int | float | None = None
    currency: str | None = None
    price_original_text: str | None = None
    # Images, extra source fields, warnings
    images: list[ImageRef] = field(default_factory=list)
    source_specific: dict[str, Any] = field(default_factory=dict)
    parse_warnings: list[str] = field(default_factory=list)
    # Internal flag, never exported: True when a warning describes a real problem.
    has_problems: bool = field(default=False, repr=False)

    def warn(self, message: str) -> None:
        """Record a parsing problem. The record becomes `partial`."""
        self.parse_warnings.append(message)
        self.has_problems = True

    def note(self, message: str) -> None:
        """Record an intentional change (e.g. redaction). Does not make the record partial."""
        self.parse_warnings.append(f"note: {message}")

    @property
    def primary_image_url(self) -> str | None:
        return next((img.image_url for img in self.images if img.is_primary), None)

    def to_csv_row(self) -> dict[str, str]:
        values: dict[str, Any] = {
            name: getattr(self, name)
            for name in CSV_COLUMNS
            if name not in {*MULTI_VALUE_COLUMNS, "primary_image_url"}
        }
        values["amenities"] = join_multi(self.amenities) if self.amenities else None
        values["image_urls"] = join_multi([img.image_url for img in self.images]) if self.images else None
        values["image_positions"] = (
            join_multi([_csv_value(img.position) for img in self.images]) if self.images else None
        )
        values["primary_image_url"] = self.primary_image_url
        # Same list as the JSONL, same "|" escaping as the other multi-value columns; empty cell when none.
        values["parse_warnings"] = join_multi(self.parse_warnings) if self.parse_warnings else None
        return {name: _csv_value(values[name]) for name in CSV_COLUMNS}

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "external_id": self.external_id,
            "listing_url": self.listing_url,
            "final_url": self.final_url,
            "scraped_at": self.scraped_at,
            "retrieval_status": self.retrieval_status,
            "published_at": self.published_at,
            "status": self.status,
            "title": self.title,
            "description": self.description,
            "transaction_type": self.transaction_type,
            "rental_period": self.rental_period,
            "property": {
                "property_type": self.property_type,
                "district": self.district,
                "address": self.address,
                "rooms": self.rooms,
                "bedrooms": self.bedrooms,
                "bathrooms": self.bathrooms,
                "area": {"value": self.area_value, "unit": self.area_unit},
                "floor": self.floor,
                "total_floors": self.total_floors,
                "construction_type": self.construction_type,
                "year_built": self.year_built,
                "is_new_build": self.is_new_build,
                "latitude": self.latitude,
                "longitude": self.longitude,
            },
            "price": {
                "status": self.price_status,
                "amount": self.price_amount,
                "currency": self.currency,
                "original_text": self.price_original_text,
            },
            "amenities": self.amenities,
            "images": [
                {"image_url": img.image_url, "position": img.position, "is_primary": img.is_primary}
                for img in self.images
            ],
            "source_specific": self.source_specific,
            "parse_warnings": self.parse_warnings,
        }


@dataclass
class ErrorRecord:
    source: str
    listing_url: str | None
    attempted_at: str
    stage: str
    error_type: str
    error_message: str
    http_status: int | None = None

    def to_csv_row(self) -> dict[str, str]:
        return {name: _csv_value(getattr(self, name)) for name in ERROR_COLUMNS}
