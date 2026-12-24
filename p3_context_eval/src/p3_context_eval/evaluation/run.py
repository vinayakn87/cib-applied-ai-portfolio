"""Ask every question of one split, score the replies with evalkit, and write the report.

Run with `uv run task p3-eval --split tuning --version v3`. The version picks the agent's context:
v1 data dictionary, v2 semantic model as text, v3 compiled view.
"""

from __future__ import annotations

import argparse
import functools
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from evalkit import Answer, Case, CaseScore, count, score_case, write_report
from p3_context_eval.agent import schemas as agent
from p3_context_eval.agent.agent import ask, load_instructions
from p3_context_eval.agent.context import Version, build_context
from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.evaluation.golden import GoldenQuery, load_golden
from p3_context_eval.evaluation.questions import EvalQuestion, QuestionType, Split, load_questions
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import load_model
from p3_context_eval.semantic.views import load_view_target, view_sql
from shared.config import load_settings, load_typed_config
from shared.llm import get_pydantic_ai_model, resolve_model

STYLES = ("plain", "synonym", "everyday")  # the order of the three wordings in questions.yaml
REPORT_KEYS = ("type", "metric", "style")


def unsigned(questions: Sequence[EvalQuestion], golden: dict[str, GoldenQuery]) -> list[str]:
    """Golden queries these questions need that nobody has signed yet."""
    return sorted(q.golden for q in questions if q.golden and not golden[q.golden].checked_by)


def to_answer(result: agent.Result, style: str) -> Answer:
    """The agent's result as an evalkit Answer: its rows, or the kind of reply."""
    usage = result.usage.model_dump() if result.usage else None
    reply = result.outcome
    match reply:
        case agent.Answer():
            details = {"title": reply.title, "sql": reply.sql, "usage": usage}
            return Answer(prompt=result.question, style=style, table=reply.rows, details=details)
        case agent.ClarifyingQuestion():
            kind, details = "clarifying_question", {"text": reply.question, "usage": usage}
        case agent.Refusal():
            kind, details = "refusal", {"text": reply.reason, "usage": usage}
        case agent.CouldNotAnswer():
            kind = "could_not_answer"
            details = {"text": reply.reason, "sql": reply.sql, "usage": usage}
    return Answer(prompt=result.question, style=style, kind=kind, details=details)


def run_cases(
    questions: Sequence[EvalQuestion],
    golden_sql: dict[str, str],
    ask_one: Callable[[str], agent.Result],
    connection: duckdb.DuckDBPyConnection,
    version: Version,
) -> list[Case]:
    """Ask every wording of every question. Each golden query runs once per question."""
    cases = []
    for number, question in enumerate(questions, start=1):
        print(f"[{number}/{len(questions)}] {question.id}", flush=True)
        expected = None
        if question.golden:
            expected = connection.execute(golden_sql[question.golden]).fetchall()
        styles = STYLES if question.type is QuestionType.ANSWERABLE else ("single",)
        answers = [
            to_answer(ask_one(wording), style)
            for wording, style in zip(question.wordings, styles, strict=True)
        ]
        groups = {"version": version.label, "type": question.type.value}
        if question.metrics:
            groups["metric"] = question.metrics[0]
        cases.append(Case(id=question.id, groups=groups, expected=expected, answers=answers))
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", type=Split, choices=list(Split), required=True)
    parser.add_argument("--version", type=Version, choices=list(Version), default=Version.V3)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

    config = load_typed_config(P3Config, args.config)
    all_questions = load_questions(config.questions_file).questions
    questions = [q for q in all_questions if q.split is args.split]
    golden = load_golden(config.golden_dir)
    if args.split is Split.REPORTED and (missing := unsigned(questions, golden)):
        sys.exit(f"A reported run needs signed golden queries. Not signed: {missing}")

    model = load_model(config.semantic_layer.generated_dir / "semantic_model.yaml")
    target = load_view_target(config.semantic_layer.view_target)
    connection = connect(config.bank_db, view_sql(model, target))
    context = build_context(args.version, model, connection, target)
    settings = load_settings()
    ask_one = functools.partial(
        ask,
        model=model,
        connection=connection,
        llm=get_pydantic_ai_model(settings),
        instructions=load_instructions(),
        today=config.reference_date,
        context=context,
    )

    golden_sql = {k: g.sql for k, g in golden.items()}
    cases = run_cases(questions, golden_sql, ask_one, connection, args.version)
    scores: list[CaseScore] = [score_case(case) for case in cases]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = config.results_dir / f"{args.split}_{args.version.label}_{stamp}"
    title = f"p3 {args.split} run: {args.version.label}, {resolve_model(settings)[1]}"
    write_report(scores, folder, title=title, keys=REPORT_KEYS)

    overall = count(scores)["all"]
    print(
        f"\n{overall.correct} correct, {overall.wrong_figure} wrong figures, "
        f"{overall.no_figure} without a figure, of {overall.answers} answers. "
        f"Consistent: {overall.consistent} of {overall.cases}.\nReport: {folder / 'report.md'}"
    )


if __name__ == "__main__":
    main()
