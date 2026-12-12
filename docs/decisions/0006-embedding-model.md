# 0006: Use embeddinggemma-300m, dense search only

- **Status:** accepted
- **Date:** 2026-12-12
- **Changes:** the phase 2 default (paraphrase-multilingual-mpnet-base-v2)

## Context

RAG v1 lost answers mainly to search: in 6 of its 8 wrong answers, the page
holding the answer wasn't among the 5 chunks given to the model. Hindi
questions were the worst: the right chunk was never ranked first.

## Options measured

Same chunks (200 words, 50 overlap), same 33 answerable questions, scored by
`eval-retrieval` (no LLM, free). Right page in the top 1 / top 5:

| Search | all @1 | all @5 | MRR | Hindi @1 | Hindi @5 |
|---|---|---|---|---|---|
| mpnet (phase 2) | 42% | 79% | 0.57 | 0% | 67% |
| MiniLM | 36% | 73% | 0.54 | 33% | 67% |
| Qwen3-Embedding-0.6B-Q | 61% | 91% | 0.74 | 22% | 89% |
| embeddinggemma-300m, no prefixes | 67% | 97% | 0.77 | 44% | 100% |
| **embeddinggemma-300m** | **73%** | **97%** | **0.82** | **67%** | **100%** |
| BM25 keywords only | 48% | 70% | 0.56 | 0% | 11% |
| mpnet + BM25 (hybrid, RRF) | 52% | 85% | 0.64 | 0% | 67% |
| embeddinggemma + BM25 (hybrid, RRF) | 73% | 97% | 0.82 | 67% | 100% |

## Decision

Use `google/embeddinggemma-300m` with its query/passage prefixes, dense
search only.

## Why

- Best on every row, and the only model that fixes Hindi at rank 1.
- Its prefixes are worth +6 points at rank 1 overall and +23 for Hindi:
  following the model card matters.
- Hybrid search helped the weak model (mpnet +10 points at rank 1) but added
  nothing to the strong one. Keyword search can't match a Hindi question to
  English text at all (11% at top 5). Not worth the extra moving part now; the
  code stays, tested, for when the corpus grows.
- Qwen3 was 6× slower to index (198 s vs 31 s) and weaker.

## Consequences

- 33 questions is a small sample: one question is 3 points. The gap to mpnet
  (31 points at rank 1) is far beyond noise; the gap between gemma with and
  without prefixes (2 questions) is borderline.
- The Gemma licence applies to this model (not Apache 2.0). Fine for a
  portfolio project; check it before any commercial use.
- Multi-hop questions remain weak at rank 1 (14%): one search rarely finds two
  different pages. Planned fix: the agent (phase 5) can search more than once.

**Update (decision 0008):** multi-hop questions are now scored per fact,
which raises every setup slightly (embeddinggemma: hit@1 76%, hit@5 100%,
MRR 0.85). The ranking above did not change. Current numbers are in
`results/retrieval/`.
