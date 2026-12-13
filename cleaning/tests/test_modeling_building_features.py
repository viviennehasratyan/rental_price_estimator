import pandas as pd

from cleaning.prepare_modeling_dataset import build
from analysis.modeling_features import FEATURES, prepare_model_data


def test_model_dataset_uses_building_features_and_amd_target():
    frame = build()
    assert "building_type" in frame.columns
    assert "construction_type" in frame.columns
    assert "is_new_build" in frame.columns
    assert set(frame["currency"].dropna()) == {"AMD"}
    assert frame.loc[frame["is_new_build"].eq(True), "building_type"].str.contains(
        "New Build", regex=False
    ).all()

    X, y = prepare_model_data(frame)
    assert "building_type" in FEATURES
    assert "construction_type" in X.columns
    assert "is_new_build" in X.columns
    assert len(X) == len(y) == len(frame)


def test_new_build_url_slug_becomes_new_build_feature():
    frame = pd.DataFrame([{
        "area_value": 70, "rooms": 2, "floor": 5, "total_floors": 12,
        "district": "Arabkir", "building_type": "New Build",
        "construction_type": None, "is_new_build": True,
        "renovation_condition": None, "price_amount": 480000,
        "currency": "AMD",
    }])
    X, y = prepare_model_data(frame)
    assert X.iloc[0]["building_type"] == "New Build"
    assert X.iloc[0]["is_new_build"] == "True"
    assert y.iloc[0] == 480000
