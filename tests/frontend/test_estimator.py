
def test_estimator_rejects_empty_submission(page):
    page.goto("http://localhost:8080/estimator")

    page.get_by_role(
        "button", name="Estimate fair rent"
    ).click()

    assert page.get_by_text("Choose a district.").is_visible()
    assert page.get_by_text("Enter the total area.").is_visible()


def test_estimator_returns_fair_rent(page):
    page.goto("http://localhost:8080/estimator")

    district = page.get_by_label("District")
    district.locator("option", has_text="Arabkir").wait_for(
        state="attached",
        timeout=15_000,
    )
    district.select_option(value="Arabkir")

    page.get_by_label("Total area, m²").fill("65")
    page.get_by_label("Rooms").fill("2")

    page.get_by_role(
        "button", name="Estimate fair rent"
    ).click()

    page.get_by_text(
        "ESTIMATED FAIR MONTHLY RENT"
    ).wait_for(state="visible", timeout=15_000)

    result_text = page.locator("body").inner_text()

    assert "AMD" in result_text
    assert "SIMILAR APARTMENTS IN YOUR AREA" in result_text
    assert "WHAT THE MODEL RELIES ON" in result_text
