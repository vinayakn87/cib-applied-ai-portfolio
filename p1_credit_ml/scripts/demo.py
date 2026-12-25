"""Runs the p1 demo for a screen recording, in two parts with the browser in between.

uv run task p1-demo --part 1    the Docker image, then start the scoring API and wait until ready
                                (record the browser at http://127.0.0.1:8000/docs here)
uv run task p1-demo --part 2    score the example applications, show the test-year result, stop

Each scene prints a title and the command, then runs it, so the recording needs no typing. Use
--pause to give the viewer time to read between scenes. Run from the repository root.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCRIPTS = PROJECT / "scripts"
EVALUATION = PROJECT / "results" / "evaluation.md"

IMAGE = "p1-credit-ml"
CONTAINER = "p1-demo"
URL = "http://127.0.0.1:8000"

BOLD, CYAN, GREY, RESET = "\033[1m", "\033[36m", "\033[90m", "\033[0m"

sys.stdout.reconfigure(encoding="utf-8")  # the smoke output has arrows; consoles may be cp1252


def type_out(text: str, delay: float) -> None:
    """Print a command one character at a time, as if typed."""
    for character in text:
        print(character, end="", flush=True)
        time.sleep(delay)
    print(flush=True)


def scene(
    title: str, point: str, command: str, argv: list[str], pause: float, typing: float
) -> None:
    print(f"\n{BOLD}{CYAN}{title}{RESET}", flush=True)
    print(f"{GREY}{point}{RESET}\n", flush=True)
    time.sleep(pause / 2)
    print(f"{BOLD}> {RESET}", end="", flush=True)
    type_out(command, typing)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    subprocess.run(argv, check=True, env=env)


def health() -> dict | None:
    try:
        with urllib.request.urlopen(f"{URL}/health", timeout=2) as response:
            return json.load(response)
    except OSError:
        return None


def part_one(pause: float, typing: float) -> None:
    if health() is not None:
        sys.exit(f"Something already answers on {URL}. Stop it first (docker stop {CONTAINER}).")

    print("\033[2J\033[H", end="")  # clear the screen
    print(f"{BOLD}SBA loan triage scorecard: the scoring API, run locally{RESET}")
    scene(
        "1. The scoring API is one Docker image",
        "Built from the repo with locked package versions; the trained model file is inside.",
        f"docker image ls {IMAGE}",
        ["docker", "image", "ls", IMAGE],
        pause,
        typing,
    )
    time.sleep(pause)

    command = f"docker run -d --rm --name {CONTAINER} -p 8000:8000 {IMAGE}"
    scene(
        "2. Start it: no data files, no cloud account",
        "The container serves the committed model on port 8000.",
        command,
        command.split(),
        pause,
        typing,
    )
    start = time.time()
    print(f"{GREY}waiting for {URL}/health ...{RESET}", flush=True)
    while (status := health()) is None:
        if time.time() - start > 120:
            subprocess.run(["docker", "stop", CONTAINER], check=False)
            sys.exit("The service did not start within 2 minutes; container stopped.")
        time.sleep(1)
    print(f"Ready after {time.time() - start:.0f} seconds: {status}")
    print(f"\n{BOLD}Open {URL}/docs to try it in the browser.{RESET}", flush=True)
    time.sleep(pause)


def result_table() -> None:
    """The test-year result, read from the evaluation report."""
    print(f"\n{BOLD}{CYAN}4. Result on the test year (FY2023, scored once){RESET}\n")
    lines = EVALUATION.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("## Result"))
    print(f"{BOLD}{lines[start].removeprefix('## ')}{RESET}")
    for line in lines[start + 1 :]:
        if line.startswith("| criterion") or line.startswith("|---"):
            continue
        if not line.startswith("|"):
            if line.strip():
                break
            continue
        criterion, result, target, verdict = (cell.strip() for cell in line.strip("|").split("|"))
        print(
            f"  {criterion.split(':')[0]:12} {result:26} target {target:14} {BOLD}{verdict}{RESET}"
        )
    ranking = next(line for line in lines if line.startswith("**Ranking against level.**"))
    print(f"\n{GREY}{ranking.removeprefix('**Ranking against level.** ')}{RESET}", flush=True)


def part_two(pause: float, typing: float) -> None:
    if health() is None:
        sys.exit(f"Nothing answers on {URL}. Run part 1 first: uv run task p1-demo --part 1")

    print("\033[2J\033[H", end="")  # clear the screen
    try:
        scene(
            "3. Score the 5 example applications",
            "Real FY2022 loans from the validation year; the answers match "
            "results/reason_examples.md.",
            "uv run task p1-smoke",
            [sys.executable, str(SCRIPTS / "send_examples.py")],
            pause,
            typing,
        )
        time.sleep(pause)
        result_table()
        time.sleep(pause * 2)
    finally:
        scene(
            "5. Stop the service",
            "The container was started with --rm, so stopping it also removes it.",
            f"docker stop {CONTAINER}",
            ["docker", "stop", CONTAINER],
            pause,
            typing,
        )
        time.sleep(pause / 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", type=int, choices=[1, 2], required=True)
    parser.add_argument("--pause", type=float, default=3.0, help="seconds to wait after a scene")
    parser.add_argument("--typing", type=float, default=0.03, help="seconds per typed character")
    args = parser.parse_args()
    if args.part == 1:
        part_one(args.pause, args.typing)
    else:
        part_two(args.pause, args.typing)


if __name__ == "__main__":
    main()
