"""Build the portable semantic model, compile it to the DuckDB view, and check both agree.

Each metric's verified query runs twice: the model's on the source tables, with no view in the
database, and the view target's on the view. The two figures must match.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import build_model, load_cards, load_tables, to_yaml
from p3_context_eval.semantic.views import load_view_target, view_sql
from shared.config import load_typed_config

TOLERANCE = 0.01  # the model's verified queries round to cents


def figure(value: float, unit: str | None) -> str:
    return f"{value:,.2f} {unit}" if unit else f"{value:,}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    config = load_typed_config(P3Config, parser.parse_args().config)
    paths = config.semantic_layer

    model = build_model(load_cards(paths.cards_dir), load_tables(paths.tables_file))
    target = load_view_target(paths.view_target)
    view = view_sql(model, target)
    paths.generated_dir.mkdir(parents=True, exist_ok=True)
    for name, text in (("semantic_model.yaml", to_yaml(model)), ("view.sql", view.strip() + "\n")):
        (paths.generated_dir / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {(paths.generated_dir / name).as_posix()}")

    tables_only = connect(config.bank_db)
    with_view = connect(config.bank_db, view)
    columns = [row[0] for row in with_view.execute(f"DESCRIBE {target.view}").fetchall()]
    print(f"\n{target.view}: {', '.join(columns)}\n")

    mismatches = []
    for metric in model.model.metrics:
        (on_tables,) = tables_only.execute(metric.ai_context.verified_query).fetchone()
        (on_view,) = with_view.execute(target.verified_queries[metric.name]).fetchone()
        details = metric.attributes
        print(
            f"{metric.name} (card version {details['version']}, {details['status']}): "
            f"{figure(on_tables, details['unit'])} on the source tables, "
            f"{figure(on_view, details['unit'])} on the view"
        )
        if abs(float(on_tables) - float(on_view)) > TOLERANCE:
            mismatches.append(metric.name)
    if mismatches:
        sys.exit(f"\nThe view does not match the source tables for: {', '.join(mismatches)}")


if __name__ == "__main__":
    main()
