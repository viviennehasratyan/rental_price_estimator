from collections import Counter

from cleaning.adapter import adapt_record, adapt_all
from cleaning.loader import load_all_data
from cleaning.normalizer import normalize_record


def test_all_five_raw_sources_are_loaded_without_loss():
    records = load_all_data()
    counts = Counter(record["source_file"] for record in records)
    assert counts == {
        "list": 15007,
        "bnakaran": 58,
        "estate": 67,
        "kvartal": 96,
        "wse": 158,
    }
    assert len(records) == 15386
    estate_row = next(r for r in records if r["source_file"] == "estate")
    assert isinstance(estate_row.get("source_specific"), dict)
    assert estate_row.get("source_specific", {}).get("Վիճակը")


def test_bnakaran_and_estate_structured_fields_are_mapped():
    base = {
        "source_file": "estate", "external_id": "e1",
        "property_type": "Վարձով բնակարաններ",
        "transaction_type": "Վարձակալություն", "rental_period": "ամիս",
        "district": "Արաբկիր", "price_amount": "480000", "currency": "AMD",
        "area_value": "70", "area_unit": "մ2", "construction_type": "մոնոլիտ",
        "is_new_build": "true", "description": "Նորակառույց մոնոլիտ շենքում",
        "price_status": "specified", "listing_url": "https://example.com/e1",
    }
    adapted = adapt_record(base)
    normalized, _ = normalize_record(adapted)
    assert normalized["district"] == "Arabkir"
    assert normalized["price_amount"] == 480000
    assert normalized["area_value"] == 70
    assert normalized["construction_type"] == "Monolithic"
    assert normalized["building_type"] == "New Build - Monolithic Building"
    assert normalized["transaction_type"] == "rent"
    assert normalized["rental_period"] == "monthly"


def test_list_am_period_and_transaction_are_extracted_from_raw_text():
    adapted = adapt_record({
        "source_file": "list", "external_id": "l1", "title": "2 սենյականոց բնակարան",
        "raw_text": "Վարձով է տրվում ամսական", "price": "250000", "currency": "AMD",
        "area_sqm": "60", "location_text": "Արաբկիր", "listing_url": "https://list.am/item/l1",
    })
    normalized, _ = normalize_record(adapted)
    assert normalized["transaction_type"] == "rent"
    assert normalized["rental_period"] == "monthly"
    assert normalized["property_type"] == "APARTMENT"
    assert normalized["price_status"] == "specified"


def test_kvartal_and_wse_price_period_is_normalized():
    for source in ("kvartal", "wse"):
        adapted = adapt_record({
            "source_file": source, "external_id": "x1", "property_type": "apartment",
            "transaction_type": "rent", "price": "1000", "currency": "USD",
            "price_period": "monthly", "area_sqm": "50", "district": "Kentron",
            "listing_url": "https://example.com/x1",
        })
        normalized, _ = normalize_record(adapted)
        assert normalized["rental_period"] == "monthly"
        assert normalized["transaction_type"] == "rent"
        assert normalized["property_type"] == "APARTMENT"


def test_bnakaran_url_slug_is_used_as_explicit_new_build_evidence():
    adapted = adapt_record({
        "source_file": "bnakaran", "external_id": "b1",
        "listing_url": "https://www.bnakaran.com/hy/vardzov-norakaruyc-bnakaran-arabkirum-yerevan-d1",
        "transaction_type": "Բնակարան վարձակալություն",
        "property_type": "Բնակարան վարձակալություն", "rental_period": "ամսական",
        "price_amount": "300000", "currency": "AMD", "area_value": "60",
        "district": "Արաբկիր", "price_status": "specified",
    })
    normalized, _ = normalize_record(adapted)
    assert normalized["is_new_build"] is True
    assert normalized["building_type"] == "New Build"


def test_estate_jsonl_source_specific_renovation_is_used():
    adapted = adapt_record({
        "source_file": "estate", "external_id": "e2",
        "property_type": "Վարձով բնակարաններ", "transaction_type": "Վարձակալություն",
        "rental_period": "ամիս", "district": "Արաբկիր",
        "price_amount": "300000", "currency": "AMD", "area_value": "60",
        "price_status": "specified", "source_specific": {"Վիճակը": "եվրո վերանորոգված"},
    })
    normalized, _ = normalize_record(adapted)
    assert normalized["renovation_condition"] == "Euro Renovation"
