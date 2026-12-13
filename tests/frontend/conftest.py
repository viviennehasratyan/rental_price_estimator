import pytest
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8080"


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(10_000)

        yield page

        browser.close()