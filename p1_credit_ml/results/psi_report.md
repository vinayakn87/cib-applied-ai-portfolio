# Stability: training years against later years

seed 42; default = charged off within 36 months; train FY2010-FY2016, validation FY2022, test FY2023

Population stability index (PSI) of the score and of each feature, with the training years
(FY2010-FY2016) as the expected mix. Numeric values are cut at the training deciles;
categories and flags use their own values. Thresholds (configs/base.yaml): above 0.1 is
watched, above 0.25 triggers a review.

| feature | FY2022 | FY2023 |
|---|---|---|
| score (PD) | 0.113 (watch) | 0.077 (stable) |
| loan_amount | 0.093 (stable) | 0.073 (stable) |
| guarantee_share | 0.125 (watch) | 0.062 (stable) |
| jobs_supported | 0.024 (stable) | 0.015 (stable) |
| is_franchise | 0.042 (stable) | 0.032 (stable) |
| is_revolver | 0.007 (stable) | 0.000 (stable) |
| has_collateral | 0.032 (stable) | 0.020 (stable) |
| naics_sector | 0.056 (stable) | 0.077 (stable) |
| processing_method | 0.952 (review) | 0.968 (review) |
| business_type | 0.061 (stable) | 0.087 (stable) |
| business_age | 0.419 (review) | 0.436 (review) |

Above the review threshold in either year: processing_method, business_age.

**processing_method** (FY2010-FY2016 against FY2023):
- Preferred Lenders Program: 26.7% to 49.2%
- Small Loan Advantage Initiative: 8.1% to 0.0%
- SBA Express Program: 49.2% to 43.1%
- 7a General: 8.3% to 5.5%

**business_age** (FY2010-FY2016 against FY2023):
- 2 years or less: 11.2% to 20.3%
- other: 7.1% to 0.0%
- more than 2 years: 67.2% to 61.9%
- startup: 14.5% to 17.7%

## What triggers a retraining review

These are the rules a model owner would apply each quarter to newly approved loans. The data
here has one validation and one test year, so they are applied to those years above.

1. **Score PSI above 0.25**: the mix of applicants has moved enough that the cut-off, a PD
   value, fast-tracks a different share than planned. Review the fast-track share and the
   cut-off.
2. **Feature PSI above 0.25**: find out why (a new SBA program, a change in how a field is
   recorded, or a real change in applicants) before trusting the score for that group.
3. **Fast-track default rate above the risk limit**, once loans have run long enough to show
   defaults: the hard trigger. Retrain or recalibrate on recent years, and lower the cut-off
   until then.

PSI shows that the inputs moved, not that the model got worse. A breach of rule 3 is what
shows the model failing its purpose, and it arrives late, because defaults take up to
36 months to appear. Rules 1 and 2 are the early warning.
