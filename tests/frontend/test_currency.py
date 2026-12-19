import pytest


def test_building_and_currency_roundtrip(page):
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: errors.append(r.url) if "/api/" in r.url and "ABORTED" not in (r.failure or "") else None)
    with page.expect_response("**/api/meta") as meta:
        page.goto("http://localhost:8080/estimator")
    data = meta.value.json()
    rate = data["exchange_rate"]["amd_per_usd"]
    page.get_by_label("District").select_option("Arabkir")
    page.get_by_label("Total area, m²").fill("65")
    page.get_by_label("Rooms", exact=True).fill("2")
    price = page.get_by_label("Monthly rent", exact=False)
    price.fill("400000")
    selector = page.get_by_label("Building type")
    assert selector.locator("option").count() == len(data["building_types"]) + 1
    values = []
    for kind in [""] + [o["value"] for o in data["building_types"][:2]]:
        selector.select_option(kind)
        for _ in range(3):
            page.get_by_label("Currency for prices").select_option("USD")
            assert float(price.input_value()) == pytest.approx(400000 / rate, abs=0.01)
            page.get_by_label("Currency for prices").select_option("AMD")
            assert price.input_value() == "400000"
        with page.expect_response("**/api/estimate") as response:
            page.get_by_role("button", name="Estimate fair rent").click()
        body = response.value.json()
        assert body["comparison"]["advertised_amd"] == 400000
        assert body["input"]["building_type"] == (kind or None)
        values.append(body["estimate"]["estimate_amd"])
    assert len(set(values)) > 1
    assert not errors
