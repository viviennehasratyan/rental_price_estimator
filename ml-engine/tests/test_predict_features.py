import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ml-engine"))

from predict import build_prediction_features


def test_new_build_stone_keeps_both_signals():
    features = build_prediction_features({
        "area_value": 75,
        "rooms": 3,
        "district": "Arabkir",
        "construction_type": "քարե շենք",
        "is_new_build": True,
    }).iloc[0]
    assert features["construction_type"] == "Stone"
    assert features["is_new_build"] == "True"
    assert features["building_type"] == "New Build - Stone Building"


def test_new_build_without_material_maps_to_new_build():
    features = build_prediction_features({
        "area_value": 60,
        "is_new_build": True,
        "listing_url": "https://example.am/norakaruyc-apartment",
    }).iloc[0]
    assert features["building_type"] == "New Build"
    assert features["is_new_build"] == "True"


def test_stone_building_without_new_build_evidence_stays_stone():
    features = build_prediction_features({
        "area_value": 80,
        "construction_type": "քարե շենք",
    }).iloc[0]
    assert features["construction_type"] == "Stone"
    assert features["building_type"] == "Stone Building"
    assert features["is_new_build"] == "Unknown"
