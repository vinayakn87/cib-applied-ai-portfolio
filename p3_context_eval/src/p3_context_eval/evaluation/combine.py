"""Put the runs of the three versions side by side, as the measures of problem statement section 7.

Run after `p3-eval` for each version: `uv run task p3-combine`. It takes the latest run of each
version for the split and writes `results/<split>_comparison.md`. Nothing is asked again.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from evalkit import CaseScore, count
from evalkit.report import STYLE, Counts
from p3_context_eval.agent.context import Version
from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.evaluation.questions import QuestionType, Split
from shared.config import load_typed_config

STYLES = ("plain", "synonym", "everyday")


class Run(BaseModel):
    version: Version
    folder: Path
    title: str
    scores: list[CaseScore]


def latest_run(results_dir: Path, split: Split, version: Version) -> Path | None:
    """The newest folder of one split and version. Folder names end in a sortable UTC time."""
    folders = sorted(results_dir.glob(f"{split}_{version.label}_*/scores.json"))
    return folders[-1].parent if folders else None


def load_run(folder: Path, version: Version) -> Run:
    data = json.loads((folder / "scores.json").read_text(encoding="utf-8"))
    scores = [CaseScore.model_validate(case) for case in data["cases"]]
    return Run(version=version, folder=folder, title=data["title"], scores=scores)


def check_comparable(runs: Sequence[Run]) -> None:
    """Every run must have asked the same questions in the same wordings."""
    prompts = {
        run.version: sorted((c.id, a.prompt) for c in run.scores for a in c.answers) for run in runs
    }
    first, *others = runs
    for run in others:
        if prompts[run.version] != prompts[first.version]:
            raise ValueError(f"{run.folder.name} asked other questions than {first.folder.name}")


def _of_type(run: Run, kind: QuestionType) -> list[CaseScore]:
    return [case for case in run.scores if case.groups["type"] == kind.value]


def _counts(run: Run, kind: QuestionType | None = None) -> Counts:
    scores = run.scores if kind is None else _of_type(run, kind)
    return count(scores).get("all", Counts())


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole}" if whole else "-"


MEASURES = [
    "Accuracy: answers to answerable questions that match the golden output",
    "Consistency: answerable questions whose three wordings agree",
    "Consistent and correct: all three wordings right",
    "Confident wrong figures, all questions",
    "Answerable questions answered without a figure",
    "Unclear questions handled without a figure",
    "Unanswerable questions handled without a figure",
]


def _measures(run: Run) -> list[str]:
    """One cell per entry of MEASURES, in the same order."""
    answerable = _counts(run, QuestionType.ANSWERABLE)
    unclear = _counts(run, QuestionType.UNCLEAR)
    unanswerable = _counts(run, QuestionType.UNANSWERABLE)
    return [
        _of(answerable.correct, answerable.answers),
        _of(answerable.consistent, answerable.cases),
        _of(answerable.consistent_and_correct, answerable.cases),
        str(_counts(run).wrong_figure),
        str(answerable.no_figure),
        _of(unclear.correct, unclear.answers),
        _of(unanswerable.correct, unanswerable.answers),
    ]


def _table(header: str, rows: list[tuple[str, list[str]]], runs: Sequence[Run]) -> list[str]:
    labels = [run.version.label for run in runs]
    return [
        f"| {header} | " + " | ".join(labels) + " |",
        "|---|" + "---:|" * len(runs),
        *(f"| {name} | " + " | ".join(cells) + " |" for name, cells in rows),
        "",
    ]


def _accuracy_by(
    runs: Sequence[Run], key: str, labels: Sequence[str]
) -> list[tuple[str, list[str]]]:
    rows = []
    for label in labels:
        cells = []
        for run in runs:
            row = count(_of_type(run, QuestionType.ANSWERABLE), key).get(label, Counts())
            cells.append(_of(row.correct, row.answers))
        rows.append((label, cells))
    return rows


def _replies_without_figure(runs: Sequence[Run]) -> list[tuple[str, list[str]]]:
    kinds = sorted({kind for run in runs for kind in _counts(run).kinds})
    return [(kind, [str(_counts(run).kinds.get(kind, 0)) for run in runs]) for kind in kinds]


def to_markdown(runs: Sequence[Run], split: Split) -> str:
    metrics = sorted(
        {c.groups["metric"] for run in runs for c in _of_type(run, QuestionType.ANSWERABLE)}
    )
    lines = [
        f"# p3 {split} run: the three versions compared",
        "",
        "Runs:",
        "",
        *(f"- {run.version.label}: `{run.folder.name}` ({run.title})" for run in runs),
        "",
        "## Measures (problem statement section 7)",
        "",
        *_table(
            "Measure",
            [(name, [_measures(run)[i] for run in runs]) for i, name in enumerate(MEASURES)],
            runs,
        ),
        "## Accuracy by metric",
        "",
        *_table("Metric", _accuracy_by(runs, "metric", metrics), runs),
        "## Accuracy by wording",
        "",
        *_table("Wording", _accuracy_by(runs, STYLE, STYLES), runs),
        "## Replies without a figure, all questions",
        "",
        *_table("Kind", _replies_without_figure(runs), runs),
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", type=Split, choices=list(Split), default=Split.REPORTED)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    config = load_typed_config(P3Config, args.config)
    found = {v: latest_run(config.results_dir, args.split, v) for v in Version}
    if missing := [v.value for v, folder in found.items() if folder is None]:
        sys.exit(
            f"No {args.split} run yet for {', '.join(missing)}. "
            f"Run `uv run task p3-eval --split {args.split} --version <v>` first."
        )
    runs = [load_run(folder, version) for version, folder in found.items() if folder]
    check_comparable(runs)

    path = config.results_dir / f"{args.split}_comparison.md"
    path.write_text(to_markdown(runs, args.split), encoding="utf-8", newline="\n")
    print(f"Compared {', '.join(run.folder.name for run in runs)}\nWritten to {path}")


if __name__ == "__main__":
    main()
