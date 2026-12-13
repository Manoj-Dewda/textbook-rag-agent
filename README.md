# textbook-rag-agent

A study assistant that answers students' questions **from their own
textbook**, in English, Hindi and Hinglish. It cites the page it used, and
says so when the book doesn't cover the question.

Every design choice was made by measuring it against a hand-written eval
set, and every choice is recorded in [docs/decisions/](docs/decisions/).

## Results

40 hand-written questions (English 22, Hindi 11, Hinglish 7) on OpenStax
*Concepts of Biology*, chapters 3 and 5. Each answer is graded by an LLM
judge, which was itself [checked against human labels](#how-the-judge-was-checked).
Citations are checked in code.

| | Correct | Accuracy¹ | Cited the right pages | Invented citations | Right script | LLM calls |
|---|---|---|---|---|---|---|
| Closed book (no textbook) | 36/40 | 91% | — | — | 38/40 | 1 |
| RAG v1 | 32/40 | 85% | 21/33 | 0 | 33/40 | 1 |
| **RAG v2** | **38/40** | **96%** | 28/33 | **0** | 39/40 | **1** |
| Agent v1 (tool calling) | 37/40 | 94% | **30/33** | **0** | 39/40 | 2.5 |
| Agent v2 (starts from RAG) | 38/40 | 96% | 27/33 | **0** | **40/40** | 1.45 |

¹ A partly correct answer counts as half.

What moved the numbers:
- **RAG v1 scored below the closed-book baseline.** 6 of its 8 failures were
  search misses, and Hindi search found the right page first 0% of the time.
- **Changing the embedding model fixed that.** Eight retrieval setups were
  measured with no LLM involved: embeddinggemma-300m with its task prefixes
  reached hit@5 100% and Hindi hit@1 67%. Hand-written BM25 and hybrid
  search (RRF) were measured too; they added nothing on top of it
  ([decision 0006](docs/decisions/0006-embedding-model.md)).
- **The agent hasn't beaten plain RAG so far.** Agent v1 cites slightly
  better but costs 2.5× the calls. The rule for choosing a default was
  written down before the last result came in
  ([decision 0009](docs/decisions/0009-rag-or-agent.md)).

Full write-up, including the mistakes: [LEARNING.md](LEARNING.md).

## How it works

```mermaid
flowchart LR
    Q[Question<br/>en / hi / Hinglish] --> E[embeddinggemma-300m<br/>local, free]
    E --> S[(Qdrant<br/>200-word chunks<br/>with page markers)]
    S --> R{Mode}
    R -->|RAG| G1[Gemini: answer +<br/>cited pages, JSON]
    R -->|Agent| A[Tool loop:<br/>search_textbook,<br/>read_page, final_answer]
    A --> S
    A --> G2[Final answer +<br/>cited pages]
    G1 --> C[Citation checks<br/>in code]
    G2 --> C
    C --> J[LLM judge +<br/>report]
```

- **Page-accurate citations.** Chunks keep `[p. 71] … [p. 72]` markers, so
  the model can cite the exact page inside a chunk that spans two pages.
- **Agent written by hand, no framework.** It uses Gemini function calling
  directly, with a step limit, a forced final answer, one corrective retry,
  and a trace of every step.
- **Checks in code, not by an LLM:**
  - was the right page retrieved?
  - was it cited?
  - did the model cite a page it was never shown?
  - is the answer in the question's script?
- **Runs on the Gemini free tier:** answers use gemini-3.5-flash-lite and the
  judge uses gemini-3.5-flash. There are retries for rate limits and dropped
  connections.

## How the judge was checked

The answers were labelled by a human and compared with the judge.

- **Round 1: 65% agreement (Cohen's κ 0.29).** The disagreement turned out to
  be about the rules, not the judge: should an answer use knowledge from
  outside the book? This was decided as textbook only
  ([decision 0007](docs/decisions/0007-textbook-only-answers.md)).
- **Round 2: 98% agreement (κ 0.95)**, after the labels were revised to that
  rule. Those revised labels are not blind; see Limitations.

## Limitations

- **Small eval set.** At 40 questions one question is 2.5 points, so
  differences of 1–2 questions are noise.
- **Narrow coverage:** one book, two chapters, and only 11 Hindi questions.
- **Judge bias.** The judge and the answer model come from the same model
  family, and the round-2 human labels were adjudicated, not blind.
- **Unanswerable questions remain the weak spot.** Both RAG and the agent
  answered "who discovered photosynthesis first?" by naming a scientist the
  book mentions, instead of saying the book doesn't say. Citation checks
  can't catch this; only the judge does.
- **Not done yet:** prompt-injection and safety testing (phase 7). See
  [PLAN.md](PLAN.md).

## Run the demo

A web page and an HTTP API, in English, Hindi or Hinglish, in RAG or agent
mode. Set up `.env` and `data/` first (see Quick start below), then:

```bash
docker compose up --build        # then open http://localhost:8000
# or, without Docker:
uv run uvicorn textbook_rag_agent.api:create_app --factory
```

```bash
curl -s localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "What do vesicles do in a cell?", "mode": "rag"}'
# {"answer": "Vesicles are membrane-bound sacs that function in storage and
#   transport ...", "cited_pages": [67, 68], "mode": "rag", "latency_s": 1.18,
#   "llm_calls": 1, "steps": []}
```

Interactive API docs are at `/docs`. The server answers one question at a
time: it's a demo on a free model tier, not built to scale.

**Answer cache and quota protection** ([decision 0010](docs/decisions/0010-answer-cache.md)).
A question asked before is answered from a local cache, with no model call:
an exact match first, then the closest earlier question by embedding, if its
similarity is at least 0.95. The threshold was measured on 35 new question
pairs (`textbook-rag-agent eval-cache`): no false hits, 10 of 16 paraphrases
matched. Answers are only reused within the same language and the same
model, prompts and index. When the demo is shared, set a daily budget and a
per-visitor limit (see `.env.example`); `GET /status` shows what's left.

## Quick start

Requires Python 3.12, [uv](https://docs.astral.sh/uv/) and a free Gemini API
key.

```bash
uv sync
cp .env.example .env                       # add GEMINI_API_KEY
# download the textbook: see data/README.md
uv run textbook-rag-agent index            # build the search index (local)
uv run textbook-rag-agent eval-retrieval   # score search alone, no LLM
uv run textbook-rag-agent answer --run my-rag --mode rag
uv run textbook-rag-agent judge --run my-rag
uv run textbook-rag-agent report --run my-rag
uv run pytest                              # 193 tests, no API key needed
```

## Project docs

- [PLAN.md](PLAN.md): phases and status
- [LEARNING.md](LEARNING.md): what each phase taught, with the numbers
- [docs/decisions/](docs/decisions/): why each important choice was made
- [evals/](evals/): the eval set and judge calibration
- [data/README.md](data/README.md): the textbook and its license

## License

Code: [MIT](LICENSE). The textbook, OpenStax *Concepts of Biology*, is [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) and is not included in this repo.
