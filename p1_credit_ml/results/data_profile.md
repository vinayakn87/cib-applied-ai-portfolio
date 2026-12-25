# Data profile: SBA 7(a) loans

Written by `uv run task p1-profile` from the files as of 2026-09-30. Do not edit by hand.

## Source files

SBA FOIA 7(a) files, all as of 2026-09-30.

| File | Rows | MB |
|---|---|---|
| FOIA_7a_FY2000_FY2009_asof_260930.csv | 690,333 | 318.7 |
| FOIA_7a_FY2010_FY2019_asof_260930.csv | 545,751 | 255.3 |
| FOIA_7a_FY2020_Present_asof_260930.csv | 403,644 | 188.5 |
| Total | 1,639,728 | |

## Loans by approval fiscal year and status

Every loan in the files. The last fiscal year ends at the snapshot date.

| Approval FY | Loans | P I F | CHGOFF | EXEMPT | CANCLD | COMMIT |
|---|---|---|---|---|---|---|
| 2000 | 43,748 | 31,977 | 5,555 | 68 | 6,148 | 0 |
| 2001 | 42,958 | 31,819 | 5,445 | 59 | 5,635 | 0 |
| 2002 | 51,666 | 38,989 | 6,073 | 122 | 6,482 | 0 |
| 2003 | 67,306 | 49,873 | 9,096 | 150 | 8,187 | 0 |
| 2004 | 81,133 | 57,865 | 13,162 | 256 | 9,850 | 0 |
| 2005 | 95,900 | 63,355 | 20,675 | 406 | 11,464 | 0 |
| 2006 | 97,291 | 58,280 | 27,788 | 502 | 10,721 | 0 |
| 2007 | 99,606 | 55,290 | 32,407 | 573 | 11,336 | 0 |
| 2008 | 69,437 | 42,303 | 18,657 | 676 | 7,801 | 0 |
| 2009 | 41,288 | 30,785 | 5,392 | 459 | 4,652 | 0 |
| 2010 | 47,000 | 35,640 | 3,668 | 605 | 7,087 | 0 |
| 2011 | 53,710 | 41,524 | 3,147 | 957 | 8,082 | 0 |
| 2012 | 44,376 | 35,373 | 2,444 | 1,072 | 5,487 | 0 |
| 2013 | 46,395 | 36,418 | 2,422 | 1,576 | 5,979 | 0 |
| 2014 | 52,044 | 41,052 | 2,942 | 1,968 | 6,082 | 0 |
| 2015 | 63,461 | 48,535 | 3,812 | 3,074 | 8,040 | 0 |
| 2016 | 64,074 | 48,146 | 4,111 | 4,532 | 7,285 | 0 |
| 2017 | 62,430 | 43,262 | 4,398 | 8,419 | 6,351 | 0 |
| 2018 | 60,354 | 38,521 | 4,403 | 11,271 | 6,132 | 27 |
| 2019 | 51,907 | 29,250 | 3,207 | 13,214 | 6,221 | 15 |
| 2020 | 42,298 | 21,984 | 1,590 | 12,890 | 5,810 | 24 |
| 2021 | 51,856 | 21,418 | 1,447 | 22,309 | 6,559 | 123 |
| 2022 | 47,678 | 12,099 | 1,953 | 27,724 | 5,493 | 409 |
| 2023 | 57,362 | 9,412 | 2,150 | 38,689 | 5,649 | 1,462 |
| 2024 | 70,242 | 6,569 | 882 | 52,686 | 7,702 | 2,403 |
| 2025 | 78,078 | 2,884 | 177 | 57,702 | 14,124 | 3,191 |
| 2026 | 56,130 | 234 | 3 | 34,422 | 7,602 | 13,869 |

## Loan status

Status at the snapshot date, as coded in the file (see the data dictionary).

| Status | Loans | Share |
|---|---|---|
| P I F | 932,857 | 56.89% |
| EXEMPT | 296,381 | 18.08% |
| CANCLD | 201,961 | 12.32% |
| CHGOFF | 187,006 | 11.40% |
| COMMIT | 21,523 | 1.31% |

## Nulls by column

Over all loans. Empty fields in the file are loaded as null.

