"""Count the scores per group and write scores.json and report.md. Counts, never percentages."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, Field

from evalkit.cases import CaseScore, Outcome

STYLE = "style"  # a key that counts answers by how the prompt was worded


class Counts(BaseModel):
    answers: int = 0
    correct: int = 0
    wrong_figure: int = 0
    no_figure: int = 0
    kinds: dict[str, int] = Field(default_factory=dict)  # replies without a figure, by kind
    cases: int = 0  # cases asked more than one way
    consistent: int = 0
    consistent_and_correct: int = 0


def count(scores: Sequence[CaseScore], key: str | None = None) -> dict[str, Counts]:
    """Counts per value of one group label, per wording style with key="style", or overall."""
    rows: dict[str, Counts] = {}
    for case in scores:
        case_label = case.groups.get(key, "-") if key else "all"
        for answer in case.answers:
            row = rows.setdefault(answer.style if key == STYLE else case_label, Counts())
            row.answers += 1
            match answer.outcome:
                case Outcome.CORRECT:
                    row.correct += 1
                case Outcome.WRONG_FIGURE:
                    row.wrong_figure += 1
                case Outcome.NO_FIGURE:
                    row.no_figure += 1
            if answer.kind:
                row.kinds[answer.kind] = row.kinds.get(answer.kind, 0) + 1
        if key != STYLE and len(case.answers) > 1:
            row = rows.setdefault(case_label, Counts())
            row.cases += 1
            row.consistent += case.consistent
            row.consistent_and_correct += case.consistent_and_correct
    return dict(sorted(rows.items()))


def to_markdown(scores: Sequence[CaseScore], title: str, keys: Sequence[str]) -> str:
    lines = [f"# {title}", ""]
    for key in [None, *keys]:
        lines += [
            f"## {'Overall' if key is None else f'By {key}'}",
            "",
            "| Group | Answers | Correct | Wrong figure | No figure | Replies without a figure "
            "| Consistent | Consistent and correct |",
            "|---|---:|---:|---:|---:|---|---:|---:|",
        ]
        for label, row in count(scores, key).items():
            kinds = ", ".join(f"{kind} {n}" for kind, n in sorted(row.kinds.items())) or "-"
            consistent = f"{row.consistent} of {row.cases}" if row.cases else "-"
            both = f"{row.consistent_and_correct} of {row.cases}" if row.cases else "-"
            lines.append(
                f"| {label} | {row.answers} | {row.correct} | {row.wrong_figure} "
                f"| {row.no_figure} | {kinds} | {consistent} | {both} |"
            )
        lines.append("")
    return "\n".join(lines)


def write_report(
    scores: Sequence[CaseScore], folder: Path, title: str, keys: Sequence[str]
) -> None:
    """Write scores.json (every answer with its outcome) and report.md (the counts)."""
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "title": title,
        "overall": count(scores)["all"].model_dump() if scores else None,
        "cases": [score.model_dump(mode="json") for score in scores],
    }
    text = json.dumps(data, indent=2, ensure_ascii=False, default=str)
    (folder / "scores.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    report = to_markdown(scores, title, keys)
    (folder / "report.md").write_text(report, encoding="utf-8", newline="\n")
