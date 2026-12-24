"""Runs the demo for a screen recording: build, the same question with v1 and v3, a refusal.

Each scene prints a title and the command, then runs it, so the recording needs no typing. Use
--pause to give the viewer time to read between scenes.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCRIPTS = PROJECT / "scripts"
COMPARISON = PROJECT / "results" / "reported_comparison.md"

QUESTION = "What were our fees by sector in Q2 2026?"
REFUSED = "Why did our FX margin fall in Q2 2026?"

BOLD, CYAN, GREY, RESET = "\033[1m", "\033[36m", "\033[90m", "\033[0m"


@dataclass(frozen=True)
class Scene:
    title: str
    point: str
    command: str  # what the viewer sees
    argv: list[str]  # what runs
    after: str = ""  # shown once the answer is on screen


SCENES = [
    Scene(
        "1. Build the semantic layer (code, no LLM)",
        "Cards become a portable semantic model, compiled to a DuckDB view; figures checked.",
        "uv run task p3-build",
        [str(SCRIPTS / "build_semantic_layer.py")],
    ),
    Scene(
        "2. v1: the LLM gets a data dictionary, no metric definitions",
        "The SQL runs and the table looks right.",
        f'uv run task p3-ask "{QUESTION}" --version v1',
        [str(SCRIPTS / "ask.py"), QUESTION, "--version", "v1"],
        "No definition behind the figure, and the SQL adds up fees in different currencies.",
    ),
    Scene(
        "3. v3: the same question, with the compiled view",
        "Fees in USD, with the definition, version, SQL and data date behind the figure.",
        f'uv run task p3-ask "{QUESTION}" --version v3',
        [str(SCRIPTS / "ask.py"), QUESTION, "--version", "v3"],
        "The view converts every fee to USD, so each figure differs from v1's.",
    ),
    Scene(
        "4. v3: a question the data cannot answer",
        "It refuses instead of guessing.",
        f'uv run task p3-ask "{REFUSED}" --version v3',
        [str(SCRIPTS / "ask.py"), REFUSED, "--version", "v3"],
    ),
]


def type_out(text: str, delay: float) -> None:
    """Print a command one character at a time, as if typed."""
    for character in text:
        print(character, end="", flush=True)
        time.sleep(delay)
    print(flush=True)


def run_scene(scene: Scene, pause: float, typing: float) -> None:
    print(f"\n{BOLD}{CYAN}{scene.title}{RESET}", flush=True)
    print(f"{GREY}{scene.point}{RESET}\n", flush=True)
    time.sleep(pause / 2)
    print(f"{BOLD}> {RESET}", end="", flush=True)
    type_out(scene.command, typing)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    subprocess.run([sys.executable, *scene.argv], check=True, env=env)
    if scene.after:
        print(f"\n{BOLD}{scene.after}{RESET}", flush=True)
    time.sleep(pause)


# Rows of the comparison file to show, and the short name to show them under.
HEADLINE = {
    "| Accuracy:": "Right answers (of 78)",
    "| Confident wrong figures": "Confident wrong figures (of 92)",
}


def headline() -> None:
    """The reported result, read from the comparison file and shown as a compact table."""
    print(f"\n{BOLD}{CYAN}5. Result on 40 held-out questions{RESET}\n")
    print(f"{'':34}" + "".join(f"{name:>15}" for name in ("v1", "v2", "v3")))
    for line in COMPARISON.read_text(encoding="utf-8").splitlines():
        name = next((short for start, short in HEADLINE.items() if line.startswith(start)), None)
        if name:
            cells = [cell.strip().split(" of ")[0] for cell in line.strip("|").split("|")[1:]]
            print(f"{name:34}" + "".join(f"{cell:>15}" for cell in cells))
        if line.startswith("## Accuracy by metric"):
            break
    names = ("dictionary", "model as text", "compiled view")
    print(f"{'':34}{GREY}" + "".join(f"{name:>15}" for name in names) + RESET, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pause", type=float, default=3.0, help="seconds to wait after a scene")
    parser.add_argument("--typing", type=float, default=0.02, help="seconds per typed character")
    parser.add_argument("--skip-build", action="store_true", help="leave out scene 1")
    args = parser.parse_args()

    print("\033[2J\033[H", end="")  # clear the screen
    print(f"{BOLD}Semantic models as context for LLMs that query data{RESET}")
    for scene in SCENES[1:] if args.skip_build else SCENES:
        run_scene(scene, args.pause, args.typing)
    headline()


if __name__ == "__main__":
    main()
