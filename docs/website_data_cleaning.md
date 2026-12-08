
# Website Data Cleaning and Normalization

## 1. Overview

This document describes the cleaning and normalization of rental listing datasets collected from WSE.am and Kvartal.am.

The objective is to transform the raw records into a standardized structure compatible with the existing rental price estimator database schema, without modifying the database or the existing Bnakaran and Estate cleaning logic.

## 2. Input Datasets

| Source folder | Input file | Records |
|---|---|---:|
| wse.am | wse_yerevan_rentals.csv | 158 |
| kvartal.am | yerevan_rentals_handoff.csv | 103 |
| **Total** | | **261** |

The original CSV files are preserved in `data/raw/`.

Note: The Kvartal handoff contains 96 records from kvartal.am and 7 records from list.am. The original `source` field is preserved.

## 3. Output Files

| Output | Records |
|---|---:|
| data/processed/wse.am/wse_am_yerevan_rentals_cleaned.csv | 158 |
| data/processed/kvartal.am/kvartal_am_yerevan_rentals_cleaned.csv | 103 |
| data/processed/website_quality_issues.csv | 4 |

The two cleaned datasets use the same column structure.

## 4. Source-to-Normalized Column Mapping

| Original field | Normalized field | Transformation |
|---|---|---|
| source | source | Preserved |
| external_id | external_id | Preserved |
| listing_url | listing_url | Preserved |
| property_type | property_type | Converted to uppercase accepted category |
| transaction_type | transaction_type | Lowercase: rent or sale |
| district | district | Validated against database districts |
| address | address | Preserved |
| price | price_amount | Converted to numeric Decimal and stored in AMD |
| currency | currency | Normalized to AMD |
| price_period | rental_period | Validated against accepted rental periods |
| original_price | price_original_text | Original advertised price text preserved |
| area_sqm | area_value | Converted to numeric Decimal |
| — | area_unit | Set to sqm because the source explicitly provides area_sqm |
| rooms | rooms | Converted to integer |
| floor | floor | Converted to integer; missing values remain null |
| total_floors | total_floors | Converted to integer; missing values remain null |
| latitude | latitude | Converted to numeric Decimal |
| longitude | longitude | Converted to numeric Decimal |
| published_at | published_at | Parsed separately; missing dates remain null |
| scraped_at | scraped_at | Preserved separately |

Additional raw values are retained in the cleaned files for traceability.

## 5. Cleaning Rules

- Original raw files are never overwritten.
- Source IDs and listing URLs are preserved.
- Property types are mapped to accepted database categories.
- Transaction types are restricted to `rent` and `sale`.
- Rental periods are retained only when explicitly provided and valid.
- All valid processed rental prices are stored in AMD.
- USD prices are converted using a fixed exchange rate of 1 USD = 359.84 AMD.
- AMD prices are kept unchanged.
- Converted prices are rounded to two decimal places using ROUND_HALF_UP.
- The fixed rate is based on the Central Bank of Armenia reference rate dated December 4, 2026.
- Original advertised price text is preserved in `price_original_text`.
- Area is expressed in square metres because both source datasets explicitly provide `area_sqm`.
- Missing optional values remain null.
- Publication dates are not inferred from scraping timestamps.
- Districts are not guessed from street names.
- Original source identity is preserved, including list.am records in the Kvartal handoff.

## 6. Data Quality Findings

### Missing values

WSE.am:
- No missing values in the inspected core listing fields.
- All 158 publication dates are missing.

Kvartal.am:
- Four districts were initially missing.
- One district was identified as Ajapnyak from an explicit statement in the listing description.
- Three districts remain unknown.
- 27 records have missing floor and total-floor values.
- 96 publication dates are missing.

Missing publication dates and optional floor values remain null.

### Duplicates

No duplicate external IDs or listing URLs were found in either dataset.

### Unresolved records

| External ID | Address | Issue |
|---|---|---|
| 170900 | Leningradyan | District missing |
| 170891 | Leningradyan | District missing |
| 170892 | M. Melkonyan St | District missing |

These districts were not inferred because the available information was insufficient.

### Special record

The record with external ID `995415660` belongs to list.am, although it was included in the Kvartal handoff file. Its description explicitly identifies Ajapnyak, so the normalized district was set to Ajapnyak. This inference is documented in the quality-issues CSV.

## 7. Validation Results

| Validation | WSE.am | Kvartal handoff |
|---|---:|---:|
| Records checked | 158 | 103 |
| Validation problems | 0 | 0 |
| Duplicate external IDs | 0 | 0 |
| Missing districts | 0 | 3 |

The checks covered:
- Required source, external ID and listing URL.
- Valid property types and transaction types.
- Valid rental periods for rental listings.
- District names against the database reference values.
- Positive specified prices stored in AMD.
- Currency normalization and USD-to-AMD conversion.
- Positive area values and square-metre units.
- Floor and total-floor constraints.
- Coordinate completeness and valid geographic ranges.

These checks establish compatibility with the tested database value constraints. Actual database insertion and foreign-key validation have not been performed.

## 8. Running the Pipeline

Run commands from the project root.

Load and normalize the datasets:

```powershell
python -m cleaning.main
```

Export the cleaned WSE.am and Kvartal.am datasets:

```powershell
python -m cleaning.export_websites
```

The export script writes the two cleaned CSV files and the separate quality-issues CSV.

## 9. Files Added or Modified

New:
- `cleaning/export_websites.py`
- `docs/website_data_cleaning.md`
- `data/processed/wse.am/`
- `data/processed/kvartal.am/`
- `data/processed/website_quality_issues.csv`

Modified:
- `cleaning/loader.py` — added the two new raw dataset paths.
- `cleaning/normalizer.py` — added source-specific normalization and dispatch for WSE.am and Kvartal.am.

The existing Bnakaran and Estate normalization logic and database schema were kept unchanged.

## 10. Conclusion

A total of 261 records from the two new handoff datasets were normalized and exported.

Both cleaned datasets passed the implemented validation checks. Three Kvartal records retain unknown districts and are documented for future review.

The cleaned CSVs are prepared for the next database-loading stage, subject to resolving or explicitly accepting the remaining data-quality issues and validating database source references and foreign-key relationships.
