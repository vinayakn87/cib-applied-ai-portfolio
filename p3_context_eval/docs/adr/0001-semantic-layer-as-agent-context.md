# ADR 0001: Semantic layer as agent context

- **Status:** Accepted, on the evidence below
- **Date:** 2026-12-16, result added 2026-12-23
- **Decided by:** Vinayak

## Context

An LLM that queries data needs to give the same, correct answer every time a metric is asked
for. In this project's use case the metrics are fees, FX margin and revenue. An LLM
that writes SQL directly on the original tables has to work out the joins, exchange rates and
metric definitions for each question. It can get these wrong in a query that still runs and
returns a believable figure. A confident wrong figure is the worst error for this tool. See the
[problem statement](../problem_statement.md).

## Decision

The agent gets its context from a semantic layer, and the LLM writes SQL against a view compiled
from the semantic model.

1. Joins, exchange rate lookups and currency conversion are done inside the view.
2. Each metric has a knowledge card (YAML) with its meaning, synonyms, formula, owner, version and
   approval status. It also has one verified query on the original tables: the signed golden query
   for the metric's total last quarter. Other breakdowns are dimensions in the semantic model.
3. Tables, joins, USD conversion and breakdowns are in one shared file, because every metric uses
   them.
4. A script, not an LLM, combines these into one semantic model in the Apache Ossie 0.1.1 format.
   The model names no view, so it stays portable. A separate DuckDB target file gives the view's
   name and its own verified queries, and the script builds the view from the model. The build
   stops if a verified query gives a different figure on the view than on the original tables.
   In production, a converter layer would replace this compile step and turn the same model into
   Snowflake semantic views or Databricks metric views.
5. The semantic model is the only source the LLM sees when it writes a query.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Data dictionary only | The LLM knows what each column holds and how the tables join, but has to guess what each metric means. Kept as the first baseline. |
| Metric definitions as text in the prompt | The LLM still has to apply the joins and conversions correctly each time. Kept as the second baseline. |
| The LLM fills in a form and code writes the SQL | It removes more ways to be wrong, but can only answer what the form allows. |
| An existing tool such as dbt or Cube | Suitable for production. Building a small version shows how each part works. |

## Consequences

**Benefits**

- The calculations are written once, and every question uses them.
- A metric's meaning and formula are in the same file, so they are reviewed and changed together.
- Other platforms can read the same definitions, because the format is an open standard.
- The LLM writes SQL in all three versions being compared, so only the context changes.

**Costs**

- The LLM can still choose the wrong metric, filter or period.
- A mistake in a view affects every answer. Golden queries on the original tables are there to
  catch this.
- Every new metric needs a knowledge card, and a change to the shared file if it uses a new table or
  breakdown.
- Knowledge cards contain formulas, so a domain owner may need the data team's help to write one.
- The model is portable, but the view built from it is specific to DuckDB. Each other platform
  needs its own converter.
- One view holds every metric. That suits the few metrics in this demo, but not thousands of them,
  and only metrics that have a value per payment fit in it.

## Evaluation result

The reported run (40 held-out questions, 92 answers per version) compared the compiled view with
the two baselines. Full figures are in the [results](../../results/reported_comparison.md).

| | Data dictionary | Semantic model as text | Compiled view |
|---|---:|---:|---:|
| Accuracy | 13 of 78 | 75 of 78 | 74 of 78 |
| Confident wrong figures | 48 | 0 | 1 |
| Input tokens per question | 2,943 | 5,383 | 2,849 |

Metric definitions are what make the agent accurate. With a data dictionary but no definitions it
gave 48 confident wrong figures, mostly from business rules a dictionary does not hold: which
payment statuses count, that fees must be converted to USD, and what FX margin is.
The compiled view did not make it more accurate than the same definitions written as text. The
difference of one answer is within the variation between runs.

The decision stands, for reasons other than accuracy:

- **Cost.** The view needs about half the input tokens per question of the text definitions, and
  about as many as the data dictionary alone, because the joins and currency conversion are not
  repeated in the context.
- **Checks.** A query on the view names its metric columns, so code can confirm the definition
  shown to the user is the one behind the figure. A query on the original tables cannot be checked
  this way.
- **One place for each calculation.** A median correct query on the view has 5 lines, against 22 on
  the original tables. The longer queries repeat the conversion each time, which is where an
  unnoticed error would come from.
- **Portability.** The definitions are in an open format, and a converter layer can turn them
  into each platform's semantic or metric views.

## When to revisit

- Repeated runs show the text definitions are more accurate than the compiled view. The extra
  tokens and longer queries would then be worth paying for.
- The evaluation finds confident wrong figures caused by wrong filters or periods. The form
  option would then be worth testing.
- The number of metrics outgrows one view, or one prompt. The definitions would stay. A search step
  would find the metrics a question needs, and the SQL would be generated for those only, either as
  a small view for the LLM to query or in full by code, as dbt and Looker do.
