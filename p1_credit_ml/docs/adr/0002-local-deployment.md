# ADR 0002: Serve the model from a local container

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decided by:** Vinayak

## Context

The underwriter needs a score for one application at a time: the PD, the band, the cut-off and
three reasons (problem statement, section 2). The test year also has to be scored in bulk, for
the evaluation. The demo has to be something a reviewer, such as a hiring manager, can run and
try on their own machine, with no cloud account, no SBA data download and no access to anything
private. The project rule is that p1 runs locally, with no AWS.

Three things can go wrong in deployment:

- **Training-serving skew:** the service builds features or applies the cut-off differently from
  the code that was evaluated, so the evaluated results do not describe what is served.
- **Version drift:** the service runs with different package versions from training, and the
  saved model loads but behaves differently.
- **Untraceable scores:** a score cannot be tied back to the model and settings that produced it.

## Decision

1. **One model file.** `p1-scorecard` saves everything scoring needs in
   `artifacts/model.joblib`: the fitted scorecard (bins and points), the calibration, the kept
   categories, the cut-off, the reference points for the reasons, the model version and a hash
   of the config file. The file is small and is committed, so serving needs no SBA data.
2. **One scoring function.** `scoring.score_applications` takes raw SBA fields and returns the
   PD, score, band and reasons. `p1-evaluate`, `p1-explain` and the API all call it, so the
   evaluated scores and the served scores come from the same code.
3. **A small API.** FastAPI, with `POST /score` for one application and `GET /health`. The
   request is a Pydantic model that rejects unknown fields, negative amounts and a guarantee
   larger than the loan. Every response carries the model version and config hash. FastAPI's
   `/docs` page lets a reviewer try it in the browser.
4. **A Docker image with locked versions.** `p1_credit_ml/Dockerfile` installs p1 from
   `uv.lock`, the same versions used for training, copies the model file and runs the API as a
   non-root user. `.dockerignore` keeps data, MLflow runs and secrets out of the image.
5. **Checks a reviewer can run.** `tests/unit/test_committed_model.py` sends the committed
   example applications to the committed model through the API and compares the answers with
   `results/reason_examples.md`. `p1-smoke` sends the same examples to a running service, local
   or in Docker.

How to run it:

```
uv run task p1-serve           # local, no Docker
uv run task p1-docker-build    # or build the image
uv run task p1-docker-run      # and run it
uv run task p1-smoke           # send the five examples to whichever is running
```

## Alternatives considered

- **Cloud deployment (SageMaker endpoint, or a container service).** Production would need it,
  but a reviewer could not run it without an AWS account, and the project rule is no AWS for p1.
  The same image can be pushed to a registry and run by a container service unchanged; that is
  a next step.
- **Serve through MLflow (`mlflow models serve`).** MLflow already tracks the runs. Its model
  server would need the scorecard wrapped as an MLflow model with custom code for the
  calibration, the band and the reasons, and its request format is less clear to a reviewer
  than one typed endpoint. MLflow stays the record of runs; the model file is logged there as
  an artifact.
- **Export the points table and score without optbinning.** The scorecard is a table, so a
  service could score with plain lookups and no pickled model. It would duplicate the binning
  logic, which is the training-serving skew the single scoring function avoids.
- **Retrain inside the container on start-up.** It would need the SBA data in the image or a
  download on start, and every start could produce a slightly different file. A fixed, committed
  model file is what an approval process signs off.

## Consequences

- The model file is a joblib pickle. Loading a pickle can run code, so only files written by
  this project are loaded, and the image is built from the repository, not from a downloaded
  model.
- The image installs all of p1's dependencies, including MLflow and matplotlib, which serving
  does not use, and `shared`, which brings LLM client libraries. It is 3.85 GB, and writing it
  to disk takes about 5 minutes, much larger than serving needs. A serving-only dependency group
  would slim it.
- There is no authentication, rate limiting or audit store of requests and scores. These are
  production needs, listed in the README next steps.
- A new model means a new model file, a new image and a new version number. Nothing changes the
  served model while it runs.

## When to revisit

- When the model has to serve real applications: cloud deployment, authentication, an audit
  store of every score and override, and a model registry with approval before promotion.
- When a second model (for example gradient boosted trees) is a candidate: run it beside the
  scorecard on the same applications (champion and challenger) before switching.
