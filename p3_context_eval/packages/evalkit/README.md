# evalkit

Scores the answers of a system under test against expected results, and counts them by group.
It does not depend on p3_context_eval or shared (a test enforces this), so other projects such as
p2_payments_agent can use it on their own.

## What it scores

- **A case** is one question, asked one or more ways. It has the expected table, or `None` when
  the right reply has no figure (an unclear or unanswerable question).
- **An answer** is either a table or a kind of reply without a figure, such as
  `clarifying_question` or `refusal`.
- **Each answer** is `correct`, `wrong_figure` or `no_figure`. A figure for a case with no expected
  table is a wrong figure.
- **Each case** is `consistent` when all its answers agree with each other, whether or not they are
  right.

Tables match when they have the same rows in any order. Column names are ignored, extra columns in
the answer are allowed, numbers match within 0.01 and text ignores case and surrounding spaces.

## Use

```python
from pathlib import Path

from evalkit import Answer, Case, score_case, write_report

case = Case(
    id="fees_q2",
    groups={"metric": "fees"},
    expected=[("2026-Q2", 30.5)],
    answers=[
        Answer(prompt="Fees in Q2 2026?", style="plain", table=[(30.5, "2026-Q2")]),
        Answer(prompt="Commissions last quarter?", style="everyday", kind="clarifying_question"),
    ],
)
scores = [score_case(case)]
write_report(scores, Path("results/demo"), title="Demo", keys=["metric", "style"])
```

`write_report` writes `scores.json`, with every answer and its outcome, and `report.md`, with the
counts overall and for each group. Results are counts, such as 25 of 26.
