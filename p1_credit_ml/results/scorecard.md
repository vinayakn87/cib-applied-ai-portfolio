# Scorecard: training and validation

seed 42; default = charged off within 36 months; train FY2010-FY2016, validation FY2022, test FY2023

The bins, points and coefficients are fitted on the training years. The calibration, the
model's cut-off and the baseline's threshold are chosen on the validation year. The test year
is not scored here: p1-evaluate scores it once, with everything below fixed.

## Ranking and calibration

| split | loans | defaults |
|---|---|---|
| train | 323,012 | 5,370 |
| validation | 41,773 | 793 |

| split | auc | gini | ks | brier |
|---|---|---|---|---|
| train | 0.7276 | 0.4553 | 0.3224 | 0.0161 |
| validation (raw) | 0.7078 | 0.4157 | 0.3063 | 0.0184 |
| validation (calibrated) | 0.7078 | 0.4157 | 0.3063 | 0.0184 |

The raw scorecard PDs are too low on validation (mean 1.29% against an
observed 1.90%), so they are calibrated with Platt scaling fitted on validation:
calibrated log-odds = 0.7531 * raw log-odds -0.5858.
A slope below 1 means the raw PDs were too spread out. Ranking, and so AUC, is unchanged.

Validation year, by PD decile:

| decile | loans | raw_pd | calibrated_pd | observed |
|---|---|---|---|---|
| 1 | 4,178 | 0.0012 | 0.0036 | 0.0029 |
| 2 | 4,177 | 0.0021 | 0.0054 | 0.0031 |
| 3 | 4,177 | 0.0029 | 0.0067 | 0.0089 |
| 4 | 4,177 | 0.0042 | 0.0089 | 0.0115 |
| 5 | 4,178 | 0.0064 | 0.0123 | 0.0148 |
| 6 | 4,177 | 0.0105 | 0.0178 | 0.0215 |
| 7 | 4,177 | 0.0145 | 0.0227 | 0.0208 |
| 8 | 4,177 | 0.0192 | 0.0279 | 0.0206 |
| 9 | 4,177 | 0.0252 | 0.0342 | 0.0299 |
| 10 | 4,178 | 0.0425 | 0.0504 | 0.0558 |

## Cut-off

Risk limit: 0.95%, the highest default rate accepted among fast-tracked loans
(configs/base.yaml, policy). The cut-off is the one with the largest fast-track share within
the limit. Fast track means PD below the cut-off.

| cut-off (PD below) | fast-track share | default rate among fast-tracked | share of all defaults |
|---|---|---|---|
| 0.44% | 10.0% | 0.29% | 1.5% |
| 0.61% | 20.0% | 0.30% | 3.2% |
| 0.76% | 30.0% | 0.50% | 7.8% |
| 1.01% | 40.0% | 0.66% | 13.9% |
| 1.52% | 50.0% | 0.82% | 21.7% |
| **1.84% (chosen)** | 56.2% | 0.92% | 27.2% |
| 2.01% | 59.9% | 1.04% | 32.9% |
| 2.45% | 70.0% | 1.19% | 44.0% |
| 3.08% | 79.9% | 1.30% | 54.7% |
| 3.95% | 90.0% | 1.49% | 70.5% |

## Baseline rule

A rule a team could use without a model: fast-track businesses that have run for more than 2
years when the loan is large enough. Its threshold is chosen the same way as the cut-off.

- Chosen: loan amount above $150,000. Validation fast-track share 34.9%, default rate
  0.68%. The model: 56.2% at
  0.92%.
- The rule first written in the problem statement used the SBA guarantee share instead:
  no threshold keeps within the limit. Guarantee share does not rank risk in one direction: loans with a 75%
  guarantee default least and loans with 85% most.

## Feature sign check

A scorecard fitted with every feature, on the training years. More points must mean a bin with a
lower default rate, so each coefficient must have the sign that makes points follow the WoE.
Features where it does not are left out of the model (`excluded_features` in configs/base.yaml).
Training default rates are shown for the two-value features.

| feature | coefficient | points follow WoE | in the model | training default rate by value |
|---|---|---|---|---|
| loan_amount | -0.614 | yes | yes |  |
| guarantee_share | -0.264 | yes | yes |  |
| jobs_supported | -0.200 | yes | yes |  |
| is_franchise | +0.038 | no | no | 0: 1.67%, 1: 1.61% |
| is_revolver | +0.465 | no | no | 0: 1.43%, 1: 2.18% |
| has_collateral | -0.422 | yes | yes | 0: 2.97%, 1: 1.15% |
| naics_sector | -0.751 | yes | yes |  |
| processing_method | -0.419 | yes | yes |  |
| business_type | -0.147 | yes | yes |  |
| business_age | -0.724 | yes | yes |  |

## Features by information value (training years)

| feature | bins | iv | gini |
|---|---|---|---|
| loan_amount | 6 | 0.666 | 0.3967 |
| processing_method | 4 | 0.3409 | 0.2963 |
| guarantee_share | 3 | 0.2962 | 0.2552 |
| has_collateral | 2 | 0.2158 | 0.2239 |
| naics_sector | 6 | 0.084 | 0.1391 |
| jobs_supported | 6 | 0.0801 | 0.1374 |
| business_age | 4 | 0.0523 | 0.114 |
| business_type | 2 | 0.0274 | 0.0586 |

Bins, WoE and points for every feature: `results/scorecard_table.csv`.
Model file: `p1_credit_ml/artifacts/model.joblib`, version 1, config hash
48d64ae9d66f. MLflow run `e61682dec74d4c5cbddfe0f5dc8cdc21`.
