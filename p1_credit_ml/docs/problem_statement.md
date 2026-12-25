# Problem statement: Default risk triage for small business loans

## 1. Problem and use case

Underwriters in a lender's credit risk team give every small business loan application about the
same review effort, whatever its risk. Low-risk applications wait in the same queue as high-risk
ones, so decisions are slow, and time spent on files that will repay is time not spent on the
files most likely to default. This project builds a model that scores the risk of default from the
application, so the team can triage: low-risk applications go to a lighter review, and the rest get
full underwriting.

The score is a preliminary check, not a credit decision. It uses only what is on the application:
loan amount, the share guaranteed, industry, the type, age and size of the business, and whether
the loan is a line of credit or has collateral. It does not see the business's financial
statements or its credit bureau history, which
underwriters still review in both tracks. An underwriter makes every approval decision. The score
decides only how much review a file gets.

### Use case: SBA 7(a) small business lending

The domain points below are simplifying assumptions, not a description of any lender's process.

- In the US Small Business Administration (SBA) 7(a) program, a private lender underwrites and
  books the loan, and the SBA guarantees part of it.
- The SBA publishes loan-level records of approved 7(a) loans, including whether each was paid in
  full or charged off. This public data stands in for a lender's own loan book.

Two limits of that data shape what the model can claim:

- **Application data only.** Without financials or bureau data, the model will separate risk less
  well than a full credit model. That is acceptable for triage, where the full checks still follow.
- **Approved loans only.** The data contains no declined applications, so the model learns risk
  among loans that lenders chose to approve. It cannot say whether a declined applicant would have
  repaid, and it may score a weak applicant unlike anything in the data as low risk. This is why
  the fast track is a lighter review and not an automatic approval.

## 2. Users and decisions

The user is the underwriter. For each application, the underwriter sees:

- the probability of default (PD) within the target window;
- the band, which follows from the PD and a cut-off;
- the cut-off itself, so it is clear how close the file is to it;
- the three features that moved the score most, and in which direction.

The values in this example are placeholders:

```
Application 000123                      Model v1, scored 2026-12-24
Probability of default within 36 months:   x.x%
Band:   FAST TRACK         (cut-off: PD below y.y%)

Main reasons for the score
  ↓ Business has run for more than 2 years        lowers the PD
  ↓ Loan has collateral                           lowers the PD
  ↑ Industry: accommodation and food services     raises the PD
```

There are two bands:

- **Fast track:** PD below the cut-off. A lighter review. Financial statements and bureau history
  are still checked.
- **Full review:** PD at or above the cut-off. Full underwriting, as today.

Because the PD is shown as a number, it has to be calibrated: of the loans scored at about 3%,
about 3 in 100 should default. The reasons show what moved the score, not what causes default.

Underwriters can move any file to full review. Moving a file to the fast track needs a written
reason. Every override is logged and is a monitoring signal.

### How the cut-off is set

1. A credit risk manager sets the risk limit: the highest default rate acceptable among
   fast-tracked loans. Here it is half of the portfolio's default rate in the validation year. It
   is then fixed as a number, approved and stored in the config before the test year is scored.
   The limit comes from the business, not from the model.
2. On the validation year, a trade-off table shows, for each candidate cut-off, the share of
   applications fast-tracked, the default rate among them, and the share of all defaults they
   contain.
3. The cut-off is the one with the largest fast-track share whose default rate stays within the
   limit.
4. The cut-off is fixed before the test year is scored, and results are reported on the test
   year only.
5. The cut-off is a PD value, not a percentile, so it does not move when the mix of applicants
   changes. Monitoring tracks the fast-track share and the fast-track default rate.

## 3. Scope

In scope:

- A PD for each application, from application data only.
- Two bands, the cut-off trade-off table, and the top reasons for each score.
- Batch scoring: a task scores the test year as if it were new applications.
- A scoring service that runs in a local Docker container: it takes one application and returns
  its scorecard. Batch scoring and the service call the same scoring function.
- Monitoring of feature and score drift.

The data is every 7(a) loan approved in the split years whose outcome is known by the end of the
target window. Loans cancelled before disbursement are excluded. The window and years are set in
ADR 0001.

Out of scope:

- Pricing, early warning on booked loans, and approve or decline decisions.
- Expected loss amounts: how much is lost when a loan defaults.
- Setting the cut-off by weighing review time saved against losses, which needs cost figures this
  project does not have.
