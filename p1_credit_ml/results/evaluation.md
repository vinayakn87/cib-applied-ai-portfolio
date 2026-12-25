# Evaluation: test year FY2023

seed 42; default = charged off within 36 months; train FY2010-FY2016, validation FY2022, test FY2023

The test year is scored once, with the model file from p1-scorecard: bins, points,
calibration, the cut-off (PD below 1.84%) and the baseline's threshold were all fixed on
the training and validation years. Model version 1, config hash
48d64ae9d66f. Intervals are 95% bootstrap intervals (2,000
resamples of the test loans, seed 42). The risk limit, 0.95%, was approved by
Vinayak on 2026-12-25, before the test year was scored.

## Result: FAIL

| criterion | result | target | |
|---|---|---|---|
| Risk limit: default rate among fast-tracked loans, upper end of the interval | 1.17% (measured 1.05%) | at most 0.95% | fail |
| Baseline: fast-track share, scorecard against baseline | 53.7% against 31.3% | higher | pass |

- Scorecard fast-track share: 53.7% (53.3% to 54.2%),
  default rate among them 1.05% (0.93% to 1.17%).
- Baseline fast-track share: 31.3% (30.9% to 31.7%),
  default rate among them 1.00% (0.86% to 1.17%).
- Difference in fast-track share: +22.4
  percentage points (22.0 to
  22.8).

**Ranking against level.** The fast-track default rate (1.05%) is below half of the test year's own default rate (1.44%), so the ranking held. The breach of the fixed limit comes from all loans being riskier: the test year's default rate is 2.88%, against 1.90% in validation.

![Fast-track share against default rate](fast_track_vs_default_rate.png)

## Operating points

| rule | threshold | FY2022 share | FY2022 default rate | FY2023 share | FY2023 default rate | FY2023 share of all defaults |
|---|---|---|---|---|---|---|
| Scorecard | PD below 1.84% | 56.2% | 0.92% | 53.7% | 1.05% | 19.5% |
| Baseline | existing business, loan above $150,000 | 34.9% | 0.68% | 31.3% | 1.00% | 10.9% |

Loans: 41,773 in FY2022 (793 defaults, 1.90%), 50,248 in FY2023 (1,448 defaults, 2.88%).

## Sensitivity to the risk limit

For information, not part of pass or fail. Each limit gets its own cut-off and threshold,
chosen on validation.

| risk limit | scorecard cut-off | scorecard share | scorecard default rate | measured rate within limit | baseline threshold | baseline share | baseline default rate |
|---|---|---|---|---|---|---|---|
| 0.63% | 0.97% | 34.2% | 0.54% | yes | $200,000 | 28.2% | 0.96% |
| 1.27% | 2.92% | 75.8% | 1.76% | no | $40,000 | 52.9% | 2.36% |

## Slices of the test year

Scorecard at the fixed cut-off.

