# ADR 0001: Semantic layer as agent context

- **Status:** Proposed
- **Date:** 2026-12-16
- **Decided by:** Vinayak

## Context

Finance users need the same answer every time they ask about fees, FX margin or revenue. An LLM
that writes SQL directly on the original tables has to work out the joins, exchange rates and
metric definitions for each question. It can get these wrong in a query that still runs and
returns a believable figure. A confident wrong figure is the worst error for this tool. See the
[problem statement](../problem_statement.md).

## Decision

The agent gets its context from a semantic layer, and the LLM writes SQL against semantic views.

1. Joins, exchange rate lookups and currency conversion are done inside the views.
2. Each metric has a knowledge card (YAML) with its meaning, synonyms, formula, owner, version and
   approval status. It also has one verified query: the simplest query for the metric, tested
   against a golden query. Other breakdowns are dimensions in the semantic model.
3. Tables, joins, USD conversion and breakdowns are in one shared file, because every metric uses
   them.
4. A script, not an LLM, combines these into one semantic model in the Apache Ossie 0.1.1 format,
   and builds the views from it.
5. The semantic model is the only source the LLM sees when it writes a query.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Table structure only | The LLM has to guess what each metric means. Kept as the first baseline. |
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
- The definitions are portable, but the views built from them are specific to DuckDB.
- One view holds every metric. That suits the few metrics in this demo, but not thousands of them,
  and only metrics that have a value per payment fit in it.

## When to revisit

- The text baseline scores as well as the semantic views. The case would then rest on portability
  and on definitions that code can run and check, not on accuracy.
- The evaluation finds confident wrong figures caused by wrong filters or periods. The form
  option would then be worth testing.
- The number of metrics outgrows one view, or one prompt. The definitions would stay. A search step
  would find the metrics a question needs, and the SQL would be generated for those only, either as
  a small view for the LLM to query or in full by code, as dbt and Looker do.
