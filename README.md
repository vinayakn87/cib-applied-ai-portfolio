# CIB applied AI portfolio

Three demos for a corporate and investment banking applied AI role. Each project leads with
a business problem and an evaluation result. All data is public (SBA FOIA) or synthetic;
no real bank data is used anywhere.

## Projects

### p1_credit_ml: SME loan default model
*Placeholder. Problem, headline result and how to run will be added when the project is built.*

Core ML on public SBA 7(a) loan data.

### p2_payments_agent: payment exception resolution agent
*Placeholder. Problem, headline result and how to run will be added when the project is built.*

Agentic workflow on synthetic transaction-banking data from `shared/generator`.

### p3_context_eval: Semantic models as context for LLMs that query data
LLMs that query data return confident wrong figures when they lack context. This project gives the
LLM a governed semantic model as context, shown on finance questions about fees, FX margin and
revenue on a synthetic transaction bank. The same agent was run with three kinds of context on 40
held-out questions. With a data dictionary it got 13 of 78 answers right and gave 48 confident
wrong figures in 92 answers. With the semantic model's metric definitions, as text or as a view
compiled from the model, it gave at most one and got 74 or 75 of 78 right. The compiled view did not
add accuracy over the text, but halved the tokens per question and made each query checkable by
code. [Details](p3_context_eval/README.md).

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12. On Windows run from PowerShell.

```powershell
uv run task setup      # install all workspace packages and the pre-commit hooks
copy .env.example .env # then fill in the values described there
uv run task check      # LLM, AWS, Bedrock, SageMaker and S3 status table
uv run task lint
uv run task test
```

`uv run task --list` shows every task.

## Repository layout

```
shared/            settings and YAML config, AWS session, LLM factories, synthetic data generator
p1_credit_ml/      added when the project starts
p2_payments_agent/ added when the project starts
p3_context_eval/   semantic layer project; packages/evalkit is its own workspace member
```

LLM calls go only through `shared/llm.py`, which returns the configured model for LangChain
or Pydantic AI. `LLM_PROVIDER` switches between Amazon Bedrock and the Claude API; model IDs
are set by environment variables and never appear in code.
