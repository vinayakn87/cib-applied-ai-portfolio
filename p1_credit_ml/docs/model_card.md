# Model card: SBA loan triage scorecard, version 1

Sections follow the main areas of the US Federal Reserve's guidance on model risk management
(SR 11-7). Every number comes from a file in `results/`, named beside it. The data is public
(SBA 7(a) FOIA files); the business setting is a set of simplifying assumptions, described in
the [problem statement](problem_statement.md).

## 1. Purpose and intended use

The model estimates, for one small business loan application, the probability that the loan is
charged off within 36 months of approval (PD). The PD sorts applications into two review tracks:

- **Fast track:** PD below the cut-off of 1.84%. A lighter review; financial statements and
  bureau history are still checked.
- **Full review:** PD at or above the cut-off. Full underwriting, as today.

The underwriter sees the PD, the band, the cut-off and the three features that moved the score
most. Underwriters can move any file to full review; moving one to the fast track needs a
written reason.

**Uses not supported.** Approving or declining a loan, pricing it, setting a limit, early warning
on booked loans and loss estimates. The model was built on approved loans only and has never
seen a declined applicant.

## 2. Data and population

- **Source:** SBA 7(a) FOIA loan files, as of 2026-09-30, three files with 1,639,728 rows in all
  (`results/data_manifest.yaml`).
- **Population:** 7(a) loans approved in the split years whose 36-month outcome is known.
  Cancelled and undisbursed loans and charge-offs without a date are excluded (ADR 0001).
- **Split, by approval fiscal year:**

  | split | years | loans | defaults | source |
  |---|---|---|---|---|
  | train | FY2010-FY2016 | 323,012 | 5,370 | `results/scorecard.md` |
  | validation | FY2022 | 41,773 | 793 (1.90%) | `results/evaluation.md` |
  | test | FY2023 | 50,248 | 1,448 (2.88%) | `results/evaluation.md` |

  FY2017-FY2021 are left out because their 36-month windows overlap COVID payment relief.
- **Features:** 8 fields known at application: loan amount, SBA guarantee share, jobs supported,
  collateral, 2-digit NAICS industry, SBA processing method, business type and business age
  (four groups shared by the two SBA codings). Loan term is not used: the files rewrite it for
  charged-off loans. No location field is used. Interest rate is not used, because the lender
  sets it from its own view of risk.
- **Assumption:** the approved loan amount and guaranteed amount stand in for the requested
  amounts, which the data does not hold.

## 3. Target definition

A default is a loan charged off within 36 months of its approval date. Loans paid in full,
exempt loans, and loans charged off after 36 months are non-defaults. ADR 0001 records the
reasoning, the alternatives and the checks.

## 4. Methodology

- **Model:** a points scorecard (optbinning 1.1.0). Each feature is cut into at most 6 bins on
  the training years, each holding at least 5% of training loans; each bin gets its weight of
  evidence (WoE); a logistic regression on the WoE values turns bins into points (600 points =
  odds of 50 to 1; 20 more points double the odds). The score is the sum of the points
  (`results/scorecard_table.csv`).
- **Features left out:** fitted with all 10 candidate features, revolving line and franchise
  get coefficients of the wrong sign: revolving lines default more often in training (2.18%
  against 1.43%) but got more points. Both are left out so that more points always means a
  lower-risk bin (`results/scorecard.md`, feature sign check).
- **Calibration:** the raw PDs were too low on validation (mean 1.29% against 1.90% observed).
  Platt scaling fitted on FY2022: calibrated log-odds = 0.7531 × raw log-odds − 0.5858
  (`results/scorecard.md`).
- **Cut-off:** the risk limit, the highest default rate accepted among fast-tracked loans, is
  0.95%: half of FY2022's default rate, set by the business and approved before the test year
  was scored (`configs/base.yaml`, policy). The cut-off is the PD giving the largest validation
  fast-track share within the limit: 1.84%, which fast-tracks 56.2% of FY2022 at a 0.92% default
  rate (`results/scorecard.md`).
- **Reasons:** for each application, each feature's points minus the average points it gave
  training loans; the three largest gaps, with fixed text templates. Exact, deterministic, no
  LLM (`results/reason_examples.md`).
- **Baseline:** fast-track businesses running for more than 2 years with a loan above a
  threshold, chosen the same way: above $150,000, which fast-tracks 34.9% of FY2022 at 0.68%.

