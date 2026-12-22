"""Answers one question: one LLM call, then code checks and runs the SQL."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
from pydantic_ai import Agent, UnexpectedModelBehavior
from pydantic_ai.models import Model

from p3_context_eval.agent.answer import run_query
from p3_context_eval.agent.context import AgentContext
from p3_context_eval.agent.schemas import (
    ClarifyingQuestion,
    CouldNotAnswer,
    CouldNotAnswerError,
    Query,
    Refusal,
    Result,
)
from p3_context_eval.agent.sql_check import check_query
from p3_context_eval.semantic.schemas import SemanticModel
from shared.llm import token_usage

INSTRUCTIONS_FILE = Path(__file__).with_name("instructions.md")


def load_instructions() -> str:
    text = INSTRUCTIONS_FILE.read_text(encoding="utf-8")
    if "TODO" in text:
        raise ValueError(f"{INSTRUCTIONS_FILE.name} still contains TODO")
    return text


def ask(
    question: str,
    *,
    model: SemanticModel,
    connection: duckdb.DuckDBPyConnection,
    llm: Model,
    instructions: str,
    today: date,
    context: AgentContext,
) -> Result:
    """Answer the question, ask a clarifying question, refuse, or say why it could not answer.

    ``context`` is what the LLM knows about the data, and so which version is being run.
    """
    # 1. One LLM call. retries=0 means a reply that fits none of the three shapes is not retried.
    agent = Agent(
        llm,
        output_type=[Query, ClarifyingQuestion, Refusal],
        instructions=[instructions, context.text, f"Today is {today.isoformat()}."],
        retries=0,
    )
    try:
        run = agent.run_sync(question)
    except UnexpectedModelBehavior as error:
        reason = f"The LLM's reply could not be read: {error}"
        return Result(question=question, outcome=CouldNotAnswer(reason=reason), usage=None)

    # 2. A clarifying question or a refusal is already the outcome.
    reply = run.output
    usage = token_usage(run)
    if not isinstance(reply, Query):
        return Result(question=question, outcome=reply, usage=usage)

    # 3. Check the SQL before it runs. Either step can raise CouldNotAnswerError.
    try:
        check_query(reply, model, context.version)
        answer = run_query(reply, model, connection)
    except CouldNotAnswerError as error:
        outcome = CouldNotAnswer(reason=str(error), sql=reply.sql)
        return Result(question=question, outcome=outcome, usage=usage)
    return Result(question=question, outcome=answer, usage=usage)
