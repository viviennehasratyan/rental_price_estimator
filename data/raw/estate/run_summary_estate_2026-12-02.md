# Run summary: estate, 2026-12-02

## Run

| Item | Value |
|---|---|
| Source website | estate.am |
| Run started | 2026-12-02T12:51:42+04:00 (Asia/Yerevan) |
| Run finished | 2026-12-02T12:55:56+04:00 (Asia/Yerevan) |
| Duration | 254 s |
| Scraper version | 0.1.0 (not a git checkout) |
| Limits | limit=500 listings, max_pages=5 search pages |
| Request settings | delay 3 s + up to 1 s jitter, timeout 20 s, retries 2 (server errors and timeouts only) |
| Access approval | Written permission from the Estate.am team received 2026-12-02: one-time automated collection, academic non-commercial use, no personal data, Estate.am credited as source (docs/permissions/estate.md). |

## Outcome

Stop reason: `completed`. All discovered listings were processed and pagination ended.

## Counts

| Measure | Count |
|---|---|
| Search pages retrieved | 4 |
| Listing URLs discovered | 67 |
| Repeated links skipped (each URL is fetched once per run) | 0 |
| Listing pages successfully retrieved | 67 |
| Records successfully extracted | 67 (62 success, 5 partial) |
| Retrieval failures | 0 |
| Parsing failures | 0 |
| Discovered but not attempted (run stopped early) | 0 |

## Fields that could not be extracted reliably

Based on 67 extracted records.

- Never available in this run: final_url, status, year_built, latitude, longitude, primary_image_url
- Available for only some records: rental_period (62/67), bedrooms (64/67), bathrooms (65/67), construction_type (65/67), is_new_build (43/67), price_status (62/67), price_amount (62/67), currency (62/67), amenities (66/67)
- Parse warnings (5): 121214: price: unexpected format 'Վարձակալություն - պայման.'; 118041: price: unexpected format 'Վարձակալություն - պայման.'; 73131: price: unexpected format 'Վարձակալություն - պայման.'; 82205: price: unexpected format 'Վարձակալություն - պայման.'; 49418: price: unexpected format 'Վարձակալություն - պայման.'
- Intentional changes (0): none

## Access restrictions and issues

- none

## Structural validation

| Check | Result | Detail |
|---|---|---|
| Listings CSV exists and decodes as UTF-8 | pass |  |
| Listings CSV header matches guideline section 5 | pass |  |
| Every CSV row has 35 fields | pass |  |
| Identity fields present (external_id required for successful records) | pass |  |
| retrieval_status and price_status use allowed values | pass |  |
| JSONL has one valid JSON object per line with the expected keys | pass |  |
| CSV row count equals JSONL line count | pass | CSV 67 rows, JSONL 67 lines |
| Same external IDs in CSV and JSONL, no duplicates | pass |  |
| Errors CSV exists with the guideline section 8 header | pass |  |

## Output files

- `listings_estate_2026-12-02.csv` (67 rows)
- `listings_estate_2026-12-02.jsonl` (67 lines)
- `errors_estate_2026-12-02.csv` (0 rows)
- `run_summary_estate_2026-12-02.md` (this file)

## Data dictionary notes

- Multi-value CSV columns (`amenities`, `image_urls`, `image_positions`) separate values with `|`. A literal `|` inside a value is written as `\|` and a literal backslash as `\\`.
- CSV files are UTF-8 with a byte-order mark, so Excel shows Armenian correctly; pandas reads them with default settings.
- Timestamps are ISO 8601 with a UTC offset.
- `retrieval_status`: `success` (all fields read as expected), `partial` (see `parse_warnings` in the JSONL), `failed` (page could not be retrieved or parsed; see the errors file).
- Phone numbers and email addresses inside titles and descriptions are replaced with `[PHONE]` and `[EMAIL]`; each replacement is recorded in the JSONL `parse_warnings` as a `note:` entry.
- Values are kept as displayed by the source; nothing is translated, converted or normalized.
