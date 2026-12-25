"""Send the example applications to a running scoring service and print what comes back.

uv run task p1-smoke                       (service on http://127.0.0.1:8000)
uv run task p1-smoke --url http://host:port

Works the same against p1-serve and the Docker container. Exits with an error if the service
is down or any request fails.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(
    encoding="utf-8"
)  # reports use arrows; Windows consoles may default to cp1252

EXAMPLES = Path("p1_credit_ml/examples/applications.json")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", default="http://127.0.0.1:8000")
url = parser.parse_args().url.rstrip("/")

with urllib.request.urlopen(f"{url}/health", timeout=10) as response:
    print(f"GET /health: {json.load(response)}")

for application in json.loads(EXAMPLES.read_text(encoding="utf-8")):
    request = urllib.request.Request(
        f"{url}/score",
        data=json.dumps(application).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    print(
        f"\n{result['application_id']}: PD {result['pd']:.2%}, {result['band']} "
        f"(cut-off {result['cutoff']:.2%}), model v{result['model_version']}"
    )
    for reason in result["reasons"]:
        print(f"  {reason['text']}")