- Cloud deployment, and what a production service needs around it: authentication, scaling and
  an audit store. Everything runs locally, so anyone can reproduce it without cloud access. The
  container that serves the model locally could be deployed to a cloud container service
  unchanged.

## 4. Success metrics

The criteria below are fixed before any results exist.

**Primary metric:** the share of applications fast-tracked in the test year (FY2023) at the cut-off
fixed on the validation year (FY2022).

The model passes if, in the test year:

1. the default rate among fast-tracked loans is within the risk limit: a fixed rate, set before
   the test year at half of the validation year's overall default rate (a business assumption),
   and
2. the fast-track share is higher than the baseline's, with the baseline held to the same risk
   limit.

If the risk limit is breached, the result is a fail however large the fast-track share is. The
limit is fixed in advance because that is how it works in practice: a year's own default rate is
not known until its loans have run for the whole target window.

**Baseline:** a rule a team could use without a model: fast-track businesses that have run for
more than 2 years when the loan amount is above a threshold. The threshold is chosen on the
validation year in the same way as the model's cut-off: the largest fast-track share within the
risk limit. The rule first written here used the SBA guarantee share instead, but no guarantee
threshold keeps within the limit on the validation year: loans with a 75% guarantee default least
and loans with 85% most, so the share does not rank risk in one direction
(`results/scorecard.md`). The loan amount rule is the stronger comparison.

**Supporting metrics:** reported with no targets, because any target set now would be invented.

- Ranking: Gini (2 × AUC − 1).
- Calibration: predicted against observed default rate by PD decile, and the Brier score.
- Stability: population stability index (PSI) of the score, training against the validation and
  test years.

## 5. Data

**Source.** SBA FOIA 7(a) loan files from data.sba.gov: one file for FY2000 to FY2009, one for
FY2010 to FY2019 and one for FY2020 onwards, with loan status as of 2026-09-30, plus the SBA data
dictionary. The raw files sit in `p1_credit_ml/data/raw`, which is not committed.
`uv run task p1-load` checks them and writes one typed file, and `results/data_manifest.yaml`
records each file's name, size and row count, so a run can confirm it used the same files.

Counts in this section come from `results/data_profile.md`, written by `uv run task p1-profile`.
Default rates need the target, so they come from an initial profile until the target step
reports them.

- 1,639,728 loans, approved from FY2000 to 2026-09-30. Only loans approved by 2023-09-30 have a
  complete 36-month window.
- Loan status, as defined in the data dictionary:
  - Paid in full (932,857): not a default.
  - Charged off (187,006): a default if the charge-off date falls within the target window.
  - Still outstanding, with the status withheld under FOIA (296,381): not a default if the loan is
    still active after its window ends. Dropping these would remove more good loans in later
    years than in earlier ones.
  - Cancelled before disbursement (201,961) and undisbursed (21,523): excluded.
- Defaults are rare. Over a 36-month window, between 1.27% and 2.35% of loans approved in each
  year from FY2010 to FY2019 defaulted. ADR 0001 gives the rates for the validation and test
  years.

**Target.** A loan is a default if it was charged off within 36 months of its approval date.
Loans paid in full, still outstanding, or charged off later are not defaults. This measures early
default: for loans approved in the training years, FY2010 to FY2016, 5,370 of the 22,540
charge-offs so far (23.8%, about 1 in 4) happened within 36 months. ADR 0001 explains why the window is not longer.

**Features.** Only fields known at application are used. `configs/column_classification.yaml`
classifies each of the 42 columns as known at application, set at approval or later, an
identifier, or unclear. The allowed list is taken from the fields known at application, and a test
checks it, so a new column in a later file cannot enter the model unnoticed. In industry
(two-digit NAICS sector), SBA processing method and business type, a category with fewer than 100
training loans is grouped into "other". So is a category the training years never saw, such as a
processing method SBA introduces later, so every new application can be scored. Outcome fields and
fields recorded after approval are never used: loan status, charge-off date and amount,
paid-in-full date, first disbursement date, and whether the loan was sold on the secondary market.

**Approved amounts stand in for requested ones.** The files hold the approved loan amount and the
approved guaranteed amount, not the amounts on the application. The model uses them on the
assumption that they are the amounts the borrower asked for. The data cannot check this, so
section 8 lists it as a risk.

