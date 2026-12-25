"""Local MLflow: runs in a SQLite file and artifacts in a folder, both under mlruns_dir.

Browse them with `uv run task p1-mlflow-ui`. Nothing leaves this machine.
"""

from __future__ import annotations

from pathlib import Path

import mlflow

EXPERIMENT = "p1_credit_ml"


def start_tracking(mlruns_dir: Path) -> None:
    """Point MLflow at the local store and select the p1 experiment, creating it if needed."""
    mlruns_dir.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{(mlruns_dir / 'mlflow.db').resolve().as_posix()}")
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        artifacts = (mlruns_dir / "artifacts").resolve().as_uri()
        mlflow.create_experiment(EXPERIMENT, artifact_location=artifacts)
    mlflow.set_experiment(EXPERIMENT)
