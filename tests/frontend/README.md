
# Frontend Tests

Browser-based tests for the RentScope Armenia frontend, built with
Pytest and Playwright.

## Requirements

- Python 3.12+
- Pytest
- Playwright Python package
- Chromium browser
- RentScope application running through Docker Compose

## Setup

Install the testing dependencies:

```bash
pip install pytest playwright
python -m playwright install chromium
```

Start the application from the project root:

```bash
docker compose up -d
```

The frontend should be available at:

http://localhost:8080

## Run Tests

Run all frontend tests:

```bash
python -m pytest tests/frontend/ -v
```

Run a specific test file:

```bash
python -m pytest tests/frontend/test_estimator.py -v
```

## Test Coverage

### Page Smoke Tests
- Main page loads successfully.
- Estimator page loads.
- Market Explorer page loads.
- Risk Analysis page loads.
- About page loads.

### Rent Estimator
- Required-field validation.
- Successful rent estimation.
- Estimated rent and supporting information are displayed.

### Risk Analysis
- Anomaly categories are displayed.
- Anomaly summary data is loaded.
- Flagged listing information is displayed.
- Risk detection methodology is explained.
