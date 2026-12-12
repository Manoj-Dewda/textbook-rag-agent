# Results: `rag-v2`

40 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 40 | 38 | 1 | 1 | **96%** | 39/40 |
| conceptual | 11 | 10 | 1 | 0 | **95%** | 11/11 |
| factual | 15 | 15 | 0 | 0 | **100%** | 15/15 |
| multi_hop | 7 | 7 | 0 | 0 | **100%** | 6/7 |
| unanswerable | 7 | 6 | 0 | 1 | **86%** | 7/7 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 22 | 0 | 0 | **100%** | 22/22 |
| hi | 11 | 9 | 1 | 1 | **86%** | 10/11 |
| hi-Latn | 7 | 7 | 0 | 0 | **100%** | 7/7 |

- Said "the book doesn't cover this" on unanswerable questions: **6/7**
- Wrongly declined answerable questions: **0/33**
- Answer latency: median 1.33s, p95 5.4s
- Answer tokens (output + thinking), all questions: 2,246

## Retrieval and citations (checked in code)

- Needed pages were in the excerpts: **33/33**
- Cited the right pages: **28/33** (multi-hop: all needed pages)
- Unanswerable questions that pointed to related pages: 1/7 (allowed: decision 0007)
- Every cited page was one of the excerpts: **40/40**
- Answerable questions not fully correct: 1 (0 search missed the page, 1 the model had the page but still missed)

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.
