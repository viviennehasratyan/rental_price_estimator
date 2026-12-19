# RentScope Armenia — QA Test Suite

Automated API and frontend tests for the RentScope Armenia application.

## Test Stack

- **Pytest** — test framework
- **Requests** — API testing
- **Playwright** — browser automation
- **Chromium** — frontend browser

## Project Structure

```text
tests/
├── api/          # Backend API tests
├── frontend/     # Browser-based frontend tests
├── conftest.py   # Shared API fixtures
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.12+
- RentScope application running through Docker Compose
- Chromium browser for frontend tests

## Installation

From the project root:

```bash
pip install -r tests/requirements.txt
python -m playwright install chromium
```

## Start the Application

```bash
docker compose up -d
```

The frontend is available at:

http://localhost:8080

## Running Tests

Run the complete test suite:

```bash
python -m pytest tests/ -v
```

Run API tests:

```bash
python -m pytest tests/api/ -v
```

Run frontend tests:

```bash
python -m pytest tests/frontend/ -v
```

## API Test Coverage

- Health endpoint
- Application metadata
- District market data and filters
- Rent estimation
- Property listings
- Anomaly detection
- Listing analysis

## Frontend Test Coverage

- Main page loading
- Estimator page loading
- Market Explorer page loading
- Risk Analysis page loading
- About page loading
- Rent estimator form validation
- Successful rent estimation
- Risk analysis and anomaly data display

## Configuration

The API test base URL can be configured using the `RENTSCOPE_BASE_URL` environment variable.

Default:

```text
http://localhost:8080
```

Example:

```bash
RENTSCOPE_BASE_URL=http://localhost:8080 python -m pytest tests/api/ -v
```

## Test Results

Latest verified results:

| Suite | Passed |
|---|---:|
| API | 60 |
| Frontend | 8 |
| **Total** | **68** |
