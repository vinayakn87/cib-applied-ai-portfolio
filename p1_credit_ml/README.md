# p1_credit_ml: small business loan triage scorecard, built and deployed

## Business problem

Underwriters give every small business loan application about the same review, so low-risk files
take as long as risky ones. This project scores each application's probability of default within
36 months (PD) and sends those below a cut-off to a lighter review. Financial statements and
bureau history are still checked in both tracks. The business sets a risk limit, the highest
default rate it accepts among fast-tracked loans. The model passes if, in an unseen later year,
the fast-tracked loans stay within that limit and the model fast-tracks more applications than a
simple rule.

A model helps only once underwriters can use it, so the project continues past training:

- **One model file** holds the scorecard, its calibration, the cut-off and a version number, so
  the model that was evaluated is the one that is served.
- **A scoring API** returns, for each application, the PD, the band (fast track or full review),
  the cut-off and three reasons in plain English, with the model version on every response.
- **A Docker image** with locked package versions runs the API on any machine, with no data
  download and no cloud account.
- **Checks and monitoring:** a test confirms the served model gives the reported answers, a PSI
  report and retraining triggers say when the model needs attention, and a
  [model card](docs/model_card.md) records its limits.

The data is public: SBA 7(a) loans, approved FY2010-FY2023. Details:
[problem statement](docs/problem_statement.md). One-page brief:
[p1_brief.pdf](docs/brief/p1_brief.pdf).

## Result: the ranking holds, the risk limit is breached in a riskier year

On the test year (FY2023, 50,248 loans, scored once with everything fixed on earlier years), from
`results/evaluation.md`. The risk limit is 0.95%, half of FY2022's default rate, set before the
test year was scored.

| | scorecard | baseline rule |
|---|---|---|
| Fast-track share | **53.7%** (95% interval 53.3% to 54.2%) | 31.3% (30.9% to 31.7%) |
| Default rate among fast-tracked loans | 1.05% (0.93% to 1.17%) | 1.00% (0.86% to 1.17%) |
| Risk limit, on the upper end of the interval | **fail** | fail |

- **Against the baseline:** the scorecard fast-tracks 22.4 percentage points more applications
  (interval 22.0 to 22.8) at about the same default rate. The baseline is the best rule of thumb
  found on the validation year: businesses running for more than 2 years with a loan above
  $150,000.
- **Against the limit:** it fails. FY2023 loans defaulted at 2.88%, against 1.90% in FY2022, when
  the limit and cut-off were set. The fast-track default rate (1.05%) is below half of FY2023's
  own default rate (1.44%), and AUC rose from 0.7078 to 0.7384, so the model still ranks loans
  well. The limit is breached because every loan got riskier. That is what this design is meant
  to show before a model is used: a cut-off fixed on one year does not hold its default rate when
  the whole book changes. The model card lists the actions.

![Fast-track share against default rate on the test year](results/fast_track_vs_default_rate.png)

## Deployment: a local scoring service anyone can run

The model is served by a FastAPI service in a Docker container, on this machine. The demo starts the API from the image, then
scores example 4 and example 5 in the browser (about 1 minute):

![Demo: start the scoring API from the Docker image, then score applications in the browser](docs/brief/demo.gif)

**What is deployed**

- **The model file** `artifacts/model.joblib` (14 KB, committed): the scorecard, the calibration,
  the cut-off, the feature list, the model version and a hash of the config it was built from.
- **One scoring function** (`score_applications` in `src/p1_credit_ml/scoring.py`), used by batch
  scoring, the evaluation and the API, so they cannot drift apart.
- **The API** (`src/p1_credit_ml/service.py`): `POST /score` takes one application and returns the
  PD, band, cut-off, score, three reasons, model version and config hash; `GET /health` reports
  the model version; `/docs` is a browser form for trying it. Impossible inputs, such as a
  guarantee larger than the loan, are rejected with a 422 error. A category the model has not
  seen is scored like a missing value.
- **The image** (`Dockerfile`): the locked package versions from `uv.lock`, the model file, a
  non-root user and a Docker health check.

**How it is checked**

- A test sends the committed example applications to the committed model through the API and
  compares the PDs and reasons with `results/reason_examples.md`.
- Other tests check that the API and batch scoring give the same answers, that the points add up
  to the score, and that more points always mean a lower-risk bin for every feature.
- `uv run task p1-smoke` sends the five examples to a running service, local or in Docker.

**Try it (no data download needed)**

```
uv sync --all-packages
uv run task p1-docker-build    # about 5 minutes the first time; the image is 3.85 GB
uv run task p1-docker-run      # ready in about 20 seconds on http://127.0.0.1:8000/docs
uv run task p1-smoke           # in a second terminal: scores the five example applications
```

Without Docker, `uv run task p1-serve` runs the same API directly. For a screen recording,
`uv run task p1-demo --part 1` shows the image and starts the API, and `--part 2` scores the
examples, prints the test-year result and stops it.

A response for one application (from `results/reason_examples.md`, example 4):

```
PD 3.08%, FULL REVIEW (cut-off 1.84%), model v1
  ↑ Industry: transportation and warehousing (NAICS 48) raises the PD
  ↓ SBA processing method: Preferred Lenders Program lowers the PD
  ↑ Business is 2 years old or less raises the PD
```

