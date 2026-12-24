# Problem statement: Semantic models as context for LLMs that query data

## 1. Problem and use case

LLMs that query data return confident wrong figures when they lack context. Working from tables
alone, an LLM has to guess what each metric means, how tables join and how values convert. Its SQL
runs and returns a believable number, so the error is hard to see. This project tests whether a
governed semantic model, given to the LLM as context, removes those errors, and what it adds over
the same definitions written as plain text.

The method is shown on one use case, chosen because its metrics are easy to get wrong: finance
reporting in transaction banking. The rest of this section describes that use case.

### Use case: finance reporting in transaction banking

Finance teams and analysts in transaction banking report fees, FX margin and revenue to
leadership, mostly monthly and quarterly. The main problem is inconsistency: the same question
can get different answers, because each person or tool that answers it applies its own
definition of the metric.

Typical questions are:

- What fees did we earn this month?
- What FX margin did we earn this month?
- Who are the top 10 clients by revenue, by region and client type?
- How do revenue, fees and FX margin break down by sector?

"Fees earned" shows how this happens. One analyst includes fees on payments that were later
returned, and another excludes them. Both queries run and both totals look plausible. This
project counts every fee charged, whether or not the payment was later returned. That is a
simplifying assumption. What matters is that the definition is written down, has an owner and
is applied the same way everywhere.

When two figures for the same quarter reach leadership, reports are restated, analysts spend
time reconciling them, and trust in the source falls.

Speed is the second problem. Standard reports answer some of these questions. Any other
question goes to an analyst, who writes the code for it from scratch. Leadership waits longer
for the answer, and the analyst has less time for strategic work.

A self-serve tool that answers questions in plain language could remove most of that wait, but
it can make the main problem worse. An LLM agent working directly on the tables has to guess
what each metric means, and can guess differently each time. Metric definitions therefore need
to be governed and validated before a self-serve tool can be trusted, and every platform that
answers these questions needs to use the same ones.

## 2. Users and decisions supported

**Primary user:** the finance user who asks the question and puts the answer in a monthly or
quarterly report.

**Second user:** the analyst, who handles the questions the tool cannot answer.

**Decisions.** These are illustrative examples, not findings from user research:

- Reprice a client whose FX margin is falling.
- Move client coverage towards a sector where revenue is growing.

**Ownership of definitions.** Each metric belongs to one domain, and each domain has one owner
who gives final approval on its metrics. The demo uses two domains:

| Domain | Metrics |
|---|---|
| Payments | Fees, payment count, payment value |
| Finance | FX margin, revenue |

**What the user sees with every answer:** the metric definition and its version, the filters and
dates applied, the SQL, and the date the data runs to.

**When the question does not match a governed metric,** the tool asks a clarifying question and
offers the closest governed metrics. If it is still unclear which metric is meant, the tool
gives no figure and says why.

## 3. Scope

This phase answers factual questions: what happened, for which clients, in which period.

**In scope**

- Metrics: fees, FX margin, revenue, payment count and payment value.
- Breakdowns: client, client type, country, sector, currency, and month or quarter.
- A semantic layer kept separate from the tools that use it, so that it can give every platform
  the same context. This project connects the first one: an agent that answers questions in
  plain language.
- `evalkit`, a package that runs one question set against several versions of a system, scores
  each answer against a known correct one, and compares the versions. It is built for this
  project first and kept independent so that p2_payments_agent can use it later.

**Simplified for this demo**

- The data is synthetic.
- Revenue is fees plus FX margin. The data has no lending or deposit income.
- Fees count every fee charged, including on payments that were later returned.
- FX margin follows the same rule, although the ledger reverses the conversion when a payment is
  returned. One rule for all five metrics keeps them comparable.
- Totals across currencies are reported in USD.
- Each metric names its domain and owner, but approval happens outside the tool.

**Out of scope:** web interface, user permissions, live data, forecasting, and an approval
workflow for definitions.

**Later phases**

| Phase | Question | Example |
|---|---|---|
| This project | What happened? | What was FX margin by sector last quarter? |
| Next | Why did it happen? | Why did FX margin fall in this sector? |
| After that | So what, and how do we respond? | Which clients should we reprice, and how? |

The later phases need more context than metric definitions, such as what drives each metric
and which actions are available.

## 4. Success metrics

The targets below were set before any evaluation was run.

**Technical**

| Measure | What it means | Target |
|---|---|---|
| Accuracy | Share of answerable questions where the result matches the golden query output in full. A partial match counts as wrong. | At least 95% |
| Consistency | Share of answerable questions that give the same figure in all three wordings: plain, with synonyms, and in everyday words | At least 95% |
| Confident wrong figures | Share of all questions where the tool gives a wrong figure without any warning | None in the test set |

Confident wrong figures are the worst error, because nothing tells the user to check them before
they reach a leadership report. A refusal costs time, but it is visible. This measure is
therefore reported next to accuracy, not below it. Together the targets mean that every question
the tool misses must end in a clarifying question or a refusal, never in a wrong figure.