**Loan term is not used.** The term is agreed when the loan is applied for, but the files hold a
rewritten value for charged-off loans. Lenders set terms in whole years. For loans approved in
FY2010 to FY2016, 86.5% of loans paid in full have a term in whole years, against 9.0% of loans
charged off within 36 months and 10.1% of loans charged off later
(`results/data_profile.md`). The pattern follows the charge-off, not the target window: loans
charged off after 36 months, which are not defaults, show it too. A model given this field
would learn that an odd term means a charge-off, a signal no application carries, so
TermInMonths is classified as recorded after origination. It was the strongest feature in a
first scorecard fit, which is how the pattern was found. The original terms could be recovered
from an earlier SBA snapshot, taken before most charge-offs (README, "Next steps").

**Terms got longer.** Separately from the rewriting, lending practice changed. Among loans paid
in full or exempt, the share with a term of 120 months or more was between 37.8% and 42.7% in
each year from FY2010 to FY2016. It jumped to 63.0% in FY2018, and was 77.7% in FY2022 and 80.7%
in FY2023 (`results/data_profile.md`). Term is not a feature, but the validation and test years hold
a different mix of loans from the training years. Section 8 covers how this is handled.

These fields are also excluded:

- Interest rate, and whether it is fixed or variable: the lender sets both at approval from its
  own view of risk, so using them would partly copy the decision the score supports.
- Lender name: it carries no information within one lender's book and would not carry over to
  another lender.
- Borrower name and street address: no predictive use, and personal data.

No location field is used: not ZIP code, city, county or state (for borrower, project or lender),
SBA district office or congressional district. Location can act as a proxy for protected
characteristics, which is a fair-lending risk, and fine-grained location is too sparse to learn from
reliably.

**A coding change.** Part-way through FY2018, the business age field changed from detailed age
bands to coarser codes. "New, less than 1 year" stops appearing, and new codes for change of
ownership appear. The training years use the old coding and the validation and test years the
new one, so both codings are mapped onto four shared groups: startup, 2 years or less, more than
2 years, and other. The old code "less than 3 years old but at least 2" goes to more than 2 years,
because that is what the new coding calls a business of that age. The mapping follows what the
codes mean, not which choice fits the default rates better. The old coding has no band for 1 to 2
years, so such businesses may be coded as less than 1 year or unanswered. Change of ownership
appears only from FY2018 and is treated as more than 2 years, on the assumption that the business
already exists under a new owner. Unanswered and missing codes go to other.
In FY2022 and FY2023 the new coding is complete: fewer than 30 loans a year are unanswered. The
categories still mean slightly different things in training and test, so monitoring should detect
the change.

**Other exclusions.** 26 charged-off loans have no charge-off date, so it is unknown whether they
defaulted within the window. They are excluded and counted in the profile.

**Test data.** Unit and integration tests use a small synthetic file with the same columns, built
by `shared/generator`. Tests never need the real files.

## 6. Approach

**Model.** A points scorecard, the traditional bank model. The optbinning library cuts each
feature into bins on the training years, each bin gets its weight of evidence (the log of its
share of non-defaults over its share of defaults), and a logistic regression on these turns each
bin into points. A loan's score is the sum of its points, so every score can be explained exactly
and checked by hand against `results/scorecard_table.csv`. It is judged against the baseline
rule. Gradient boosted trees were planned as the main model and are left as a next step: they
could pick up interactions the scorecard cannot, such as a startup in a high-risk industry, but
the scorecard has to be beaten on the same test first.

**Probabilities.** The model trains on the real mix of defaults and non-defaults, with no
resampling or class weights, because both distort the PD shown to the underwriter. Calibration is
checked on the validation year. If it is off, a calibration step is fitted on the validation year
only. It was off: the raw PDs averaged 1.28% against an observed 1.90%, so Platt scaling (a slope
and an intercept on the log-odds) is fitted on the validation year (`results/scorecard.md`).

**Reasons.** Each feature's points for the application are compared with the average points that
feature gave training loans. The three largest gaps are the reasons, and the sign says whether the
feature raises or lowers the PD. Because the points add up to the score, this is an exact
breakdown, not an approximation such as SHAP values for a tree model. Fixed text templates turn
them into reasons. No LLM is involved, so the reasons are deterministic and can be audited.

**Settings.** The binning settings are fixed in `configs/base.yaml` (at least 5% of training loans
per bin, at most 6 bins), not tuned. The test year is used once, for the final report.

