# ADR 0001: Target definition and out-of-time validation

- **Status:** Accepted
- **Date:** 2026-12-24
- **Decided by:** Vinayak

## Context

The model scores small business loan applications so that underwriters can send low-risk ones to
a lighter review (see the [problem statement](../problem_statement.md)). Two choices decide whether
its results can be trusted: what counts as a default, and which years the model is built and tested
on.

The data is the SBA FOIA 7(a) loan files, with status as of 2026-09-30. Charge-off timing and the
data quirks come from `results/data_profile.md`. Default rates need the target, so they come from
an initial profile until the target step reports them. Loans cancelled before disbursement,
undisbursed loans and charge-offs with no date are left out of every default rate.

What the data shows:

- **Most charge-offs come late.** SBA loans often run 10 to 25 years. For loans approved in the
  training years, FY2010 to FY2016, 5,370 of the 22,540 charge-offs so far (23.8%, about 1 in 4)
  happened within 36 months of approval, and 39.5% within 48 months.
- **The window is limited by the as-of date.** A loan's outcome over a window is known only if the
  window has closed by 2026-09-30. For a 36-month window, the latest approval year that qualifies
  is FY2023.
- **COVID distorts five approval years.** As we understand it, US government relief in 2020 and
  2021 covered several months of payments on many SBA loans. Loans approved in FY2017 to FY2021
  were inside their 36-month window at that time. FY2020 and FY2021 have the lowest default rates
  in the data (0.82% and 0.73%), and FY2021 loans look different: a median loan of 323,600 and an
  average guaranteed share of 79.9%, against about 65% in other years.
- **Default rates by period:**
  - FY2010 to FY2016: 323,012 loans, 5,370 defaults, between 1.27% and 2.35% each year.
  - FY2022: 41,773 loans, 793 defaults (1.90%).
  - FY2023: 50,248 loans, 1,448 defaults (2.88%), the highest of any year used. 85% of FY2023
    loans have a floating rate, approved while interest rates were rising.
- **No sign of late recording at the end of FY2023.** For loans approved in the last months of
  FY2023, the window closes on the as-of date, so late-recorded charge-offs would be missed. The
  default rate by approval month shows no fall: it is between 2.61% and 3.46% in each month from
  January to September 2023.

## Decision

1. **Target.** A loan is a default if it was charged off within 36 months of its approval date.
   Loans paid in full, still outstanding, or charged off after 36 months are not defaults. This is
   early default, and every document that reports results says so.
2. **Split by approval fiscal year:**
   - Train: FY2010 to FY2016. Every target window closes by September 2019, before COVID.
   - Validation: FY2022. Settings, calibration, the cut-off and the baseline's threshold are chosen
     on it.
   - Test: FY2023, scored once, with everything fixed.
   - FY2017 to FY2021 are not used.
3. **Risk limit.** The limit is fixed before the test year is scored: half of the FY2022 default
   rate. A year's own default rate is not known until its window closes, so a limit set on the test
   year would use hindsight.

The window and split are in `configs/base.yaml`, and the config rejects a split that is out of
order or overlaps.

## Alternatives considered

- **Train FY2010 to FY2015, validate FY2016, test FY2017 and FY2018.** This was the first proposal.
  The test windows run to September 2020 and September 2021, overlapping the COVID relief period,
  and the business age coding changes part-way through FY2018. Rejected.
- **Train on FY2022, test on FY2023.** Both years are recent and after COVID. But one year gives a
  thin training set (793 defaults) and leaves no year for validation. Rejected. Instead, FY2022
  became the validation year.
- **A 48-month window.** It catches more defaults: 39.5% of charge-offs in the training years, against 23.8%. But
  FY2022 becomes the latest possible test year, and the validation year moves back to FY2015 to stay
  clear of COVID. The cut-off would then be set on loans seven years older than those it is tested
  on. Rejected, because setting the cut-off on the most recent year with known outcomes is what a
  team would do in practice.
