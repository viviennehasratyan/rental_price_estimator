# RentScope model evaluation report

Generated from `ml-engine/models/model_card.json` (model **rentscope-20261210-1551-extra-trees**, trained 2026-12-10 15:51 UTC).

## Data

- Source: team PostgreSQL database loaded from `data/processed/yerevan_rentals_modeling.csv` with `cleaning/import_to_db.py`
- Rows loaded: 14,949; usable monthly rent rows: 14,949
- Left out of fitting as extreme rent per m² (3 x IQR on log scale): 17 (they stay in the database and on the Listing Risk page)
- Rows used: 14,932 (train 11,947 / test 2,985)
- Sources: List.am 14,566, WSE.am 158, Kvartal.am 93, Estate.am 62, Bnakaran.com 53

## Features and target

- Features: district, area_sqm, rooms, floor, total_floors, floor_ratio (floor_ratio = floor / total floors)
- Target: monthly rent in AMD, fitted on the log scale and converted back for every metric below

## Validation method

Group hold-out (20% of apartments) + 5-fold GroupKFold CV on the rest; repeated listings of one apartment never span train and test.

## Cross-validation (training part, 5 grouped folds)

| Model | MAE (AMD) | RMSE (AMD) | R² | Median abs. % error |
|---|---|---|---|---|
| Ridge regression | 94,744 | 171,246 | 0.517 | 14.5% |
| Random forest | 89,676 | 146,943 | 0.644 | 14.0% |
| Extra trees (selected) | 88,483 | 146,809 | 0.645 | 13.8% |
| Gradient boosting | 89,779 | 148,045 | 0.639 | 13.9% |

## Held-out test set (apartments never seen in training)

| | MAE (AMD) | RMSE (AMD) | R² |
|---|---|---|---|
| Extra trees | 90,761 | 150,633 | 0.647 |
| Median-price baseline | 150,304 | 262,386 | -0.070 |

Median absolute percentage error on test: 14.2%.

## Prediction interval

80% interval from quantiles of out-of-fold log residuals (split-conformal style). Coverage on the held-out test set: **79.8%**.

## Permutation importance (held-out set, log-MAE increase)

| Feature | Importance |
|---|---|
| area_sqm | 0.0907 |
| district | 0.0768 |
| rooms | 0.0195 |
| total_floors | 0.0175 |
| floor | 0.0041 |
| floor_ratio | 0.0003 |

## Safeguards at prediction time

- Districts with fewer than 15 training listings get no estimate (currently: Nubarashen).
- Inputs outside the training range are refused; inputs outside the 1st–99th percentile get a warning.
- The advertised price is never used as a feature.

## Limitations

- Asking prices, not contract prices; one collection period (December 2026), so no time trend.
- Condition, renovation, furniture and heating are mostly missing in the sources and are not modelled.
- List.am supplies about 98% of records, so its coverage shapes the model.
- Comparison with the team's earlier Extra Trees run (R² 0.68 on a random split): the grouped split here is stricter because repeated listings of one apartment cannot leak between train and test.