Consistency is measured separately from accuracy because a tool can give the same wrong figure
every time.

**Baselines.** The agent with the semantic layer is compared with two others:

1. The same agent with a data dictionary: what each column of the tables means, keys,
   calculated columns, the USD rates and the joins, but no metric definitions. This shows
   whether metric definitions help beyond a data dictionary.
2. The same agent with the data dictionary and the semantic model's metric definitions as text
   in its prompt. This shows whether a compiled view helps more than a detailed prompt.

**Business.** A demo cannot measure these. A pilot would track:

- Time from question to answer.
- Number of reports restated because of inconsistent figures.
- Analyst time spent on ad hoc questions and on reconciling figures.

## 5. Data

**Source.** A synthetic bank built by `shared/generator.py` from fixed settings and a fixed seed,
so every build gives the same data. No real bank data is used. Client-level payment data is
confidential, and synthetic data lets us know the correct answer to every question.

**What it represents.** A transaction bank with 500 clients, 2,000 client accounts and 50,000
payments from 1 January 2025 to 30 June 2026. The sizes are set in
`shared/configs/generator.yaml`. The tables this project relies on are:

| Table | Used for |
|---|---|
| `clients` | Client name, client type (`segment`), country and sector (`industry`) |
| `accounts` | Linking payments to clients |
| `payments` | Payment count, payment value, dates, currencies and status |
| `fees` | The fee charged on each payment, in the currency of the account |
| `fx_rates` | Daily mid rates, used to convert to USD and to work out FX margin |

**Reference date.** The demo treats 1 July 2026 as today, so "last quarter" always means April to
June 2026. Without a fixed date, the correct answers would change with the day the evaluation is
run.

**Known limitations**

- The amounts, fees and FX margins come from chosen settings, not from a real bank. The figures
  show that the method works. They say nothing about actual revenue.
- The tables are clean and clearly named. A real warehouse has duplicate tables, unclear column
  names and outdated copies. The results are a starting point, and the baselines may do better
  here than they would on real data.
- There are no bank holidays, and income comes only from payment fees and FX margin.

## 6. Solution approach

The LLM writes SQL, but only against a view compiled from the semantic model. Joins, exchange
rate lookups and currency conversion are already done inside the view, so the LLM never has to
work them out. In this demo the view is compiled for DuckDB by our own code. In production, a
converter layer would turn the same model into the data platform's own semantic or metric views,
such as Snowflake semantic views or Databricks metric views.

```
Knowledge cards (YAML)          Shared tables file (YAML)
one per metric                  tables, joins, USD conversion, breakdowns
            \                        /
             +------- script --------+
                         |
          semantic model (generated, Apache Ossie YAML)
               |                         |
     compiled view in DuckDB      context for the LLM
               |                         |
               |         question ---> one LLM call ---> clarifying question or refusal
               |                         |
               +<--------- SQL ----------+
               |
      figure + definition and version + filters and dates + SQL + data date
```

| File | Holds | Looked after by |
|---|---|---|
| Knowledge card, one per metric | Plain-language meaning, synonyms, when to ask for clarification, formula, one verified query on the original tables, owner, version and approval status | Domain owner, with the data team for the formula |
| Shared tables file | Tables, joins, USD conversion and breakdowns that every metric uses | Data team |
| Semantic model | Everything from the two files above, with no platform detail | Nobody edits it: a script generates it |
| DuckDB view target | The view's name, the table its rows come from, and one verified query per metric on the view | Data team |

The semantic model is the only source of definitions the LLM sees. It names no view, so the same
model can be read by an LLM as it is (version 2), compiled to the DuckDB view (version 3), or
converted to another platform. The script that builds it does not use an LLM, so the same files
always give the same model and view. Each fact is written in one file only.

**Key design choices**

| Choice | Reason | Cost |
|---|---|---|
| The LLM writes SQL against a compiled view | It can combine filters and breakdowns freely, while the calculations that cause most harm when wrong are fixed in the view | It can still choose the wrong metric, filter or period |
| The semantic model follows the Apache Ossie 0.1.1 format | It is an open standard, so other platforms can read the same definitions | We support only the parts of the standard this project needs |
| One LLM call per question, plus a clarifying question when needed | Fewer steps mean fewer places to go wrong | No automatic retry on a hard question |
| DuckDB calculates every figure and code places it in the answer | The LLM never computes or retypes a number | Answers read less naturally |

In production, a converter layer would build the views on the semantic layer of the data platform
in use, not on the code in this project.

## 7. Evaluation plan

**What is compared.** Three versions of the same agent, with the same model, instructions and
question set. Only the context changes:

1. Data dictionary: the tables and what their columns mean, no metrics.
2. Semantic model as text: the data dictionary plus the metric definitions from the semantic model.
3. Compiled view: the same metric definitions and the columns of a view compiled from the model,
   without the tables.

