# p3_context_eval: Semantic models as context for LLMs that query data

LLMs that query data return confident wrong figures when they lack context: the SQL runs and the
number looks right. This project gives the LLM a governed semantic model as context and measures
what changes.

## How a semantic model adds meaning

A table tells the LLM column names and types. It does not say which payments count, which currency
a fee is in, or what "FX margin" means. The LLM fills those gaps with guesses, and the guesses still
give SQL that runs.

A semantic model writes the business context down once, next to the data:

- **Metrics:** for each, a plain-language definition, what it excludes, synonyms, what it is not to
  be confused with, when to ask a clarifying question, the formula, the aggregation, the unit, one
  verified query, an owner, a version and an approval status.
- **Dimensions:** the columns to filter and group by, such as sector, country and booking quarter,
  each with its meaning.
- **Relationships:** how the tables join, so that no join can duplicate a payment.

Domain owners write one knowledge card per metric; code, not an LLM, builds the model from the
cards. The model is in an open format (Apache Ossie 0.1.1) and names no platform object, so an LLM
can read it as it is, or code can convert it for a data platform. In this demo, code compiles it to
one DuckDB view. In production, a converter layer would replace that step and turn the same model
into Snowflake semantic views or Databricks metric views, which the platform then keeps.

**Use case:** a dummy transaction banking dataset, generated for this project (payments, accounts,
clients, fees and FX rates, in six currencies). It has five metrics: **payment count**, **payment
value** in USD, **fees** in USD, **FX margin** in USD and **revenue** (fees plus FX margin). Banking
is only the demo: the method does not depend on it.

## How we tested

The agent, the model (Claude Sonnet 4.6 on Amazon Bedrock) and the instructions are the same in
every version. Only the context changes, one step at a time:

| Version | The LLM is given | SQL runs on | Question it answers |
|---|---|---|---|
| **v1** Data dictionary | The five tables: each column's type and meaning, keys, calculated columns, the USD rate query and the joins. No metrics | Bank tables | Is a data dictionary enough? |
| **v2** Semantic model as text | v1, plus every metric from the semantic model: definition, formula on the tables and one verified query | Bank tables | Do metric definitions fix it? |
| **v3** Compiled view | The same metric definitions, and the columns of one DuckDB view compiled from the model. Not the tables | `payments_view` only | What does a view add over the text? |

v1 to v2 measures the effect of the metric definitions. v2 to v3 measures the effect of the view,
because both get the same definitions. v3 is not v2 plus a view: it sees only the view, so the LLM
cannot rebuild a formula from the tables.

Of 60 questions, 20 were used only to check the pipeline. The other 40 were held out from all
development: 26 answerable ones, each in three wordings (plain, synonym, everyday), 7 unclear ones
that need a clarifying question, and 7 the data cannot answer.

**26 answerable × 3 wordings = 78 answers, plus 7 unclear and 7 unanswerable = 92 answers per
version.** Answers are scored by code against golden queries written separately on the original
tables. A figure given for an unclear or unanswerable question counts as a
confident wrong figure.

## Result

**A data dictionary is not enough: the LLM needs the metric definitions. A compiled view gives them
at the size of a data dictionary, in a form code can check.**

![Right answers, confident wrong figures and input tokens for the three versions](docs/brief/results.svg)

| Measure | v1 Data dictionary | v2 Semantic model as text | v3 Compiled view |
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
  variation between runs. The view halves the input tokens and shortens the median query from 22
  lines to 5. Code can confirm that a v3 answer uses the tested metric column it names. With
  definitions as text, the LLM rewrites the formula in each query, and code cannot reliably tell
  whether two queries compute the same thing. Neither version checks filters or periods.
- **v3 against v1: same context size, different result.** The view needs about as many input
  tokens as the data dictionary (2,849 against 2,943) and gets 74 of 78 right instead of 13.

Full tables: [results/reported_comparison.md](results/reported_comparison.md).

## Demo

![Demo: build the semantic layer, ask the same question with v1 and v3, a refusal, the result](docs/brief/demo.gif)

The same question with v1 and v3, then a question the data cannot answer. Run it with
`uv run task p3-demo`.

## Build flow: code, no LLM

