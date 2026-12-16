"""evalkit is only reusable if it never imports the projects that use it."""

import ast
from pathlib import Path

import evalkit

PROJECT_PACKAGES = {"shared", "p1_credit_ml", "p2_payments_agent", "p3_context_eval"}


def imported_packages(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0]


def test_evalkit_does_not_import_project_packages():
    files = list(Path(evalkit.__file__).parent.rglob("*.py"))

    assert files
    assert not {name for f in files for name in imported_packages(f)} & PROJECT_PACKAGES