**Where it runs.** Everything runs locally, with no cloud account needed. One taskipy task
(`p1-train`) runs the pipeline from the downloaded SBA files to every file in `results/`, with
fixed seeds and pinned package versions, so a rerun reproduces the committed results. The trained
model is saved as one committed file and served by a small API in a Docker container, so the
container needs no SBA data (ADR 0002). The API takes one application and returns its scorecard: PD, band, cut-off and
reasons. A reviewer can run the container and score their own example applications. The same
container could be deployed to a cloud service without code changes. That is listed under next
steps.

## 7. Evaluation plan

**Order of work.** Every choice is made on the training and validation years: features, settings,
calibration, the cut-off and the baseline's threshold. The test year is scored once, with all of
these fixed. Each run writes its results to `results/` together with the config and the data
manifest, so a result can be traced to what produced it.

**Pass or fail.** The criteria are those in section 4, checked on the test year:

- **Risk limit:** the upper end of a 95% bootstrap interval for the fast-track default rate must be
  within the fixed limit. Fast-tracked loans contain few defaults, so the measured rate alone is noisy,
  and a breach is a hard fail.
- **Baseline:** the model's measured fast-track share must be higher than the baseline's.

**Slices.** For the test year, the fast-track share and fast-track default rate are reported by
business age, loan size band, SBA program, term loan against revolving line, industry and
business type. This checks that no group with concentrated risk is hidden inside an average that
looks fine. The data has no
protected characteristics, so a direct fairness test is not possible. Section 8 covers what is
done instead.

**Ranking against level.** The fast-track default rate is also compared with half of the test
year's own default rate. This is not a criterion, because that rate is only known in hindsight,
but it separates two causes of a breach: the model ranking loans worse, or all loans becoming
riskier. FY2023 has a higher default rate than any training year, so the fixed limit can be
breached even if the ranking holds. If so, the report says which cause it was.

**Sensitivity.** The trade-off is also shown with the risk limit set at a third and at two thirds
of the validation year's default rate. It is reported for information and is not part of pass or
fail.

**Supporting metrics.** Gini, calibration by PD decile, the Brier score and PSI, as listed in
section 4, for the scorecard and, where they apply, the baseline.

**Why these years.** Training uses FY2010 to FY2016, validation FY2022 and test FY2023.
FY2017 to FY2021 are left out because their target windows overlap COVID, when US government
relief covered payments on many SBA loans and charge-offs may not reflect normal risk. This makes
the test a harder one: a model built on loans from before COVID is tested on loans made after it,
during rising interest rates. ADR 0001 records the reasoning and the checks: whether charge-offs
for loans approved late in FY2023 are fully recorded by the as-of date, and how changes to SBA
lending rules in 2023 affect the test year.

## 8. Risks and controls

The headings follow the main areas of the US Federal Reserve's guidance on model risk management
(SR 11-7): development and use, validation, ongoing monitoring and governance. Each risk names the
control and the evidence for it: a test, a file in `results/`, or "production only" where a demo
cannot run the control.

### Development and use

**Leakage.** The SBA files hold outcome fields (loan status, charge-off date and amount) and fields
recorded after approval (disbursement date, secondary market sale). Any of these in the features
would make the model look far better than it is.
A field known at application can also be rewritten later, as the loan term is (section 5).
*Control:* an explicit list of allowed fields known at application. The data profile compares the
values of a field across loan statuses where rewriting is suspected. Category mappings and any
other fitted steps learn from the training years only.
*Evidence:* the term tables in `results/data_profile.md`.
`tests/unit/test_column_classification.py` checks that the model reads only fields classified as
known at origination, and `tests/unit/test_features.py` that the kept categories count training
rows only.

**Approved amounts used as requested amounts.** The score is made at triage, before approval, but
the data holds only the approved loan amount and guaranteed amount. If lenders often approve a
different amount from the one requested, the model learns from values an underwriter would not
see at triage, and its test results would look better than they would be in use.
*Control:* the assumption is recorded in `configs/column_classification.yaml` and in section 5.
The test year results are reported by loan size band, so a size effect is visible. In production
the model would be trained and scored on the requested amounts from the application.
*Evidence:* the classification file. Using requested amounts is production only.

**Selection bias and use outside scope.** The data holds approved loans only, so the model has
never seen a declined applicant. Used to approve or decline, or to price, it would be applied to
cases it was not built for.
*Control:* the fast track is a lighter review, never an automatic approval, and financial
statements and bureau history are checked in both tracks. The model card states the uses the
score does not support.
*Evidence:* sections 1 and 2 of this document and `docs/model_card.md`. Enforcing the review
process is production only.

