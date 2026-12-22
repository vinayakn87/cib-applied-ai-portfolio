"""Ask the agent one question. Prints the answer and adds it to the log."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from p3_context_eval.agent.agent import ask, load_instructions
from p3_context_eval.agent.answer import to_text
from p3_context_eval.agent.context import Version, build_context
from p3_context_eval.agent.schemas import Result
from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.evaluation.golden import load_golden, verified_queries
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import load_model
from p3_context_eval.semantic.views import view_sql
from shared.config import load_settings, load_typed_config
from shared.llm import get_pydantic_ai_model, resolve_model


def write_log(path: Path, result: Result, llm_name: str) -> None:
    """Add one line of JSON. The answer holds the SQL and the version of each metric."""
    entry = {
        "asked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "llm": llm_name,
        "outcome_type": type(result.outcome).__name__,
        **result.model_dump(mode="json"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--version", type=Version, choices=list(Version), default=Version.V3)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

    instructions = load_instructions()
    config = load_typed_config(P3Config, args.config)
    model = load_model(config.semantic_layer.generated_dir / "semantic_model.yaml")
    settings = load_settings()
    connection = connect(config.bank_db, view_sql(model))
    verified = verified_queries(load_golden(config.golden_dir), model)

    result = ask(
        args.question,
        model=model,
        connection=connection,
        llm=get_pydantic_ai_model(settings),
        instructions=instructions,
        today=config.reference_date,
        context=build_context(args.version, model, connection, verified),
    )
    print(to_text(result))
    write_log(config.ask_log, result, llm_name=resolve_model(settings)[1])
    if result.usage:
        print(f"\nTokens: {result.usage.input_tokens:,} in, {result.usage.output_tokens:,} out")


if __name__ == "__main__":
    main()
