# Rental Price Estimator

An algorithmic rental housing marketplace and fair-price estimation platform focused initially on the Armenian real estate market.

## Project Overview

The platform aims to connect property owners with renters while providing data-driven insights into rental market prices.

Our system will collect publicly available rental listing information from permitted sources, clean and analyze the data, calculate neighborhood price indexes, and identify potentially overpriced or suspicious listings.

## Core Features

- Rental property marketplace
- Interactive Yerevan map
- Property search and filtering
- Owner and renter accounts
- Reviews, ratings and messaging
- Automated rental listing collection
- Data cleaning and anomaly detection
- Algorithmic fair-price estimation
- Neighborhood rental price analytics

## Technology Stack

| Component        | Technologies        |
| ---------------- | ------------------- |
| Frontend         | React, TypeScript   |
| Backend          | Python, FastAPI     |
| Database         | PostgreSQL, PostGIS |
| Data Collection  | Scrapy, Playwright  |
| Data Processing  | Pandas, NumPy       |
| Machine Learning | Scikit-learn        |
| Containerization | Docker              |
| Infrastructure   | AWS, Terraform      |
| CI/CD            | GitHub Actions      |

## Repository Structure

```text
frontend/             # Web application
backend/              # REST API
data-pipeline/        # Scraping and data processing
ml-engine/            # Price estimation and anomaly detection
database/             # Database migrations and seeds
infrastructure/       # Terraform and cloud infrastructure
docs/                 # Technical documentation
```

## Development Workflow

- `main`: stable production branch
- `dev`: integration branch
- `feature/*`: individual development tasks

All feature changes should be submitted through Pull Requests.

## Project Status

Currently in the initial project setup and architecture phase.

## Team

Developed by a team of five university students.

## RentScope application

The web application (React frontend, FastAPI backend, fair-rent model) lives in
`frontend/`, `backend/` and `ml-engine/`.

- Setup, local run, training and API: [docs/rentscope-app.md](docs/rentscope-app.md)
- Model evaluation: [docs/model-evaluation.md](docs/model-evaluation.md)
- AWS deployment: [deploy/AWS_DEPLOYMENT.md](deploy/AWS_DEPLOYMENT.md)