The text in version 2 is produced by code from the same generated semantic model as version 3,
so it states the same formulas, joins and conversions. Otherwise version 3 could win because it
was given more information, not because of how the information is provided. Version 2 also gets
each metric's verified query from the model, which is on the original tables: the signed golden
query for that metric's total last quarter. Those five questions are tuning questions, so no reported
answer is in any context. Version 1 gets a data dictionary: the names and types of the columns
of the five tables the metrics use, and everything in the shared tables file (what each column
means, keys, calculated columns, the USD rate query and the joins). It gets no metric definitions,
so version 2 is exactly version 1 plus the metric definitions. All three versions get the same
instructions.

**Golden queries.** Every answerable question has a golden SQL query with a known output. The
queries run on the original tables, not on the compiled view, so a mistake in the view shows up as
a wrong answer instead of being marked correct. They are drafted with an LLM, and each one is
checked by Vinayak before it is used.

**Question set.** 60 questions, split before any run:

| Type | Expected behaviour | Tuning | Reported |
|---|---|---|---|
| Answerable, each worded three ways | Output matches the golden query | 14 | 26 |
| Unclear | Asks a clarifying question | 3 | 7 |
| Cannot be answered from the data | Refuses and says why | 3 | 7 |
| **Total** | | **20** | **40** |

The 20 tuning questions are used only to check that the evaluation runs end to end. No version is
tuned: the knowledge cards, instructions and context of all three versions stay as they are, so
no version is favoured by the effort spent on it. Results are reported on the other 40. Some
wordings use synonyms that are not in the knowledge cards, so the test is not only a lookup.

**Scoring.** Code does all the scoring. Every wording is asked once.

- *Accuracy:* share of answers to answerable questions where the output matches the golden output
  in full. Row order, column names and extra columns are ignored; figures match within 0.01.
- *Consistency:* share of answerable questions where the three wordings give the same output.
- *Confident wrong figures:* number of answers that give a wrong figure, or give any figure for a
  question that is unclear or cannot be answered.
- *Unclear and unanswerable questions:* share handled with a clarifying question, a refusal or a
  reason for not answering, reported separately.

The reported set is small, so results are given as counts, such as 25 of 26.

**If versions 2 and 3 score the same,** the conclusion is that clear definitions drive accuracy,
and that a compiled view does not add to it on this data. The case for the view would then
rest on two other points: they hold the full recipe for a metric in a form that code can run and
check, and the Ossie format lets other platforms read the same definitions.

## 8. Risks and controls

**Controlled in the demo**

| Risk | Control | What it does not cover |
|---|---|---|
| A confident wrong figure reaches a leadership report | Every answer shows the definition, filters, dates and SQL. The evaluation counts every confident wrong figure. | The user still has to read them |
| A wrong definition makes every answer wrong in the same way, on every platform | Each metric has a named owner who approves it. Golden queries on the original tables catch a view that does not match its definition. | Golden queries follow the same definition, so only the owner can catch a definition that is itself wrong |
| A definition changes and past figures no longer match | Each knowledge card has a version number, shown with the answer | Past answers are not recalculated |

**Not controlled in the demo**

| Risk | Why this is acceptable here | Needed in production |
|---|---|---|
| The LLM runs harmful SQL or reads tables it should not | The database is synthetic and can be rebuilt with one command | Read-only access, limited to the semantic views |
| A model update changes the answers | The model is the same for the whole evaluation | Rerun the evaluation before changing the model |
| Client data is sent to an LLM provider | The clients are fictional | Rules on what may be sent, including client names in questions |

## 9. Demo vs production

The demo shows the method on a small, clean and synthetic data set. The table lists what a
production version would need instead. Risks that are already in section 8 are not repeated.

| Area | Demo | Production |
|---|---|---|
| Data | A synthetic bank in DuckDB, with clean tables and clear column names | The bank's warehouse, with duplicate and outdated tables that the semantic layer has to choose between |
| Semantic layer | Knowledge cards and a shared tables file in YAML, turned into one DuckDB view by a script | The semantic layer of the data platform in use. The Ossie model is the exchange format, so other tools read the same definitions |
| Metrics | Five metrics, all with one value per payment, in one view | Many metrics per subject, including balances and other metrics that are not per payment. A search step picks the few metrics a question needs |
| Approval of definitions | Each card names an owner and has a status, but approval happens outside the tool | An approval workflow. Only approved metrics are served, and a change to a definition creates a new version |
| Access to data | The SQL check allows one statement that reads only the tables of its version, on a read-only copy | A database role that can read only the semantic views, with the user's permissions applied to every query |
| Model | One model, fixed for the whole evaluation | A pinned model version. The evaluation is rerun before any model change |
| Evaluation | 60 questions written for the demo, each wording asked once | Questions taken from what users actually ask, each asked several times, rerun on every change to a card, the view or the instructions |
| Answers | Text in a terminal, and a log file | An interface that shows the definition, version, SQL and data date with every figure, and records when a user flags an answer as wrong |
| Questions the tool cannot answer | A clarifying question or a refusal | The same, plus a hand-off to an analyst with the question and what the tool tried |