| Column | Nulls | Null rate |
|---|---|---|
| AsOfDate | 0 | 0.00% |
| Program | 0 | 0.00% |
| LocationID | 17 | 0.00% |
| BorrName | 0 | 0.00% |
| BorrStreet | 0 | 0.00% |
| BorrCity | 0 | 0.00% |
| BorrState | 0 | 0.00% |
| BorrZip | 0 | 0.00% |
| BankName | 17 | 0.00% |
| BankFDICNumber | 152,546 | 9.30% |
| BankNCUANumber | 1,599,693 | 97.56% |
| BankStreet | 17 | 0.00% |
| BankCity | 17 | 0.00% |
| BankState | 21 | 0.00% |
| BankZip | 17 | 0.00% |
| GrossApproval | 0 | 0.00% |
| SBAGuaranteedApproval | 0 | 0.00% |
| ApprovalDate | 0 | 0.00% |
| ApprovalFY | 0 | 0.00% |
| FirstDisbursementDate | 225,030 | 13.72% |
| ProcessingMethod | 0 | 0.00% |
| InitialInterestRate | 653,708 | 39.87% |
| FixedorVariableInterestInd | 653,707 | 39.87% |
| TermInMonths | 0 | 0.00% |
| NaicsCode | 19,779 | 1.21% |
| NaicsDescription | 19,781 | 1.21% |
| FranchiseCode | 1,503,825 | 91.71% |
| FranchiseName | 1,504,107 | 91.73% |
| ProjectCounty | 351 | 0.02% |
| ProjectState | 0 | 0.00% |
| SBADistrictOffice | 0 | 0.00% |
| CongressionalDistrict | 2,416 | 0.15% |
| BusinessType | 604 | 0.04% |
| BusinessAge | 2,129 | 0.13% |
| LoanStatus | 0 | 0.00% |
| PaidInFullDate | 706,870 | 43.11% |
| ChargeOffDate | 1,452,748 | 88.60% |
| GrossChargeOffAmount | 0 | 0.00% |
| RevolverStatus | 0 | 0.00% |
| JobsSupported | 63 | 0.00% |
| CollateralInd | 0 | 0.00% |
| SoldSecMrktInd | 1,248,606 | 76.15% |
| source_file | 0 | 0.00% |

## Business age codes by approval fiscal year, FY2010-FY2023

The coding changes part-way through FY2018 (problem statement, section 5).

| Business age | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (empty) | 20 | 19 | 23 | 48 | 101 | 173 | 194 | 219 | 528 | 536 | 191 | 0 | 1 | 0 |
| Change of Ownership | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4,246 | 6,141 | 5,551 | 6,619 | 4,983 | 5,043 |
| Existing or more than 2 years old | 3 | 1 | 3 | 3 | 2 | 8 | 5 | 4 | 24,443 | 27,417 | 23,011 | 26,708 | 24,184 | 30,434 |
| Existing, 5 or more years | 19,981 | 25,093 | 23,497 | 24,758 | 27,460 | 31,004 | 29,013 | 28,527 | 7,186 | 0 | 0 | 0 | 0 | 0 |
| Less than 3 years old but at least 2 | 2,895 | 3,088 | 2,648 | 2,695 | 3,195 | 4,115 | 4,115 | 4,334 | 1,169 | 0 | 0 | 0 | 0 | 0 |
| Less than 4 years old but at least 3 | 7,562 | 7,717 | 2,297 | 2,250 | 2,740 | 3,139 | 3,293 | 3,523 | 927 | 0 | 0 | 0 | 0 | 0 |
| Less than 5 years old but at least 4 | 2,205 | 2,238 | 2,183 | 2,085 | 2,318 | 3,159 | 2,990 | 2,932 | 808 | 0 | 0 | 0 | 0 | 0 |
| New Business or 2 years or less | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 16 | 3,172 | 9,508 | 10,127 | 11,666 |
| New, Less than 1 Year old | 4,237 | 4,556 | 4,654 | 4,842 | 5,509 | 7,807 | 10,186 | 8,627 | 2,383 | 0 | 0 | 0 | 0 | 0 |
| Startup, Loan Funds will Open Business | 5,874 | 6,473 | 6,411 | 7,088 | 7,582 | 10,080 | 9,735 | 9,968 | 9,887 | 8,623 | 6,460 | 8,991 | 8,357 | 10,195 |
| Unanswered | 4,223 | 4,525 | 2,660 | 2,626 | 3,137 | 3,976 | 4,543 | 4,296 | 8,767 | 9,174 | 3,913 | 30 | 26 | 24 |

## Loan mix by approval fiscal year, FY2010-FY2023

Floating rate is the share of loans with a rate type given. Cancelled loans are included.