**Fairness and proxies.** The data has no protected characteristics, so fairness cannot be tested
directly. Location is the most likely proxy, and other features such as industry or business type
could also act as one.
*Control:* no location field is used. For the test year, the share fast-tracked and the observed
default rate are reported by industry and business type, to show any group that is fast-tracked at
a very different rate without a matching difference in observed defaults. A full fair-lending
review is production only.
*Evidence:* `tests/unit/test_column_classification.py` checks that no location field is read,
and `results/evaluation.md` reports the slices by industry and business type.

**Data changes and label quality.** The business age codes changed part-way through FY2018, so
training and test use different codings. Loan terms got longer from FY2018 (section 5), so the
validation and test years hold a different mix of loans from the training years. For loans
approved late in FY2023, the target window
closes on the files' as-of date, so charge-offs recorded late would be missed. 26 charged-off loans
have no charge-off date.
*Control:* both business age codings are mapped onto four shared groups. The change in loan mix is
handled by the out-of-time validation, by checking calibration on the validation year and by the
PSI of each feature (see ongoing monitoring). The target step shows
the default rate by approval month, so a drop at the end of FY2023 is visible before the test year
is used. A manifest records the name, size and row count of each raw file.
*Evidence:* `results/data_profile.md`, the calibration tables, and the PSI report
(`results/psi_report.md`). `tests/unit/test_features.py` checks that every business age code in
each coding maps to a group.

### Validation

**Optimistic results.** Repeated looks at the test year, or a cut-off tuned on it, would overstate
performance.
*Control:* every choice is made on the training and validation years. The test year is scored once,
with everything fixed. The risk limit is checked against the upper end of a 95% bootstrap interval,
not the measured rate alone. The scorecard is compared with a baseline rule.
*Evidence:* the cut-off and the baseline threshold are saved in the model file by `p1-scorecard`,
before `p1-evaluate` reads the test year. `results/evaluation.md` records the model version and
config hash; the MLflow run records the git commit; `results/data_manifest.yaml` records the
input files.

**Calibration.** The underwriter sees the PD as a number, so it has to mean what it says.
*Control:* predicted against observed default rate by PD decile, on the validation and test years.
Any calibration step is fitted on the validation year only.
*Evidence:* the decile tables in `results/scorecard.md` (validation) and `results/evaluation.md`
(test).

**Independent validation.** Here the developer is also the validator, which a bank would not allow.
*Control:* everything is reproducible: fixed seeds, a lockfile, config files and a container, so a
reviewer can rerun the work and get the same results. Independent validation by a separate team is
production only.
*Evidence:* `uv run task p1-train` reproduces the committed `results/` from the raw files, and
the committed model file serves the committed examples (`tests/unit/test_committed_model.py`).

### Ongoing monitoring

**Drift with delayed outcomes.** Defaults take up to 36 months to show up, so the model's real
performance cannot be measured for years after a loan is scored.
*Control:* PSI of the score and of each feature against the training years. By common convention, a
PSI above 0.1 is watched and above 0.25 triggers a review. The fast-track share and the override
rate are early signals, because they move as soon as the applicant mix does.
*Evidence:* `p1-monitor` writes the PSI of the score and each feature for the validation and test
years to `results/psi_report.md`, with the retraining triggers. The business age coding change
shows there. The review process is production only.

**Overrides.** Frequent overrides mean underwriters do not trust the score, or that it is wrong for
some group of applications.
*Control:* every override is logged with its reason, and an override rate above a level set by the
model owner triggers a review.
*Evidence:* production only. The demo has no underwriter workflow to override from.

### Governance

**Model card, versions and approvals.** A score that cannot be traced to its model, data and
cut-off cannot be audited.
*Control:* a model card states the intended use, the uses not supported, the data, the limits and
the results. Every scorecard shows the model version and the config hash. The cut-off and the risk
limit are kept in a config file with the name of the person who approved them and the date.
Design decisions are recorded as ADRs.
*Evidence:* `docs/model_card.md`, ADR 0002, the version and config hash on every API response,
and the approval fields next to the risk limit in `configs/base.yaml` (policy). The cut-off is
derived from the approved limit on the validation year and saved in the model file. In this demo,
Vinayak approves.
