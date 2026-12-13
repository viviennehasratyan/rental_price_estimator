import os

import pytest
import requests


BASE_URL = os.getenv("RENTSCOPE_BASE_URL", "http://localhost:8080")


@pytest.fixture(scope="session")
def api_client():
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})

    try:
        response = session.get(f"{BASE_URL}/api/health", timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        pytest.exit(
            f"RentScope API is unavailable at {BASE_URL}: {exc}",
            returncode=1,
        )

    yield session
    session.close()


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL