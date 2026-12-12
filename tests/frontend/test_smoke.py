import pytest

@pytest.mark.parametrize(
    "route, expected_text",
    [
        ("/", "RentScope"),
        ("/estimator", "Estimate Fair Rent"),
        ("/explorer", "Market Explorer"),
        ("/risk", "Listing Risk Analysis"),
        ("/about", "About"),
    ],
)
def test_main_pages_load(page, route, expected_text):
    response = page.goto(f"http://localhost:8080{route}")

    assert response is not None
    assert response.status == 200
    assert page.locator("body").inner_text().strip()
    assert expected_text in page.locator("body").inner_text()