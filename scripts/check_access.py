"""Check access to the configured LLM, AWS, Bedrock, SageMaker and S3, without failing hard.

Every check catches its own errors and reports them, so one problem never hides the state
of the others. Creates nothing in AWS; the only billed calls are three tiny LLM requests.

    uv run task check            # always exits 0
    uv run task check --strict   # exits 1 unless every check passes

The first row calls whichever provider LLM_PROVIDER selects. The Bedrock rows always test
LLM_MODEL on Bedrock, once through each factory in shared/llm.py.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from pydantic import ValidationError
from pydantic_ai import Agent

from shared.aws import boto3_session
from shared.config import LLMProvider, Settings, load_settings
from shared.llm import (
    TokenUsage,
    get_langchain_chat_model,
    get_pydantic_ai_model,
    resolve_model,
    supports_temperature,
    token_usage,
)

PROMPT = "Reply with one short sentence confirming you are reachable."
LLM_TIMEOUT_S = 60.0
LLM_MAX_TOKENS = 1024
BOTO_CONFIG = Config(
    connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 2, "mode": "standard"}
)
DETAIL_WIDTH = 160
NEEDS_IDENTITY = "needs a working AWS identity (see the STS row)"


class Status(StrEnum):
    OK = "OK"
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass(frozen=True)
class Result:
    check: str
    status: Status
    detail: str


def describe_error(exc: Exception) -> str:
    """One readable line for any error a check can raise."""
    match exc:
        case ClientError():
            error = exc.response.get("Error", {})
            text = f"{error.get('Code', 'ClientError')}: {error.get('Message', '')}"
        case ValidationError():
            fields = ", ".join(str(e["loc"][0]).upper() for e in exc.errors() if e["loc"])
            text = f"invalid settings: {fields}"  # never echo values, one may be a key
        case _:
            text = f"{type(exc).__name__}: {exc}"
    return " ".join(text.split())


def run_check(name: str, check: Callable[[], str]) -> Result:
    try:
        return Result(name, Status.OK, check())
    except Exception as exc:  # a diagnostic must report every failure, never crash
        return Result(name, Status.FAIL, describe_error(exc))


def check_identity(session: boto3.Session) -> str:
    if session.region_name is None:
        raise ValueError("no region: set AWS_REGION, or a region in the AWS profile")
    identity = session.client("sts", config=BOTO_CONFIG).get_caller_identity()
    role = identity["Arn"].split(":")[-1]
    return f"account {identity['Account']}, {role.split('/')[0]}/{role.split('/')[1]}, " + (
        f"profile {session.profile_name}, region {session.region_name}"
    )


def _describe_call(settings: Settings, started: float, usage: TokenUsage, reply: str) -> str:
    supported = supports_temperature(*resolve_model(settings))
    temperature = "temperature 0" if supported else "no temperature (model rejects it)"
    return (
        f"{time.perf_counter() - started:.1f}s, {temperature}, "
        f"{usage.input_tokens} in / {usage.output_tokens} out, reply: {reply!r}"
    )


def check_langchain(settings: Settings) -> str:
    started = time.perf_counter()
    message = get_langchain_chat_model(settings, timeout_s=LLM_TIMEOUT_S).invoke(PROMPT)
    return _describe_call(settings, started, token_usage(message), message.text)


def check_pydantic_ai(settings: Settings) -> str:
    started = time.perf_counter()
    run = Agent(get_pydantic_ai_model(settings, timeout_s=LLM_TIMEOUT_S)).run_sync(PROMPT)
    return _describe_call(settings, started, token_usage(run), run.output)


def check_sagemaker(session: boto3.Session) -> str:
    client = session.client("sagemaker", config=BOTO_CONFIG)
    jobs = client.list_training_jobs(MaxResults=1)["TrainingJobSummaries"]
    if not jobs:
        return "list-training-jobs works; no jobs yet"
    return f"latest job {jobs[0]['TrainingJobName']} ({jobs[0]['TrainingJobStatus']})"


def check_s3(session: boto3.Session, bucket: str | None) -> str:
    if bucket is None:
        raise ValueError("S3_BUCKET is not set")
    client = session.client("s3", config=BOTO_CONFIG)
    client.list_objects_v2(Bucket=bucket, MaxKeys=1)
    return f"{bucket} can be listed (read only; writing is not tested)"


def run_checks(settings: Settings) -> list[Result]:
    bedrock = settings.model_copy(
        update={"llm_provider": LLMProvider.BEDROCK, "llm_max_tokens": LLM_MAX_TOKENS}
    )
    try:
        session = boto3_session(settings)
    except Exception as exc:  # for example, AWS_PROFILE names a profile that does not exist
        identity = Result("AWS identity (STS)", Status.FAIL, describe_error(exc))
        session = None
    else:
        identity = run_check("AWS identity (STS)", lambda: check_identity(session))

    # The configured provider needs AWS only when it is Bedrock.
    configured = settings.model_copy(update={"llm_max_tokens": LLM_MAX_TOKENS})
    llm_name = f"LLM ({settings.llm_provider or 'provider not set'})"
    if settings.llm_provider is LLMProvider.BEDROCK and identity.status is Status.FAIL:
        llm = Result(llm_name, Status.SKIP, NEEDS_IDENTITY)
    else:
        llm = run_check(llm_name, lambda: check_langchain(configured))

    dependent: dict[str, Callable[[], str]] = {
        "Bedrock via LangChain": lambda: check_langchain(bedrock),
        "Bedrock via Pydantic AI": lambda: check_pydantic_ai(bedrock),
        "SageMaker": lambda: check_sagemaker(session),
        "S3 bucket": lambda: check_s3(session, settings.s3_bucket),
    }
    if identity.status is Status.FAIL:
        return [llm, identity, *(Result(name, Status.SKIP, NEEDS_IDENTITY) for name in dependent)]
    return [llm, identity, *(run_check(name, check) for name, check in dependent.items())]


def print_table(results: list[Result]) -> None:
    width = max(len(r.check) for r in results)
    print(f"{'Check':<{width}}  Status  Detail")
    print(f"{'-' * width}  ------  {'-' * 40}")
    for r in results:
        detail = r.detail if len(r.detail) <= DETAIL_WIDTH else r.detail[: DETAIL_WIDTH - 3] + "..."
        print(f"{r.check:<{width}}  {r.status:<6}  {detail}")
    counts = {s: sum(r.status is s for r in results) for s in Status}
    print("\n" + ", ".join(f"{n} {s}" for s, n in counts.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check LLM, AWS, Bedrock, SageMaker and S3 access."
    )
    parser.add_argument("--strict", action="store_true", help="exit 1 unless every check passes")
    args = parser.parse_args(argv)

    # Keep Pydantic AI's start-up banner and its daily version lookup out of the table.
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
    try:
        results = run_checks(load_settings())
    except ValidationError as exc:
        results = [Result("Settings", Status.FAIL, describe_error(exc))]
    print_table(results)
    passed = all(r.status is Status.OK for r in results)
    return 1 if args.strict and not passed else 0


if __name__ == "__main__":
    sys.exit(main())