```mermaid
flowchart LR
    cards["Knowledge cards<br/>one per metric:<br/>meaning, synonyms,<br/>formula, owner, version"] --> build
    tables["tables.yaml<br/>joins, USD conversion,<br/>dimensions"] --> build
    build["Build script<br/>p3-build"] --> model["Semantic model<br/>Apache Ossie 0.1.1<br/>portable, no view"]
    model --> view["payments_view<br/>compiled view, DuckDB"]
    target["targets/duckdb_view.yaml<br/>view name, base table"] --> view
    golden["Golden queries<br/>on the original tables"] -. integration tests .-> view
    model -. next step .-> conv["Converter layer<br/>Snowflake semantic views,<br/>Databricks metric views"]
```

Each metric is defined once. The model holds no platform detail: the DuckDB target adds the view
name, and the build compiles the view, which does the joins and currency conversion. The compiled
view stands in for a converter layer that would produce each platform's own semantic or metric
views from the same model. The build runs each
metric's verified query on the original tables and on the view and stops if the figures differ.
Tests also check the view against golden queries written separately on the original tables.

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

## Tech stack

| Layer | Tool |
|---|---|
| Language and tooling | Python 3.12, uv workspace, taskipy tasks, ruff, pytest, pre-commit |
| Data and SQL engine | DuckDB: the synthetic bank, the view, and the parser behind the SQL check |
| Semantic model | Apache Ossie 0.1.1 YAML, validated against its JSON schema in tests |
| Schemas | Pydantic v2 for knowledge cards, the model, config and every LLM reply |
| Agent | pydantic-ai, with three typed replies: SQL, a clarifying question or a refusal |
| LLM | Claude Sonnet 4.6 on Amazon Bedrock, temperature 0, through one module set by env vars |
| Evaluation | `evalkit`, a scoring package written for this project, with no dependency on it |

## Key decisions

| Decision | Alternative | Trade-off | Why we chose it |
|---|---|---|---|
| Semantic model in an open format (Apache Ossie) | A vendor format, such as Snowflake semantic views or dbt MetricFlow | Young standard, few tools read it yet | One set of definitions that a converter can turn into any platform's views, and an LLM can read as it is |
| People write knowledge cards; code builds the model | Generate definitions from the schema with an LLM | Each new metric needs a card and a review | Definitions are owned, versioned and tested; the LLM never invents one |
| The LLM queries a view compiled from the model (v3) | The LLM rebuilds each formula from the model as text (v2) | One more build step; only per-payment metrics fit in the view | Same accuracy, half the input tokens, and code can check which metric an answer used |
| pydantic-ai as the agent framework | LangChain or LangGraph; the provider's SDK called directly | A young library with breaking changes between versions, so it is pinned below 3 | Replies are Pydantic types (SQL, clarifying question or refusal), validated before code acts on them. The provider is set by configuration, so Bedrock can be swapped for another gateway. Tests run the full `ask()` with a scripted model and no LLM call. One call per question needs no graph or chain |
| One LLM call per question; DuckDB computes every figure | An agent loop that retries or reasons in steps | No self-correction on a hard question | Predictable cost and time; no number is written by the LLM |
| Clarifying question and refusal are typed replies | Free text, or always answer | The LLM must pick one of three shapes | Unclear and unanswerable questions are handled and scored, not guessed |
| SQL check with DuckDB's own parser | Regular expressions, or a separate SQL parser | Tied to DuckDB's SQL dialect | It reads the query exactly as the engine will, including subqueries and WITH blocks |
| Scoring by code against golden queries | An LLM judge | Each golden query is written and signed by hand | Same score every time, and no judge to trust |
| DuckDB on a laptop | A cloud warehouse | No scale or concurrency | Free, reproducible from one command, no cloud resources |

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
| `semantic_layer/` | Knowledge cards, `tables.yaml`, the DuckDB view target, the generated model and view |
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
- The SQL check confirms tables and metrics, not filters, periods or breakdowns.
- One LLM call per question: no follow-up questions and no retry.
- One view holds every metric, so only metrics with a value per payment fit.

## Next steps

- **Converter layer.** Turn the model into Snowflake semantic views and Databricks metric views, in
  place of the DuckDB view.
- **Check filters and periods.** The LLM returns metrics, dimensions and filters; code checks each
  against the model and writes the SQL.
- **Conversational agent.** An agentic loop that keeps the conversation going, answers follow-up
  questions and retries a failed query, with DuckDB still computing every figure.
- **Measure variation.** Ask each wording several times, with more than one model and on real, less
  tidy data.
- **Scale beyond one view.** One model per subject, a search step that picks the metrics a question
  needs, and metrics with no value per payment, such as balances.
- **Smaller items.** Check column names in the SQL check, and pair rows exactly in evalkit instead of
  first fit.
