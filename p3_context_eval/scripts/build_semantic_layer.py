"""Build the semantic model and view from the knowledge cards, then run each verified query."""

from __future__ import annotations

import argparse
from pathlib import Path

from p3_context_eval.config import DEFAULT_CONFIG, P3Config
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import build_model, load_cards, load_tables, to_yaml
from p3_context_eval.semantic.views import view_sql
from shared.config import load_typed_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    config = load_typed_config(P3Config, parser.parse_args().config)
    paths = config.semantic_layer

    model = build_model(load_cards(paths.cards_dir), load_tables(paths.tables_file))
    view = view_sql(model)
    paths.generated_dir.mkdir(parents=True, exist_ok=True)
    for name, text in (("semantic_model.yaml", to_yaml(model)), ("view.sql", view.strip() + "\n")):
        (paths.generated_dir / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {(paths.generated_dir / name).as_posix()}")

    connection = connect(config.bank_db, view)
    name = model.model.view
    columns = [row[0] for row in connection.execute(f"DESCRIBE {name}").fetchall()]
    print(f"\n{name}: {', '.join(columns)}\n")
    for metric in model.model.metrics:
        (value,) = connection.execute(metric.ai_context.verified_query).fetchone()
        details = metric.attributes
        figure = f"{value:,.2f} {details['unit']}" if details["unit"] else f"{value:,}"
        print(
            f"{metric.name} v{details['version']} ({details['status']}), verified query: {figure}"
        )


if __name__ == "__main__":
    main()
