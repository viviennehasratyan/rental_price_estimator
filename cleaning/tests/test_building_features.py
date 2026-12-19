from cleaning.building_features import (
    infer_new_build,
    infer_building_type,
    infer_renovation_condition,
    normalize_construction_type,
)
from cleaning.normalizer import normalize_record


def test_extracts_monolithic_and_new_build_from_armenian_text():
    text = "Բնակարանը գտնվում է մոնոլիտ նորակառույց շենքում։"
    assert normalize_construction_type(None, text) == "Monolithic"
    assert infer_new_build(None, text) is True


def test_maps_panel_and_stone_categories():
    assert normalize_construction_type("պանելային") == "Panel"
    assert normalize_construction_type(None, "5 հարկանի քարե շենքում") == "Stone"


def test_ambiguous_construction_is_unknown():
    text = "Մոնոլիտ և քարե շենքերի հարևանությամբ"
    assert normalize_construction_type(None, text) is None


def test_missing_new_build_mention_is_not_false():
    assert infer_new_build(None, "Բնակարանը գտնվում է 5 հարկանի շենքում") is None


def test_renovation_specificity_precedes_generic_renovated():
    assert infer_renovation_condition("Կապիտալ վերանորոգված բնակարան") == "Capital Renovation"
    assert infer_renovation_condition("Եվրո վերանորոգված բնակարան") == "Euro Renovation"


def test_normalizer_keeps_raw_construction_text():
    normalized, _ = normalize_record({
        "construction_type": "մոնոլիտ",
        "description": "Նորակառույց մոնոլիտ շենք",
    })
    assert normalized["construction_type_raw"] == "մոնոլիտ"
    assert normalized["construction_type"] == "Monolithic"
    assert normalized["is_new_build"] is True
    assert normalized["building_type"] == "New Build - Monolithic Building"


def test_building_type_preserves_new_build_and_material_together():
    assert infer_building_type(None, None, "նորակառույց մոնոլիտ շենք") == (
        "New Build - Monolithic Building"
    )
    assert infer_building_type(None, None, "նորակառույց քարե շենք") == (
        "New Build - Stone Building"
    )


def test_building_type_does_not_infer_old_from_missing_new_build_mention():
    assert infer_building_type(None, None, "5 հարկանի քարե շենք") == "Stone Building"
    assert infer_building_type(None, None, "բնակարան 3 սենյակ") is None
