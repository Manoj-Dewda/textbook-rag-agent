# syntax=docker/dockerfile:1
# Two stages: build the environment with uv, then copy only the result into a
# slim image without uv. The textbook, index and embedding model are NOT in
# the image: compose.yml mounts ./data at run time (the PDF can't be
# redistributed, and the model cache is several GB).

FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
# Dependencies first, in their own layer: rebuilt only when the lock changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-editable

FROM python:3.12-slim-trixie
# Match your user id so the container can write to the mounted ./data
# (the embedding library keeps lock files there).
ARG UID=1000
RUN groupadd --gid "$UID" app && useradd --uid "$UID" --gid app --create-home app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "textbook_rag_agent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
