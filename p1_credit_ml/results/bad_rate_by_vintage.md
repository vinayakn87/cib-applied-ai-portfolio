# Bad rate by vintage

Do not edit by hand: written by `uv run task p1-target`.

A loan is a default if it was charged off within 36 months of approval (ADR 0001).
Loan status is as of 2026-09-30.

## Loans kept and left out

| Loans | Count |
|---|---|
| kept | 1,260,661 |
| window_incomplete | 204,450 |
| cancelled | 172,533 |
| undisbursed | 2,060 |
| chargeoff_undated | 24 |
| Total | 1,639,728 |

## Default rate by approval fiscal year

| FY | split | loans | defaults | default rate |
|---|---|---|---|---|
| 2000 | not used | 37,600 | 1,218 | 3.24% |
| 2001 | not used | 37,323 | 1,079 | 2.89% |
| 2002 | not used | 45,184 | 666 | 1.47% |
| 2003 | not used | 59,119 | 1,704 | 2.88% |
| 2004 | not used | 71,282 | 2,756 | 3.87% |
| 2005 | not used | 84,434 | 4,171 | 4.94% |
| 2006 | not used | 86,569 | 7,256 | 8.38% |
| 2007 | not used | 88,269 | 11,654 | 13.20% |
| 2008 | not used | 61,636 | 7,892 | 12.80% |
| 2009 | not used | 36,636 | 1,848 | 5.04% |
| 2010 | train | 39,912 | 936 | 2.35% |
| 2011 | train | 45,628 | 694 | 1.52% |
| 2012 | train | 38,889 | 530 | 1.36% |
| 2013 | train | 40,416 | 512 | 1.27% |
| 2014 | train | 45,961 | 637 | 1.39% |
| 2015 | train | 55,420 | 912 | 1.65% |
| 2016 | train | 56,786 | 1,149 | 2.02% |
| 2017 | not used | 56,078 | 1,059 | 1.89% |
| 2018 | not used | 54,194 | 902 | 1.66% |
| 2019 | not used | 45,669 | 696 | 1.52% |
| 2020 | not used | 36,462 | 299 | 0.82% |
| 2021 | not used | 45,173 | 330 | 0.73% |
| 2022 | validation | 41,773 | 793 | 1.90% |
| 2023 | test | 50,248 | 1,448 | 2.88% |

## Test year by approval month

The window of the last loans in the test year closes on the as-of date. A drop in the last
months would mean charge-offs are recorded late.

| approval month | loans | defaults | default rate |
|---|---|---|---|
| 2022-10 | 3,697 | 105 | 2.84% |
| 2022-11 | 3,852 | 106 | 2.75% |
| 2022-12 | 3,947 | 88 | 2.23% |
| 2023-01 | 3,542 | 105 | 2.96% |
| 2023-02 | 3,599 | 94 | 2.61% |
| 2023-03 | 4,632 | 135 | 2.91% |
| 2023-04 | 3,861 | 115 | 2.98% |
| 2023-05 | 4,484 | 141 | 3.14% |
| 2023-06 | 4,311 | 128 | 2.97% |
| 2023-07 | 3,982 | 112 | 2.81% |
| 2023-08 | 4,189 | 145 | 3.46% |
| 2023-09 | 6,152 | 174 | 2.83% |
