# Run summary: bnakaran, 2026-12-02

## Run

| Item | Value |
|---|---|
| Source website | bnakaran.com |
| Run started | 2026-12-02T20:51:54+04:00 (Asia/Yerevan) |
| Run finished | 2026-12-02T20:55:40+04:00 (Asia/Yerevan) |
| Duration | 225 s |
| Scraper version | 0.1.0 (not a git checkout) |
| Limits | limit=500 listings, max_pages=6 search pages |
| Request settings | delay 3 s + up to 1 s jitter, timeout 20 s, retries 2 (server errors and timeouts only) |
| Access approval | Written permission from the Bnakaran.com team received 2026-12-02: one-time automated collection of Yerevan rental-apartment listings; use of rent, district, area, rooms and floor for the university project; non-disruptive request rate; no names or contact details of posters (docs/permissions/bnakaran.md). |

## Outcome

Stop reason: `completed`. All discovered listings were processed and pagination ended.

## Counts

| Measure | Count |
|---|---|
| Search pages retrieved | 5 |
| Listing URLs discovered | 58 |
| Repeated links skipped (each URL is fetched once per run) | 0 |
| Listing pages successfully retrieved | 58 |
| Records successfully extracted | 58 (58 success, 0 partial) |
| Retrieval failures | 0 |
| Parsing failures | 0 |
| Discovered but not attempted (run stopped early) | 0 |

## Fields that could not be extracted reliably

Based on 58 extracted records.

- Never available in this run: final_url, published_at, status, title, description, address, bedrooms, bathrooms, construction_type, year_built, is_new_build, latitude, longitude, amenities, image_urls, image_positions, primary_image_url
- Available for only some records: rental_period (56/58), price_amount (56/58), currency (56/58)
- Parse warnings (0): none
- Intentional changes (4): 73132: transaction_type: the listing page category is 'Բնակարան վաճառք', but the listing is in the lease search; the price is its lease price from that search; 101878: transaction_type: the listing page category is 'Բնակարան վաճառք', but the listing is in the lease search; the price is its lease price from that search; 111560: transaction_type: the listing page category is 'Բնակարան վաճառք', but the listing is in the lease search; the price is its lease price from that search; 109508: transaction_type: the listing page category is 'Բնակարան վաճառք', but the listing is in the lease search; the price is its lease price from that search

## Access restrictions and issues

- none

## Structural validation

| Check | Result | Detail |
|---|---|---|
| Listings CSV exists and decodes as UTF-8 | pass |  |
| Listings CSV header matches guideline section 5 | pass |  |
| Every CSV row has 36 fields | pass |  |
| Identity fields present (external_id required for successful records) | pass |  |
| retrieval_status and price_status use allowed values | pass |  |
| JSONL has one valid JSON object per line with the expected keys | pass |  |
| CSV row count equals JSONL line count | pass | CSV 58 rows, JSONL 58 lines |
| Same external IDs in CSV and JSONL, no duplicates | pass |  |
| CSV parse_warnings match the JSONL | pass |  |
| Errors CSV exists with the guideline section 8 header | pass |  |

## Output files

- `listings_bnakaran_2026-12-02.csv` (58 rows)
- `listings_bnakaran_2026-12-02.jsonl` (58 lines)
- `errors_bnakaran_2026-12-02.csv` (0 rows)
- `run_summary_bnakaran_2026-12-02.md` (this file)

## Data dictionary notes

- Multi-value CSV columns (`amenities`, `image_urls`, `image_positions`, `parse_warnings`) separate values with `|`. A literal `|` inside a value is written as `\|` and a literal backslash as `\\`. An empty cell means no values.
- CSV files are UTF-8 with a byte-order mark, so Excel shows Armenian correctly; pandas reads them with default settings.
- Timestamps are ISO 8601 with a UTC offset.
- `retrieval_status`: `success` (all fields read as expected), `partial` (see `parse_warnings` in the CSV or JSONL), `failed` (page could not be retrieved or parsed; see the errors file).
- Phone numbers and email addresses inside titles and descriptions are replaced with `[PHONE]` and `[EMAIL]`; each replacement is recorded in `parse_warnings` (CSV and JSONL) as a `note:` entry, which does not make the record partial.
- Values are kept as displayed by the source; nothing is translated, converted or normalized.