## 5. Performance

The test year was scored once, with everything above fixed (`results/evaluation.md`). Intervals
are 95% bootstrap intervals over 2,000 resamples.

**Result: fail.** The model does not meet the risk limit on the test year.

| criterion | result | target | |
|---|---|---|---|
| Default rate among fast-tracked loans, upper end of the interval | 1.17% (measured 1.05%, interval 0.93% to 1.17%) | at most 0.95% | fail |
| Fast-track share, scorecard against baseline | 53.7% against 31.3% (difference 22.4 points, interval 22.0 to 22.8) | higher | pass |

**Why it fails.** FY2023 loans defaulted at 2.88%, against 1.90% in FY2022. The fast-track
default rate (1.05%) is below half of the test year's own default rate (1.44%), and AUC rose from
0.7078 on FY2022 to 0.7384 on FY2023, so the ranking held. The breach comes from every loan being
riskier, which a limit fixed in advance cannot absorb. The baseline breaches the limit too
(1.00%).

**Ranking and calibration:**

| | train | FY2022 | FY2023 |
|---|---|---|---|
| AUC | 0.7276 | 0.7078 | 0.7384 |
| Gini | 0.4553 | 0.4157 | 0.4768 |
| Brier score | 0.0161 | 0.0184 | 0.0276 |

On FY2023 the calibrated PD averages 1.96% against 2.88% observed: the model under-predicts the
level in a riskier year, most in the upper deciles (`results/evaluation.md`, calibration).

![Fast-track share against default rate on the test year](../results/fast_track_vs_default_rate.png)

## 6. Limitations

- **A fixed limit and a riskier year.** The PD cut-off holds the ranking but not the level. When
  the whole book gets riskier, the fast-track default rate rises with it. The fast-track share
  alone does not warn of this; only defaults do, and they take up to 36 months.
- **Concentrated risk in slices.** On FY2023, fast-tracked loans under $150,000 defaulted at 2.53%
  (10.6% of those loans were fast-tracked), and fast-tracked transportation and warehousing loans
  at 2.53% (`results/evaluation.md`, slices). An average within or near the limit hides these.
- **Approved loans only.** The model cannot say how a declined applicant would have performed.
- **Approved amounts stand in for requested ones.** If lenders often approve less than was asked,
  results in use would be worse than reported.
- **No financial or bureau data.** The public files hold no financial statements or credit
  history, the main information a lender would use.
- **Inputs moved.** SBA processing method has a PSI of 0.968 on FY2023 against training: the
  Preferred Lenders Program went from 26.7% to 49.2% of loans and the Small Loan Advantage
  Initiative from 8.1% to 0.0%. Business age has a PSI of 0.436: "2 years or less" rose from
  11.2% to 20.3%, and "other" (unanswered or missing under the old coding) fell from 7.1% to
  0.0% (`results/psi_report.md`).
- **Developer and validator are the same person.** A bank would require independent validation.

## 7. Monitoring plan

Run `p1-monitor` each quarter on newly approved loans (`results/psi_report.md`):

1. **Score PSI above 0.25:** review the fast-track share and the cut-off. Score PSI was 0.113 in
   FY2022 (watch) and 0.077 in FY2023.
2. **Feature PSI above 0.25:** find the cause before trusting the score for that group. Processing
   method and business age are above it today.
3. **Fast-track default rate above the risk limit**, once loans have run long enough to show
   defaults: recalibrate or retrain on recent years and lower the cut-off until then. FY2023
   triggers this rule.
4. **Override rate** above a level set by the model owner: review (production only; the demo has
   no underwriter workflow).

**Action on this card's own result:** before any use, recalibrate on the most recent complete
year and rerun the cut-off search, or lower the cut-off to a level within the limit on the test
year as a temporary measure. Neither has been done here, because the test year can only be used
once.

## 8. Ownership

- **Model owner and developer:** Vinayak.
- **Risk limit approved by:** Vinayak, 2026-12-25 (`configs/base.yaml`, policy).
- **Model version:** 1. Each API response carries the version and the config hash, which tie it
  to `configs/base.yaml` and the model file `artifacts/model.joblib`. The MLflow run records the
  git commit.
- **Design decisions:** ADR 0001 (target and validation years), ADR 0002 (local deployment).
- **Reproduce:** `uv run task p1-train` rebuilds every file in `results/` from the raw SBA files.
