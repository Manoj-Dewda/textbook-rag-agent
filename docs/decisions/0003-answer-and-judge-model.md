# 0003: Use gemini-3.5-flash to answer and to judge (for now)

- **Status:** partly superseded by [0005](0005-free-tier-strategy.md) (answers now use flash-lite)
- **Date:** 2026-12-11

## Context

The project runs on the Gemini API free tier. On 2026-12-11 the key could use
27 text models. Measured with the same one-sentence biology question:

| Model | Response time |
|---|---|
| gemini-3.8-flash (newest) | 116 s on the first call; the next call timed out after 60 s (HTTP 504) |
| gemini-3.5-flash | 4.9 s (with about 330 "thinking" tokens) |
| gemini-3.5-flash-lite | 1.3–6.9 s (no thinking) |

A full evaluation makes about 80 calls (40 answers and 40 judgements), so a
model that takes minutes per call, or times out, can't be used.

## Decision

- **Answers:** `gemini-3.5-flash`: responsive, and it reasons before answering.
- **Judge:** the same model, for now.
- Both are settings (`ANSWER_MODEL`, `JUDGE_MODEL` in `.env`), not code.

## Consequences

- Free; an evaluation run takes minutes.
- **Known risk: a model judging its own answers may be too lenient** with them
  (self-preference). In the first test run, the judge accepted "cellua" for the
  Latin word *cella*. Phase 4 measures how often the judge agrees with human
  marks; if agreement is low, the judge changes.
- Free-tier speed and limits change over time. If a model gets slow, it's a
  one-line change in `.env`, and every result file records the model used.
