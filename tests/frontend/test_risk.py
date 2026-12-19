
def test_risk_analysis_displays_anomaly_data(page):
    page.goto("http://localhost:8080/risk")

    main = page.locator("#main")

    # Wait until anomaly data has loaded
    main.get_by_text(
        "Out of",
        exact=False,
    ).wait_for(state="visible", timeout=15_000)

    # Verify all anomaly categories are displayed
    for category in [
        "Unusually high rent",
        "Unusually low rent",
        "Inconsistent listing details",
        "Potential duplicate",
    ]:
        assert main.get_by_text(
            category,
            exact=False,
        ).first.is_visible()

    # Verify the anomaly summary contains listing counts
    page_text = main.inner_text()

    assert "14,949 listings checked" in page_text
    assert "113 flagged" in page_text

    # Verify actual flagged listing data is displayed
    assert "AMD" in page_text
    assert "m²" in page_text
    assert "IQR" in page_text
    assert "not reviewed" in page_text

    # Verify the listing risk explanation is displayed
    assert "Comparable market rent" in page_text
