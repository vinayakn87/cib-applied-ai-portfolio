# p3_context_eval: Semantic models as context for LLMs that query data

LLMs that query data return confident wrong figures when they lack context: the SQL runs and the
number looks right. This project gives the LLM a governed semantic model as context and measures
what changes.

**Use case:** fees, FX margin and revenue on a synthetic transaction bank (five tables, many
currencies). The method does not depend on banking.

## How we tested

The agent, the model (Claude Sonnet 4.6 on Amazon Bedrock) and the instructions are the same in
every version. Only the context changes, one step at a time:

| Version | The LLM is given | SQL runs on | Question it answers |
|---|---|---|---|
| **v1** data dictionary | The five tables: each column's type and meaning, keys, calculated columns, the USD rate query and the joins. No metric definitions | Bank tables | Is a data dictionary enough? |
| **v2** definitions as text | v1, plus the metric definitions as text and one verified query per metric | Bank tables | Do metric definitions fix it? |
| **v3** semantic view | The same definitions, and the columns of a view built from them | `payments_view` only | What does a view add over the text? |

v1 to v2 measures the effect of metric definitions. v2 to v3 measures the effect of the view, because
both get the same definitions.

Of 60 questions, 20 were used only to check the pipeline. The other 40 were held out from all
development: 26 answerable ones, each in three wordings (plain, synonym, everyday), 7 unclear ones
that need a clarifying question, and 7 the data cannot answer.

**26 answerable × 3 wordings = 78 answers, plus 7 unclear and 7 unanswerable = 92 answers per
version.** Answers are scored by code against golden queries written separately on the original
tables. A figure given for an unclear or unanswerable question counts as a
confident wrong figure.

## Result

**A data dictionary is not enough: the LLM needs the metric definitions. A semantic view gives them
at the size of a data dictionary, in a form code can check.**

![Right answers, confident wrong figures and input tokens for the three versions](docs/brief/results.svg)

| Measure | v1 data dictionary | v2 definitions as text | v3 semantic view |
|---|---:|---:|---:|
| Accuracy (of 78 answers) | 13 of 78 | 75 of 78 | 74 of 78 |
| Consistency (of 26 questions, all three wordings agree) | 7 of 26 | 23 of 26 | 22 of 26 |
| Confident wrong figures (of 92 answers) | 48 of 92 | 0 of 92 | 1 of 92 |
| Unclear questions handled (of 7) | 7 of 7 | 7 of 7 | 6 of 7 |
| Unanswerable questions handled (of 7) | 7 of 7 | 7 of 7 | 7 of 7 |
| Input tokens per question | 2,943 | 5,383 | 2,849 |

- **v1, data dictionary: the LLM still hallucinates figures.** The dictionary says what each column
  holds, not the business rules. 13 of 14 wrong payment value answers counted settled payments only
  (returned ones count too), 11 of 14 wrong fee answers added up fees in different currencies, and
  FX margin got 11 refusals and 7 wrong figures out of 18.
- **v1 to v2, metric definitions: accuracy is fixed.** Right answers go from 13 to 75 of 78, and
  wrong figures from 48 to 0.
- **v2 to v3, the view: same accuracy, lower cost, checkable.** 74 against 75 of 78 is within the
  variation between runs. The view halves the input tokens, shortens the median query from 22 lines
  to 5, and lets code check each answer against the metric it uses.
- **v3 against v1: same context size, different result.** The view needs about as many input
  tokens as the data dictionary (2,849 against 2,943) and gets 74 of 78 right instead of 13.

Full tables: [results/reported_comparison.md](results/reported_comparison.md).

## Build flow: code, no LLM

```mermaid
flowchart LR
    cards["Knowledge cards<br/>one per metric:<br/>meaning, synonyms,<br/>formula, owner, version"] --> build
    tables["tables.yaml<br/>joins, USD conversion,<br/>breakdowns"] --> build
    build["Build script<br/>p3-build"] --> model["Semantic model<br/>Apache Ossie 0.1.1"]
    model --> view["payments_view<br/>DuckDB view"]
    golden["Golden queries<br/>on the original tables"] -. integration tests .-> view
```

Each metric is defined once. The view does the joins and currency conversion, and tests check it
against golden queries written separately on the original tables.

## Ask flow: one LLM call per question

```mermaid
flowchart LR
    q["Question"] --> llm["LLM<br/>with the version's context"]
    llm -- "clarifying question<br/>or refusal" --> user["Shown to the user"]
    llm -- SQL --> check{"SQL check<br/>allowed tables only;<br/>v3: metric matches label"}
    check -- fails --> no["Could not answer"]
    check -- passes --> run["DuckDB runs the SQL"]
    run --> answer["Answer<br/>figure, definition, version,<br/>SQL, data date"]
```

The LLM never writes a number. The context it gets depends on the version (see
[How we tested](#how-we-tested)).

## Run

```powershell
uv run task data                                  # build the synthetic bank
uv run task p3-build                              # build the semantic model and view
uv run task p3-ask "What were our fees by sector last quarter?" --version v3
uv run task p3-eval --split reported --version v1 # then v2 and v3; 92 LLM calls each
uv run task p3-combine                            # write results/reported_comparison.md
```

Run `uv run task setup` and fill in `.env` first. The demo treats 1 July 2026 as today.

## Where things are

| Path | Holds |
|---|---|
| `semantic_layer/` | Knowledge cards, `tables.yaml`, the generated model and view |
| `src/p3_context_eval/agent/` | `ask()`, the context for each version, the SQL check |
| `src/p3_context_eval/evaluation/` | Question split, evaluation run, comparison |
| `questions/`, `golden/` | 60 questions and one golden query per answerable question |
| `results/` | Reported runs and the comparison |
| `packages/evalkit/` | Generic scoring, independent of this project |

Design and scope: [problem statement](docs/problem_statement.md). Decision:
[ADR 0001](docs/adr/0001-semantic-layer-as-agent-context.md). One-page brief:
[p3_brief.pdf](docs/brief/p3_brief.pdf).

## Limitations

- Each wording was asked once, so a difference of one or two answers is not meaningful.
- Synthetic, clean data and one model.

## Next steps

- Ask each wording three times to measure run-to-run variation.
- Check column names in the SQL check, not only tables and metrics.
- Scale to many metrics: one semantic model per subject and a search step that picks the metrics a
  question needs.
- Support metrics that are not per payment, such as balances.
- Exact row pairing in evalkit, instead of first fit.
