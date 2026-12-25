# Scorecard (optbinning)

seed 42; default = charged off within 36 months; train FY2010-FY2016, validation FY2022, test FY2023

Binning and coefficients are fitted on the training years only. The test year is not scored
here; it is scored once, at evaluation.

## Ranking and calibration

| split | loans | defaults | auc | gini | ks | brier |
|---|---|---|---|---|---|---|
| train | 323,012 | 5,370 | 0.7281 | 0.4563 | 0.3284 | 0.0161 |
| validation | 41,773 | 793 | 0.716 | 0.4321 | 0.3236 | 0.0184 |

## Features by information value (training years)

| feature | bins | iv | gini | selected |
|---|---|---|---|---|
| loan_amount | 6 | 0.666 | 0.3967 | 1 |
| processing_method | 4 | 0.3409 | 0.2963 | 1 |
| guarantee_share | 3 | 0.2962 | 0.2552 | 1 |
| has_collateral | 2 | 0.2158 | 0.2239 | 1 |
| naics_sector | 6 | 0.084 | 0.1391 | 1 |
| jobs_supported | 6 | 0.0801 | 0.1374 | 1 |
| business_age | 4 | 0.0523 | 0.114 | 1 |
| is_revolver | 2 | 0.0424 | 0.0983 | 1 |
| business_type | 2 | 0.0274 | 0.0586 | 1 |
| is_franchise | 2 | 0.0001 | 0.0026 | 1 |

Bins, WoE and points for every feature: `results/scorecard_table.csv`.
MLflow run `b3abfe24cbd946e29f2ca8e738aa7f40`.
