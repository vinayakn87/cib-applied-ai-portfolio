# Scoring API for p1: one application in, PD, band, cut-off and reasons out.
#
# Build from the repository root (the uv workspace and lock file live there):
#   docker build -f p1_credit_ml/Dockerfile -t p1-credit-ml .     (uv run task p1-docker-build)
#   docker run --rm -p 8000:8000 p1-credit-ml                       (uv run task p1-docker-run)
# Then open http://127.0.0.1:8000/docs, or run `uv run task p1-smoke`.
#
# The image holds the committed model file, so it needs no SBA data and no cloud account.
# Package versions come from uv.lock, the same ones the model was trained with.

FROM ghcr.io/astral-sh/uv:0.10.0-python3.12-trixie-slim

WORKDIR /app
ENV UV_FROZEN=1 UV_NO_DEV=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1

# Dependencies first, so code changes do not reinstall them. uv needs every workspace member's
# pyproject.toml to read the lock file; only p1 and shared are installed.
COPY pyproject.toml uv.lock ./
COPY shared/pyproject.toml shared/
COPY p1_credit_ml/pyproject.toml p1_credit_ml/
COPY p3_context_eval/pyproject.toml p3_context_eval/
COPY p3_context_eval/packages/evalkit/pyproject.toml p3_context_eval/packages/evalkit/
RUN uv sync --package p1-credit-ml --no-install-workspace

COPY shared/src shared/src
COPY p1_credit_ml/src p1_credit_ml/src
RUN uv sync --package p1-credit-ml

COPY p1_credit_ml/artifacts/model.joblib p1_credit_ml/artifacts/model.joblib

RUN useradd --create-home scorer
USER scorer
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
CMD ["/app/.venv/bin/uvicorn", "p1_credit_ml.service:app_from_file", "--factory", "--host", "0.0.0.0", "--port", "8000"]