- **A 24-month window.** It catches fewer defaults and opens no useful years. Rejected.
- **Charged off at any time up to the as-of date, with no fixed window.** A loan approved in FY2014
  has had 12 years to be charged off, and one approved in FY2023 only 3, so the label would mean
  something different in each year. Rejected. The fixed window gives every loan the same 36 months
  from its own approval date.
- **A limit relative to the test year's own default rate.** It needs the test year's outcomes, which
  are not known when the cut-off is set. Kept only as a diagnostic (see Consequences).

## Consequences

- **The score predicts early default, not lifetime loss.** A fast-tracked loan can still default
  after three years, and about 3 in 4 charge-offs happen later than that. This suits triage at
  application, because early defaults are the ones most tied to how a loan was underwritten.
  Pricing or expected loss would need a different target.
- **The target uses the charge-off date, not the date the loan went bad.** A common bad definition
  in credit scoring is 90 or more days past due, or charged off, within the window. The SBA files
  have no payment history, so charge-off is the only signal available. A charge-off usually comes
  months after the first missed payments, so a loan that went bad shortly before month 36 and was
  charged off after it counts as not a default.
- **Loans with status EXEMPT count as not defaults.** EXEMPT means the loan was disbursed and, on
  the as-of date, was not paid in full, cancelled or charged off; FOIA withholds its exact status.
  Every loan in the population has a window that closed by the as-of date, and a charge-off is
  final, so a loan still open on that date was not charged off within its window. The data agrees:
  no EXEMPT loan in the population has a charge-off date or amount. What remains an assumption is
  that the as-of status is up to date, and that FOIA withholds only the status, not charge-offs.
- **The test is hard on purpose.** The model is built on loans from before COVID and tested on loans
  made after it, in the riskiest year of the data. Predicted PDs are likely to be too low in FY2023,
  because the FY2022 calibration reflects a year with a lower default rate. The fixed risk limit
  can then be breached even if the ranking holds. The report compares the fast-track default rate
  with half of FY2023's own rate as a diagnostic, and says whether a breach came from worse ranking
  or from all loans becoming riskier.
- **The model has not seen a downturn.** Loans approved in FY2007 and FY2008 defaulted at 13.20% and
  12.80% within 36 months, against 1.27% to 2.35% in the training years
  (`results/bad_rate_by_vintage.md`). Those years are left out because they mix a crisis with
  lending rules and a loan mix that no longer apply. The model has to rank loans, and the level of
  its PDs is set separately by calibration on the validation year. In a downturn the ranking may
  still hold, but PDs would be too low until the model is recalibrated. Monitoring of default rates
  by approval month and of PSI is the control.
- **One test year.** No second test year shows whether the result holds from year to year. The 95%
  bootstrap interval in the pass criterion partly covers this.
- **Five years are left unused.** FY2017 to FY2021 are not used to build or test the model. The
  five-year gap between the last training year and the validation year is part of the test.
- **Business age codings differ.** Training uses the old coding and validation and test the new one.
  Both are mapped onto shared categories (problem statement, section 5).
- **Data quirks, recorded and left in place.** Charge-offs dated October 2025 drop to 2, against 159
  to 707 a month in the other months from August 2025 to September 2026. This is possibly linked
  to the US federal government shutdown that autumn, but that is not confirmed. 20 charge-offs
  are dated after the as-of date. Neither affects the target for the years used.
- **To confirm:** the SBA changed some 7(a) lending rules in 2023. The monthly default rate shows no
  clear step within FY2023, but the README should not claim more than that.

## When to revisit

- When the SBA publishes a file in which FY2024's 36-month window has closed (after
  September 2027). FY2024 could then become the test year and FY2023 the validation year.
- If the target step shows charge-offs recorded late for the last months of FY2023.
- If the score is to support a decision about lifetime loss, such as pricing.
- If monitoring shows default rates rising well above the validation year's, as in a downturn:
  recalibrate, and check whether the ranking still holds.
