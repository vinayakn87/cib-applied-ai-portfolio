"""Assign each question to tuning or reported, once, and write it into the question file.

Run with `uv run task p3-split`. Questions are grouped: answerable by first metric, the others
by type. In each group, questions the LLM has already seen come first and the rest follow in a
random order from the seed; the first N, as set in configs/base.yaml, are tuning.

If the file already has the split, this checks it still matches the seed and changes nothing.
"""

from __future__ import annotations

import random
import re
import sys
from collections import Counter
from collections.abc import Mapping

from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.evaluation.questions import EvalQuestion, QuestionSet, Split, load_questions
from shared.config import load_typed_config


def group_of(question: EvalQuestion) -> str:
    return question.metrics[0] if question.metrics else question.type.value


def assign_split(questions: QuestionSet, tuning: Mapping[str, int], seed: int) -> dict[str, Split]:
    """Return the split for every question id. The same seed always gives the same split."""
    rng = random.Random(seed)
    groups: dict[str, list[EvalQuestion]] = {}
    for question in questions.questions:
        groups.setdefault(group_of(question), []).append(question)
    if groups.keys() != tuning.keys():
        raise ValueError(f"tuning counts are for {sorted(tuning)}, groups are {sorted(groups)}")

    splits: dict[str, Split] = {}
    for name in sorted(groups):
        if sum(q.in_context for q in groups[name]) > tuning[name]:
            raise ValueError(f"{name}: more in_context questions than tuning places")
        ordered = sorted(groups[name], key=lambda q: (not q.in_context, rng.random()))
        for rank, question in enumerate(ordered):
            splits[question.id] = Split.TUNING if rank < tuning[name] else Split.REPORTED
    return splits


def main() -> None:
    config = load_typed_config(P3Config, DEFAULT_CONFIG)
    path = config.questions_file
    questions = load_questions(path)
    splits = assign_split(questions, config.split.tuning, config.split.seed)
    current = {q.id: q.split for q in questions.questions}

    if current == splits:
        print(f"{path} already has the split for seed {config.split.seed}. Nothing changed.")
        return
    if any(current.values()):
        sys.exit(f"{path} has a split that does not match seed {config.split.seed}.")

    # Insert the split as text after each `type:` line, so comments in the file stay.
    text = path.read_text(encoding="utf-8")
    for question_id, split in splits.items():
        pattern = rf"(^  - id: {re.escape(question_id)}\n    type: \w+\n)"
        text, found = re.subn(pattern, rf"\g<1>    split: {split}\n", text, flags=re.MULTILINE)
        if found != 1:
            sys.exit(f"{question_id}: expected one '- id' line followed by 'type'")
    path.write_bytes(text.encode("utf-8"))

    counts = Counter((group_of(q), splits[q.id]) for q in questions.questions)
    print(f"Split written to {path} (seed {config.split.seed}). Group: tuning / reported")
    for name in sorted(config.split.tuning):
        print(f"  {name:<15}{counts[(name, Split.TUNING)]:>3} /{counts[(name, Split.REPORTED)]:>3}")


if __name__ == "__main__":
    main()
