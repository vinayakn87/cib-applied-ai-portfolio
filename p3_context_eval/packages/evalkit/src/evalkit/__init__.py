"""Reusable evaluation kit. Independent of every project in this repo.

A ``Case`` is one question with its expected result and one ``Answer`` per wording.
``score_case`` scores it; ``write_report`` counts the scores and writes the report.
"""

from evalkit.cases import Answer, Case, CaseScore, Outcome
from evalkit.compare import tables_match
from evalkit.report import count, write_report
from evalkit.score import score_case

__all__ = [
    "Answer",
    "Case",
    "CaseScore",
    "Outcome",
    "count",
    "score_case",
    "tables_match",
    "write_report",
]
