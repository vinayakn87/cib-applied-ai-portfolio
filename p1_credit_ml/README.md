# p1_credit_ml: SME loan default model

*To be written once there is an evaluation result.* The business problem is in
[docs/problem_statement.md](docs/problem_statement.md).

## How to run

```
uv run task p1-load        # raw SBA files -> data/interim/sba_7a.parquet
uv run task p1-profile     # results/data_profile.md
uv run task p1-target      # defaults and splits -> data/processed/target.parquet
uv run task p1-features    # features -> data/processed/features.parquet
uv run task p1-scorecard   # points scorecard -> results/scorecard.md, logged to MLflow
uv run task p1-mlflow-ui   # browse the local MLflow runs
uv run task p1-train       # placeholder
uv run task p1-evaluate    # placeholder
uv run task p1-monitor     # placeholder
```

Parameters are in `configs/base.yaml`.

## Next steps

- **Recover the original loan term.** The files rewrite the term of charged-off loans, so term is
  not used (problem statement, section 5). An earlier SBA snapshot, published before most of these
  loans were charged off, would hold the original terms. The files have no loan number, so loans
  would have to be matched across snapshots on borrower, lender, approval date and amount.
