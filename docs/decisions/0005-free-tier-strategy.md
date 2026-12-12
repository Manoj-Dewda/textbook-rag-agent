# 0005: Stay on the free tier: flash-lite answers, batched judging

- **Status:** accepted; changes the answer model chosen in [0003](0003-answer-and-judge-model.md)
- **Date:** 2026-12-12

## Context

On 2026-12-11 the first full run stopped after 13 answers: the free tier
allows **20 requests per day for `gemini-3.5-flash`** (HTTP 429, "requests per
day limit exceeded", reset in about 18 h). One evaluation run needs about 80
requests, so a single run would take four days. Each model has its own daily
allowance: `gemini-3.5-flash-lite` still worked.

Options considered: enable billing (fast, small cost per run), stay free with
fewer requests, or run a local model (6.6 GB RAM allows only small models,
weak at Hindi and at judging). The project owner chose to stay free.

## Decision

- **Answers: `gemini-3.5-flash-lite`**, which has its own allowance.
- **Judge: `gemini-3.5-flash`, grading 10 answers per request**, so a full run
  needs 4 judge requests instead of 40. A different model from the answerer
  also reduces the risk of a model grading its own answers leniently.
- A daily-quota 429 **stops the run at once** (it used to be retried 5 times per
  question, about 30 s each, although the reset was 18 h away). A per-minute
  429 is still waited out and retried.
- A results file never mixes answers from two models; the 13 answers from
  `gemini-3.5-flash` were discarded and the baseline was re-run.

## Consequences

- A full run (40 answers + 4 judge calls) fits in one day's allowance.
- Flash-lite is a smaller model; scores reflect it, not the best available
  model. Every result records the model that produced it.
- Batched judging could change the judge's behaviour (items influencing each
  other). Phase 4 checks the judge against human marks either way.
