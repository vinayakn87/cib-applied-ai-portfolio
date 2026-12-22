# p3_context_eval: governed semantic layer and evaluation kit

*Placeholder. Problem, headline result and how to run will be added when the project is built.*

See [docs/problem_statement.md](docs/problem_statement.md).

**Built so far:** fees, FX margin, revenue, payment count and payment value are each defined once in a knowledge card, and a script turns the cards and the shared tables file into a semantic model and a queryable view.
Each metric matches three golden queries written separately on the original tables, and FX margin also matches the ledger; run `uv run task p3-build` to rebuild it.

## Next steps

- **Thousands of metrics.** The cards, the shared tables file and the semantic model can grow, with
  one model per subject such as payments or lending. One view with every metric cannot. At that
  size, a search step would first find the few metrics a question needs, and the SQL would be
  generated for those only, as dbt and Looker do.
- **Metrics that are not per payment.** The view has one row per payment. Account balances, for
  example, would need a view built on a different table.
- **Exact row pairing in evalkit.** Rows are paired first fit. Two rows whose figures are within
  0.01 of each other can be paired the wrong way round, which scores a right answer as wrong.
  It never scores a wrong answer as right. Full matching (augmenting paths) removes this.
