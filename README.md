# textbook-rag-agent

A study assistant that answers students' questions **from their own
textbook**, cites the page it used, and says so when the book doesn't cover
the question. Works in English and Indian languages.

> **Status:** early development. Results tables, architecture and demo are
> added as each phase lands (see [PLAN.md](PLAN.md)).

## Why

General-purpose chatbots answer textbook questions fluently but not always
correctly, and a student can't tell the difference. This project answers only
from the textbook, shows the source, and measures how often it is right.

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env        # add your keys
uv run pytest
uv run textbook-rag-agent check-evals evals/questions.example.jsonl
```

## How it is evaluated

Every change is scored against a hand-written set of questions with reference
answers and source pages ([why](docs/decisions/0001-evaluate-before-building.md)).

## Project docs

- [PLAN.md](PLAN.md): phases and status
- [docs/decisions/](docs/decisions/): why each important choice was made
- [data/README.md](data/README.md): which textbooks are used and how to get them
