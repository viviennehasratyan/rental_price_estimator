from cleaning.adapter import adapt_record
from cleaning.normalizer import normalize_record, normalize_all
from cleaning.building_features import infer_building_type


def test_explicit_armenian_new_build_and_monolithic_are_combined():
    record = {
        "source_file": "list", "external_id": "x1",
        "title": "Նորակառույց մոնոլիտ շենք",
        "description": "Վարձով բնակարան",
        "district": "Արաբկիր", "property_type": "Բնակարան վարձակալություն",
        "transaction_type": "Բնակարան վարձակալություն",
        "rental_period": "ամսական", "area_unit": "ք.մ.",
        "price_amount": "250000", "area_value": "65",
        "construction_type": "",
    }
    normalized, issues = normalize_record(record)
    assert normalized["building_type"] == "New Build - Monolithic Building"
    assert normalized["is_new_build"] is True
    assert normalized["construction_type"] == "Monolithic"
    assert normalized["construction_type_raw"] in (None, "")


def test_unknown_building_features_remain_unknown():
    normalized, _ = normalize_record({"source_file": "estate", "external_id": "x2", "title": "Apartment", "description": "Bright apartment"})
    assert normalized.get("building_type") is None
    assert normalized.get("is_new_build") is None


def test_new_build_and_stone_combination():
    assert infer_building_type(None, None, "նորակառույց քարե շենք") == "New Build - Stone Building"


def test_adapter_preserves_original_fields_and_canonical_source():
    source = {"source_file": "wse", "price": "250000", "price_period": "monthly", "currency": "AMD", "property_type": "apartment"}
    adapted = adapt_record(source)
    assert adapted["source_file"] == "wse"
    assert adapted["price_amount"] == "250000"
    assert adapted["currency"] == "AMD"
    assert adapted["price"] == "250000"
