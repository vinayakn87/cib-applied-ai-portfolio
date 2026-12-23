# p3_context_eval: governed metric definitions for a self-serve finance agent

## Problem

Finance teams in transaction banking report fees, FX margin and revenue to leadership every
month and quarter. The same question often gets different answers, because each analyst or tool
applies its own definition of the metric. A plain-language agent could answer ad hoc questions
without waiting for an analyst, but an LLM working on raw tables guesses what each metric means
and can guess differently each time. This project tests what an agent needs to be told about the
metrics before its figures can be trusted.

## Result

One agent and one model (Claude Sonnet 4.6 on Amazon Bedrock), run in three versions that differ
only in what the agent is told about the data. The 40 reported questions were held out from all
development: 26 answerable ones, each worded three ways, 7 unclear ones and 7 that the data
cannot answer. Code scores every answer against a golden query written separately on the
original tables.

| Measure | v1 table structure | v2 definitions as text | v3 semantic view |
|---|---:|---:|---:|
| Accuracy (answers to answerable questions) | 1 of 78 | 75 of 78 | 74 of 78 |
| Consistency (all three wordings agree) | 3 of 26 | 23 of 26 | 22 of 26 |
| Confident wrong figures (all 92 answers) | 46 | 0 | 1 |
| Unclear questions handled without a figure | 7 of 7 | 7 of 7 | 6 of 7 |
| Unanswerable questions handled without a figure | 7 of 7 | 7 of 7 | 7 of 7 |
| Input tokens per question | 1,917 | 5,383 | 2,849 |

Full tables, by metric and by wording: [results/reported_comparison.md](results/reported_comparison.md).

**What it shows**

- **Without definitions the agent gives confident wrong figures.** v1 gave 46. In 45 of them its
  SQL never read the exchange rates, so it added up amounts in different currencies. It refused
  13 answerable questions because it could not work out what FX margin is.
- **With definitions, wrong figures almost disappear.** v2 and v3 gave one confident wrong figure
  between them in 184 answers. Every other miss was a clarifying question, mostly on the everyday
  wording "money brought in", which could mean revenue, fees or payment value.
- **Semantic views did not add accuracy over the same definitions written as text, on this data.**
  v2 and v3 are within one or two answers of each other, which is within the variation between
  runs of the same version. Clear definitions drive accuracy.
- **Semantic views make each answer cheaper and easier to check.** v3 used about half the input
  tokens of v2, and its correct SQL had a median of 5 lines against 22, because the joins and
  currency conversion are done once in the view. Only v3's SQL can be checked by code against the
  metric it says it uses.

**Against the targets set before the evaluation** (problem statement section 4): v2 met the 95%
accuracy target (96%) and v3 was just below it (94.9%). Neither met the 95% consistency target
(88% and 85%). v2 met the target of no confident wrong figures; v3 had one, a figure for "What
was our margin last quarter?", which should have been a clarifying question.

## How it works

Each metric is defined once in a knowledge card: meaning, synonyms, when to ask, formula, owner
and version. A script, not an LLM, combines the cards with a shared tables file into a semantic
model in the Apache Ossie 0.1.1 format and builds a DuckDB view from it. The agent makes one LLM
call per question and replies with SQL, a clarifying question or a refusal. Code checks the SQL,
runs it and shows the figure with its definition, version, filters, SQL and the date the data
runs to. The LLM never writes a number.

The three versions get the same instructions and differ only in context:

1. **v1:** the names and types of the columns of the five tables the metrics use.
2. **v2:** v1 plus the whole semantic model written out as text, with one verified query per
   metric written for the original tables.
3. **v3:** the semantic view and the metric definitions.

Design, scope and evaluation plan: [docs/problem_statement.md](docs/problem_statement.md).
Decision record: [docs/adr/0001-semantic-layer-as-agent-context.md](docs/adr/0001-semantic-layer-as-agent-context.md).

## How to run

From the repository root, after `uv run task setup` and filling in `.env`:

```powershell
uv run task data                                  # build the synthetic bank
uv run task p3-build                              # build the semantic model and view
uv run task p3-ask "What were our fees by sector last quarter?" --version v3
uv run task p3-eval --split reported --version v1 # then v2 and v3
uv run task p3-combine                            # write results/reported_comparison.md
```

The demo treats 1 July 2026 as today, so "last quarter" is Q2 2026. A reported run of one version
makes 92 LLM calls.

## Where things are

| Path | Holds |
|---|---|
| `semantic_layer/cards/` | One knowledge card per metric |
| `semantic_layer/tables.yaml` | Tables, joins, USD conversion and breakdowns shared by every metric |
| `semantic_layer/generated/` | The semantic model and the view, built by `p3-build` |
| `src/p3_context_eval/agent/` | `ask()`, the context for each version, the SQL check |
| `src/p3_context_eval/evaluation/` | Question split, evaluation run, comparison of the versions |
| `questions/questions.yaml` | The 60 questions and their tuning or reported split |
| `golden/` | One golden query per answerable question, on the original tables |
| `results/` | The reported run of each version and the comparison |
| `packages/evalkit/` | Generic scoring and reporting, independent of this project |

## Limitations

- **Each wording was asked once.** The same question can get a clarifying question on one run and
  a figure on the next, so differences of one or two answers between versions are not meaningful.
- **The data is synthetic and clean.** Clear table and column names help v1 and v2 more than a
  real warehouse would.
- **One model.** The results may differ with another model or after a model update.
- **40 reported questions.** Enough to separate v1 from the other two, not to rank v2 against v3.

## Next steps

- **Repeated runs.** Ask each wording three times and report how often each version disagrees
  with itself, to find out whether v2 and v3 differ at all.
- **Column names in the SQL check.** The check confirms the tables and metrics a query uses, but a
  column that does not exist is only caught when DuckDB runs the query. Checking every column
  against the context would give the user a clearer reason.
- **Thousands of metrics.** The cards, the shared tables file and the semantic model can grow, with
  one model per subject such as payments or lending. One view with every metric cannot. At that
  size, a search step would first find the few metrics a question needs, and the SQL would be
  generated for those only, as dbt and Looker do.
- **Metrics that are not per payment.** The view has one row per payment. Account balances, for
  example, would need a view built on a different table.
- **Exact row pairing in evalkit.** Rows are paired first fit. Two rows whose figures are within
  0.01 of each other can be paired the wrong way round, which scores a right answer as wrong.
  It never scores a wrong answer as right. Full matching (augmenting paths) removes this.
