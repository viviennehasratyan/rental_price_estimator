"""Conservative extraction of building and renovation features.

Only explicit wording is classified. Missing or ambiguous wording remains None;
absence of a keyword is never interpreted as an older building or an unrenovated
apartment.
"""
from __future__ import annotations

import re
from typing import Any

CONSTRUCTION_VALUE_MAP = {
    "մոնոլիտ": "Monolithic",
    "монолит": "Monolithic",
    "monolithic": "Monolithic",
    "monolith": "Monolithic",
    "քարե": "Stone",
    "stone": "Stone",
    "պանելային": "Panel",
    "panel": "Panel",
    "панельный": "Panel",
    "աղյուսե": "Brick",
    "աղյուսային": "Brick",
    "brick": "Brick",
    "խառը": "Mixed",
    "mixed": "Mixed",
    "other": "Other",
}

CONSTRUCTION_PATTERNS = {
    "Monolithic": re.compile(r"մոնոլիտ|монолит|\bmonolithic\b|\bmonolith\b", re.I),
    "Panel": re.compile(r"պանելային|панельн\w*|\bpanel\b", re.I),
    "Brick": re.compile(r"աղյուսե|աղյուսային|աղյուսից\s+կառուցված|\bbrick\b", re.I),
    "Stone": re.compile(r"քարե\s+(?:շենք|բնակելի\s+շենք)|\bstone\s+(?:building|house)\b", re.I),
    "Mixed": re.compile(r"խառը\s+(?:կառուցվածք|շինություն)|\bmixed\s+(?:construction|structure)\b", re.I),
}

RENOVATION_PATTERNS = [
    ("Designer Renovation", re.compile(
        r"դիզայներական\s+(?:վերանորոգ\w*|նորոգ\w*)|\bdesigner\s+renovation\b", re.I
    )),
    ("Euro Renovation", re.compile(
        r"եվրո\s*(?:վերանորոգ\w*|նորոգ\w*)|եվրոպական\s+վերանորոգ\w*|\beuro\s+renovation\b", re.I
    )),
    ("Capital Renovation", re.compile(
        r"կապիտալ\s+(?:վերանորոգ\w*|նորոգ\w*)|\bcapital\s+renovation\b", re.I
    )),
    ("Cosmetic Renovation", re.compile(
        r"կոսմետիկ\s+(?:վերանորոգ\w*|նորոգ\w*)|\bcosmetic\s+renovation\b", re.I
    )),
    ("Partial Renovation", re.compile(
        r"մասնակի\s+(?:վերանորոգ\w*|նորոգ\w*)|\bpartially\s+renovated\b", re.I
    )),
    ("Needs Renovation", re.compile(
        r"վերանորոգման\s+կարիք|վերանորոգման\s+ենթակա|\bneeds?\s+renovation\b", re.I
    )),
    ("Unrenovated", re.compile(
        r"չվերանորոգված|առանց\s+վերանորոգման|\bunrenovated\b", re.I
    )),
    ("Renovated", re.compile(
        r"վերանորոգված|վերանորոգում|\brenovated\b|\brenovation\b", re.I
    )),
]

NEW_BUILD_PATTERN = re.compile(
    r"նորակառույց|նոր\s+կառուցված|\bnorakaruyc\b|\bnewly\s+built\b|\bnew\s+build(?:ing)?\b",
    re.I,
)


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def combined_listing_text(record: dict[str, Any]) -> str:
    """Combine descriptive fields without changing or discarding their originals."""
    source_specific = record.get("source_specific")
    if isinstance(source_specific, dict):
        source_specific_text = " ".join(str(value) for value in source_specific.values() if value is not None)
    else:
        source_specific_text = str(source_specific or "")
    parts = [
        record.get("title"),
        record.get("description"),
        record.get("raw_text"),
        record.get("floor_text"),
        # Some Bnakaran records have no title/description, but the source URL
        # slug explicitly contains the Armenian transliteration "norakaruyc".
        record.get("listing_url"),
        source_specific_text,
    ]
    return " ".join(str(part) for part in parts if part).strip()


def normalize_construction_type(raw_value: Any, listing_text: str = "") -> str | None:
    raw = _clean(raw_value)
    if raw:
        mapped = CONSTRUCTION_VALUE_MAP.get(raw.casefold())
        if mapped:
            return mapped
        # Already-standardized English category labels.
        if raw in {"Monolithic", "Stone", "Panel", "Brick", "Mixed", "Other"}:
            return raw

    # Inspect both the structured raw value and the free-text evidence. Some
    # sources place a full label such as "քարե շենք" in the structured field.
    evidence = " ".join(part for part in (raw or "", listing_text or "") if part)
    matches = [
        category for category, pattern in CONSTRUCTION_PATTERNS.items()
        if pattern.search(evidence)
    ]
    # Conflicting material descriptions are not guessed.
    return matches[0] if len(matches) == 1 else None


def infer_new_build(raw_value: Any, listing_text: str = "") -> bool | None:
    if isinstance(raw_value, bool):
        return raw_value
    raw = _clean(raw_value)
    if raw:
        lowered = raw.casefold()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    # A positive value requires explicit wording. Missing wording is unknown,
    # not False.
    return True if NEW_BUILD_PATTERN.search(listing_text or "") else None


def infer_renovation_condition(listing_text: str = "") -> str | None:
    text = listing_text or ""
    for label, pattern in RENOVATION_PATTERNS:
        if pattern.search(text):
            return label
    return None


BUILDING_TYPE_LABELS = {
    "New Build",
    "New Build - Monolithic Building",
    "New Build - Stone Building",
    "New Build - Panel Building",
    "New Build - Brick Building",
    "New Build - Other Construction",
    "Monolithic Building",
    "Stone Building",
    "Panel Building",
    "Brick Building",
    "Mixed-Construction Building",
    "Other Building Type",
}


def infer_building_type(
    raw_construction_type: Any = None,
    raw_new_build: Any = None,
    listing_text: str = "",
) -> str | None:
    """Return one ML-facing category while preserving source evidence elsewhere.

    New-build status and construction material can coexist, so combined labels
    preserve both signals in this single categorical feature. Missing wording is
    never treated as evidence that a building is old.
    """
    construction = normalize_construction_type(raw_construction_type, listing_text)
    is_new = infer_new_build(raw_new_build, listing_text)

    construction_labels = {
        "Monolithic": "Monolithic Building",
        "Stone": "Stone Building",
        "Panel": "Panel Building",
        "Brick": "Brick Building",
        "Mixed": "Mixed-Construction Building",
        "Other": "Other Building Type",
    }
    construction_label = construction_labels.get(construction)

    if is_new is True:
        if construction == "Monolithic":
            return "New Build - Monolithic Building"
        if construction == "Stone":
            return "New Build - Stone Building"
        if construction == "Panel":
            return "New Build - Panel Building"
        if construction == "Brick":
            return "New Build - Brick Building"
        if construction_label:
            return "New Build - Other Construction"
        return "New Build"

    return construction_label
