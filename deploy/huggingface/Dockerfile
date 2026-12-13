# syntax=docker/dockerfile:1
# Image for the public demo on a Hugging Face Docker Space.
#
# Unlike ../../Dockerfile (which mounts ./data at run time), this image
# carries everything it needs, because a Space has nothing to mount. The
# textbook is downloaded from OpenStax at build time and checked against its
# checksum, never stored in a repo; the index is built from it here.

FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0 UV_HTTP_TIMEOUT=120
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY README.md ./
COPY src ./src
RUN uv sync --locked --no-editable

# The textbook (CC BY-NC-SA 4.0), from the publisher, checked byte for byte.
RUN mkdir -p data/raw && curl -fsSL -o data/raw/concepts-of-biology.pdf \
      "https://assets.openstax.org/oscms-prodcms/media/documents/Concepts-Biology_-_WEB.pdf" \
    && echo "da0ffc8585e172f04eb0abb08949087baf85cc229ef2736ef06e5aa17094b1f6  data/raw/concepts-of-biology.pdf" \
       | sha256sum --check
# Downloads the embedding model and builds the search index.
RUN .venv/bin/textbook-rag-agent index

FROM python:3.12-slim-trixie
# Spaces run the container as user 1000.
RUN useradd --uid 1000 --create-home app
WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/data /app/data
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 \
    DEMO_DAILY_CALLS=15 \
    DEMO_QUESTIONS_PER_VISITOR=3 \
    TRUST_PROXY_HEADERS=true \
    CACHE_PATH=/app/data/cache/answers.sqlite3
USER app
EXPOSE 7860
CMD ["uvicorn", "textbook_rag_agent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "7860"]