| slice | group | loans | default rate | fast-track share | fast-track default rate |
|---|---|---|---|---|---|
| business age | more than 2 years | 31,120 | 2.88% | 56.3% | 1.29% |
| business age | 2 years or less | 10,221 | 3.99% | 37.4% | 0.58% |
| business age | startup | 8,888 | 1.63% | 63.6% | 0.62% |
| business age | other | 19 | 0.00% | 57.9% | 0.00% |
| loan size | under $150k | 21,339 | 4.98% | 10.6% | 2.53% |
| loan size | $150k to $350k | 11,585 | 2.47% | 66.3% | 1.73% |
| loan size | $350k to $1m | 10,712 | 0.77% | 97.6% | 0.73% |
| loan size | $1m and over | 6,612 | 0.26% | 100.0% | 0.26% |
| SBA processing method | Preferred Lenders Program | 24,739 | 1.61% | 84.8% | 1.06% |
| SBA processing method | SBA Express Program | 21,652 | 4.48% | 14.1% | 0.85% |
| SBA processing method | 7a General | 2,753 | 0.94% | 88.4% | 0.94% |
| SBA processing method | all other methods | 1,104 | 4.80% | 48.6% | 2.05% |
| loan type | term loan | 34,812 | 2.25% | 70.9% | 1.05% |
| loan type | revolving line | 15,436 | 4.31% | 15.0% | 1.00% |
| industry (NAICS sector) | construction | 6,685 | 3.11% | 36.6% | 1.59% |
| industry (NAICS sector) | accommodation and food services | 6,552 | 2.08% | 64.6% | 0.57% |
| industry (NAICS sector) | retail trade | 6,129 | 3.34% | 50.3% | 0.91% |
| industry (NAICS sector) | other services | 4,682 | 2.80% | 53.9% | 0.83% |
| industry (NAICS sector) | professional, scientific, and technical services | 4,610 | 3.43% | 53.8% | 1.49% |
| industry (NAICS sector) | health care and social assistance | 4,389 | 1.41% | 81.6% | 0.84% |
| industry (NAICS sector) | transportation and warehousing | 3,326 | 6.19% | 23.8% | 2.53% |
| industry (NAICS sector) | manufacturing | 3,009 | 1.66% | 67.8% | 1.03% |
| industry (NAICS sector) | administrative and support and waste management services | 2,918 | 2.16% | 42.7% | 0.72% |
| industry (NAICS sector) | wholesale trade | 2,234 | 3.98% | 48.2% | 1.39% |
| industry (NAICS sector) | arts, entertainment, and recreation | 1,817 | 2.04% | 57.8% | 0.67% |
| industry (NAICS sector) | real estate and rental and leasing | 1,284 | 2.73% | 74.9% | 1.66% |
| industry (NAICS sector) | finance and insurance | 801 | 2.50% | 67.9% | 1.10% |
| industry (NAICS sector) | educational services | 718 | 3.06% | 41.9% | 1.00% |
| industry (NAICS sector) | agriculture, forestry, fishing and hunting | 498 | 0.80% | 75.3% | 0.27% |
| industry (NAICS sector) | information | 449 | 4.01% | 39.6% | 2.25% |
| industry (NAICS sector) | mining, quarrying, and oil and gas extraction | 77 | 0.00% | 75.3% | 0.00% |
| industry (NAICS sector) | utilities | 51 | 7.84% | 56.9% | 6.90% |
| industry (NAICS sector) | management of companies and enterprises | 13 | 0.00% | 76.9% | 0.00% |
| industry (NAICS sector) | other or not given | 6 | 0.00% | 33.3% | 0.00% |
| business type | CORPORATION | 47,428 | 2.87% | 54.8% | 1.05% |
| business type | INDIVIDUAL | 2,303 | 3.39% | 30.9% | 1.13% |
| business type | PARTNERSHIP | 515 | 1.36% | 58.4% | 0.66% |
| business type | other | 2 | 0.00% | 100.0% | 0.00% |

## Calibration on the test year

| PD decile | loans | predicted | observed |
|---|---|---|---|
| 1 | 5,025 | 0.38% | 0.18% |
| 2 | 5,025 | 0.58% | 0.58% |
| 3 | 5,025 | 0.73% | 0.60% |
| 4 | 5,024 | 1.00% | 1.17% |
| 5 | 5,025 | 1.42% | 1.93% |
| 6 | 5,025 | 1.89% | 3.06% |
| 7 | 5,024 | 2.33% | 3.48% |
| 8 | 5,025 | 2.82% | 4.06% |
| 9 | 5,025 | 3.45% | 5.85% |
| 10 | 5,025 | 4.97% | 7.90% |

Mean predicted PD 1.96%, observed 2.88%. The calibration was fitted
on FY2022.

## Supporting metrics

| | FY2022 | FY2023 |
|---|---|---|
| Scorecard AUC | 0.7078 | 0.7384 |
| Scorecard Gini | 0.4157 | 0.4768 |
| Scorecard KS | 0.3063 | 0.3620 |
| Scorecard Brier score | 0.0184 | 0.0276 |
| Baseline Gini (two groups: fast track or not) | 0.2288 | 0.2101 |

PSI of the score and features: `results/psi_report.md`.