| Approval FY | Loans | Median amount | Mean guaranteed share | Floating rate |
|---|---|---|---|---|
| 2010 | 47,000 | 100,000 | 70.7% | 85.1% |
| 2011 | 53,710 | 125,000 | 66.9% | 80.8% |
| 2012 | 44,376 | 108,000 | 63.2% | 78.9% |
| 2013 | 46,395 | 144,000 | 64.6% | 78.0% |
| 2014 | 52,044 | 116,000 | 63.5% | 75.8% |
| 2015 | 63,461 | 116,000 | 63.5% | 77.1% |
| 2016 | 64,074 | 120,000 | 63.5% | 77.9% |
| 2017 | 62,430 | 146,000 | 64.6% | 78.0% |
| 2018 | 60,354 | 125,000 | 64.9% | 78.2% |
| 2019 | 51,907 | 150,000 | 65.3% | 79.4% |
| 2020 | 42,298 | 200,000 | 65.3% | 76.0% |
| 2021 | 51,856 | 323,600 | 79.9% | 81.1% |
| 2022 | 47,678 | 200,000 | 65.4% | 84.0% |
| 2023 | 57,362 | 150,000 | 65.3% | 85.2% |

## Months from approval to charge-off, loans approved FY2010-FY2016

Every charge-off with a date, up to the snapshot. A band from a to b counts charge-offs more than a and at most b months after approval, the same rule as the target window.

| Months after approval | Charge-offs | Share | Cumulative share |
|---|---|---|---|
| 0 to 12 | 160 | 0.71% | 0.71% |
| 12 to 24 | 1,979 | 8.78% | 9.49% |
| 24 to 36 | 3,231 | 14.33% | 23.82% |
| 36 to 48 | 3,542 | 15.71% | 39.54% |
| 48 to 60 | 3,155 | 14.00% | 53.54% |
| more than 60 | 10,473 | 46.46% | 100.00% |

## Loan term by loan status, loans approved FY2010-FY2016

Lenders set terms in whole years. A charged-off loan whose term is not a whole number of years suggests the field was rewritten after the loan went bad.

| Loan status | Loans | Term in whole years | Median term (months) |
|---|---|---|---|
| CHGOFF later or undated | 17,176 | 10.1% | 46 |
| CHGOFF within 36 months | 5,370 | 9.0% | 64 |
| EXEMPT | 13,784 | 76.1% | 300 |
| P I F | 286,688 | 86.5% | 84 |

## Loan term by approval fiscal year, FY2010-FY2023, loans not charged off

Loans paid in full or exempt only, because charged-off loans have rewritten terms.

| Approval FY | Loans | Median term (months) | 120 months or more |
|---|---|---|---|
| 2010 | 36,245 | 84 | 39.1% |
| 2011 | 42,481 | 84 | 38.5% |
| 2012 | 36,445 | 84 | 37.8% |
| 2013 | 37,994 | 84 | 41.7% |
| 2014 | 43,020 | 84 | 39.8% |
| 2015 | 51,609 | 84 | 40.7% |
| 2016 | 52,678 | 84 | 42.7% |
| 2017 | 51,681 | 87 | 46.2% |
| 2018 | 49,792 | 120 | 63.0% |
| 2019 | 42,464 | 120 | 72.3% |
| 2020 | 34,874 | 120 | 71.2% |
| 2021 | 43,727 | 120 | 79.1% |
| 2022 | 39,823 | 120 | 77.7% |
| 2023 | 48,101 | 120 | 80.7% |

## Data checks

Rows that look wrong. They stay in the interim file; the target and feature steps decide what to do with them.

| Check | Loans |
|---|---|
| Charged off, with no charge-off date | 26 |
| Charge-off date after the snapshot date | 20 |
| Charge-off date before the approval date | 0 |
| First disbursement after the snapshot date | 6 |
| Guaranteed amount above the loan amount | 0 |
| Term of 0 months | 1,158 |

## Charge-offs by month of charge-off, last months of the snapshot

A month far below its neighbours, or charge-offs after the snapshot date, would affect the target for recent approvals.

| Charge-off month | Charge-offs |
|---|---|
| 2025-08 | 246 |
| 2025-09 | 482 |
| 2025-10 | 2 |
| 2025-11 | 159 |
| 2025-12 | 589 |
| 2026-01 | 316 |
| 2026-02 | 420 |
| 2026-03 | 461 |
| 2026-04 | 437 |
| 2026-05 | 707 |
| 2026-06 | 649 |
| 2026-07 | 697 |
| 2026-08 | 656 |
| 2026-09 | 556 |
| 2026-10 | 20 |