**Not yet production:** no authentication, no audit store of scores and overrides, and no live
URL. Those are in Next steps.

## Design decisions

- **Default = charged off within 36 months of approval**, so every loan in the data has a
  complete outcome window (ADR 0001).
- **Out-of-time split:** train FY2010-FY2016, validation FY2022, test FY2023. FY2017-FY2021 are
  left out because their windows overlap COVID payment relief. Every choice (bins, calibration,
  cut-off, baseline threshold) is made on train and validation; the test year is scored once.
- **Leakage audit.** Only fields known at application are used, checked by a unit test against
  `configs/column_classification.yaml`. Loan term was dropped: a first scorecard with it scored
  better on validation than on training, a sign of leakage, and the data profile then showed the
  files rewrite the term of charged-off loans (`results/data_profile.md`).
- **A scorecard, not gradient boosting.** Points that add up to the score give exact reasons and
  can be checked by hand. Two features were left out because their coefficients had the wrong
  sign (revolving lines default more but got more points), which would have given reasons that
  point the wrong way (`results/scorecard.md`, feature sign check).
- **Bin trends** are left to optbinning ("auto"). Forcing a monotonic trend on the numeric
  features is a next step.
- **Calibration** on the validation year (Platt scaling), because the underwriter sees the PD as a
  number. **The cut-off is a PD value**, not a percentile, so it does not move with the applicant
  mix.
- **The baseline changed.** The rule first written used the SBA guarantee share, but guarantee
  share does not rank risk in one direction, and no threshold on it kept within the limit. The
  loan amount rule is a stronger comparison.
- **Risk limit checked on the upper end of a bootstrap interval**, not the measured rate.

## Lifecycle

- **Reproducible:** `uv run task p1-train` runs the whole pipeline from the raw SBA files to every
  file in `results/`, with a fixed seed, config files and `uv.lock`.
- **Tracked:** each training and evaluation run is logged to a local MLflow store (parameters,
  metrics, the model file, the git commit). `uv run task p1-mlflow-ui` to browse.
- **Monitored:** `results/psi_report.md` gives the PSI of the score and every feature, with the
  retraining triggers. SBA processing method (PSI 0.968 on FY2023) and business age (0.436) are
  above the review threshold.
- **Documented:** [one-page brief](docs/brief/p1_brief.pdf), [model card](docs/model_card.md) in
  the style of SR 11-7, ADR 0001 (target and years), [ADR 0002](docs/adr/0002-local-deployment.md)
  (deployment).
- **Deployed locally:** see [Deployment](#deployment-a-local-scoring-service-anyone-can-run).

## How to run the pipeline

The raw SBA files go in `data/raw/` (names in `configs/base.yaml`).

```
uv run task p1-train       # all of the below, in order
uv run task p1-load        # raw SBA files -> data/interim/sba_7a.parquet
uv run task p1-profile     # results/data_profile.md
uv run task p1-target      # defaults and splits -> data/processed/target.parquet
uv run task p1-features    # features -> data/processed/features.parquet
uv run task p1-scorecard   # scorecard, calibration, cut-off -> artifacts/model.joblib, results/scorecard.md
uv run task p1-evaluate    # test year, once -> results/evaluation.md and the chart
uv run task p1-explain     # results/reason_examples.md, feature importance, examples/applications.json
uv run task p1-monitor     # results/psi_report.md
```

## What I would do at a bank's scale

- Train and score on the **requested** amounts from the application, and add the information an
  underwriter actually has: financial statements, bureau scores, account history.
- Put the model file in a **model registry** with an approval step before promotion, so the
  version on every score traces to a sign-off.
- **Log every score, band and override** to an audit store; the override rate is the first signal
  that underwriters do not trust the score for some group.
- **Independent validation** by a separate team, using the same one-command rebuild.
- **Recalibrate on a schedule** and watch the fast-track default rate by vintage, since a fixed
  cut-off does not hold its default rate when the book gets riskier, as FY2023 shows.
- Run any new model as a **challenger** beside the scorecard on live applications before
  switching.

## Next steps

- **Act on the test result:** recalibrate on the most recent complete year and rerun the cut-off
  search; consider a limit that moves with a leading indicator of portfolio risk.
- **Gradient boosted trees as a challenger**, tuned on the validation year (distributed tuning if
  the search grows), judged on the same test against the scorecard.
- **Survival model** of time to default, which uses loans whose window is not yet complete
  instead of dropping them.
- **Loss given default and expected loss**, so the cut-off can weigh review time saved against
  losses.
- **Monotonic bin trends** on loan amount and guarantee share, and a serving-only dependency set
  to slim the Docker image.
- **Live endpoint:** push the same image to a container service, with authentication, scaling and
  an audit store.
- **Recover the original loan term.** The files rewrite the term of charged-off loans, so term is
  not used (problem statement, section 5). An earlier SBA snapshot, published before most of these
  loans were charged off, would hold the original terms. The files have no loan number, so loans
  would have to be matched across snapshots on borrower, lender, approval date and amount.
