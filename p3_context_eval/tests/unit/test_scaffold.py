"""Placeholder: replace with real tests as modules are added."""

import importlib

import pytest


@pytest.mark.parametrize("name", ["semantic", "agent"])
def test_subpackage_is_importable(name):
    importlib.import_module(f"p3_context_eval.{name}")
