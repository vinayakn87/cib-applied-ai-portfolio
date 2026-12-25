# Reasons for the score: five validation loans

Each reason is a feature whose points for this loan differ most from the average points that
feature gave training loans. Fewer points than average raise the PD (↑), more points lower it
(↓). The text comes from fixed templates (`src/p1_credit_ml/models/reasons.py`); no LLM is
involved. The reasons show what moved the score, not what causes default.

The loans are picked at fixed PD percentiles of the validation year. The same five
applications are in `examples/applications.json`, to send to the API.

## Example 1: PD percentile 5% of FY2022

```
Application example-1                      Model v1
Probability of default within 36 months:   0.37%
Band:   FAST TRACK         (cut-off: PD below 1.84%)
Score:  679 points

Main reasons for the score
  ↓ Loan amount $1,570,250 or more lowers the PD  (+39.5 points)
  ↓ SBA processing method: Preferred Lenders Program lowers the PD  (+10.1 points)
  ↓ SBA guarantee 50% to under 85% of the loan lowers the PD  (+7.7 points)

Application
  loan_amount: 1680300.0
  sba_guaranteed_amount: 1260225.0
  jobs_supported: 6
  naics_code: 811114
  processing_method: Preferred Lenders Program
  business_type: CORPORATION
  business_age: Existing or more than 2 years old
  franchise_code: None
  is_revolver: False
  has_collateral: True
```

Charged off within 36 months: no.

## Example 2: PD percentile 30% of FY2022

```
Application example-2                      Model v1
Probability of default within 36 months:   0.76%
Band:   FAST TRACK         (cut-off: PD below 1.84%)
Score:  651 points

Main reasons for the score
  ↓ Industry: real estate and rental and leasing (NAICS 53) lowers the PD  (+14.3 points)
  ↓ SBA processing method: Preferred Lenders Program lowers the PD  (+10.1 points)
  ↓ SBA guarantee 50% to under 85% of the loan lowers the PD  (+7.7 points)

Application
  loan_amount: 182500.0
  sba_guaranteed_amount: 136875.0
  jobs_supported: 2
  naics_code: 532490
  processing_method: Preferred Lenders Program
  business_type: CORPORATION
  business_age: Startup, Loan Funds will Open Business
  franchise_code: None
  is_revolver: False
  has_collateral: True
```

Charged off within 36 months: no.

## Example 3: PD percentile 55% of FY2022

```
Application example-3                      Model v1
Probability of default within 36 months:   1.80%
Band:   FAST TRACK         (cut-off: PD below 1.84%)
Score:  618 points

Main reasons for the score
  ↓ SBA processing method: 7a General lowers the PD  (+8.3 points)
  ↑ Loan amount $25,350 to under $150,850 raises the PD  (-7.9 points)
  ↑ SBA guarantee 85% or more of the loan raises the PD  (-5.7 points)

Application
  loan_amount: 50000.0
  sba_guaranteed_amount: 42500.0
  jobs_supported: 8
  naics_code: 541213
  processing_method: 7a General
  business_type: CORPORATION
  business_age: Existing or more than 2 years old
  franchise_code: None
  is_revolver: False
  has_collateral: True
```

Charged off within 36 months: no.

## Example 4: PD percentile 80% of FY2022

```
Application example-4                      Model v1
Probability of default within 36 months:   3.08%
Band:   FULL REVIEW         (cut-off: PD below 1.84%)
Score:  597 points

Main reasons for the score
  ↑ Industry: transportation and warehousing (NAICS 48) raises the PD  (-10.4 points)
  ↓ SBA processing method: Preferred Lenders Program lowers the PD  (+10.1 points)
  ↑ Business is 2 years old or less raises the PD  (-8.7 points)

Application
  loan_amount: 75400.0
  sba_guaranteed_amount: 64090.0
  jobs_supported: 3
  naics_code: 484121
  processing_method: Preferred Lenders Program
  business_type: CORPORATION
  business_age: New Business or 2 years or less
  franchise_code: None
  is_revolver: False
  has_collateral: True
```

Charged off within 36 months: no.

## Example 5: PD percentile 98% of FY2022

```
Application example-5                      Model v1
Probability of default within 36 months:   5.98%
Band:   FULL REVIEW         (cut-off: PD below 1.84%)
Score:  570 points

Main reasons for the score
  ↑ Loan amount under $12,650 raises the PD  (-22.8 points)
  ↑ Business is 2 years old or less raises the PD  (-8.7 points)
  ↑ No collateral raises the PD  (-7.8 points)

Application
  loan_amount: 7500.0
  sba_guaranteed_amount: 3750.0
  jobs_supported: 0
  naics_code: 441120
  processing_method: SBA Express Program
  business_type: CORPORATION
  business_age: New Business or 2 years or less
  franchise_code: None
  is_revolver: True
  has_collateral: False
```

Charged off within 36 months: no.
