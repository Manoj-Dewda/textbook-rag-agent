# Results: `rag-v1`

40 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 40 | 32 | 4 | 4 | **85%** | 33/40 |
| conceptual | 11 | 10 | 1 | 0 | **95%** | 9/11 |
| factual | 15 | 11 | 0 | 4 | **73%** | 13/15 |
| multi_hop | 7 | 4 | 3 | 0 | **79%** | 6/7 |
| unanswerable | 7 | 7 | 0 | 0 | **100%** | 5/7 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 18 | 3 | 1 | **89%** | 22/22 |
| hi | 11 | 8 | 1 | 2 | **77%** | 4/11 |
| hi-Latn | 7 | 6 | 0 | 1 | **86%** | 7/7 |

- Said "the book doesn't cover this" on unanswerable questions: **7/7**
- Wrongly declined answerable questions: **3/33**
- Answer latency: median 1.09s, p95 5.56s
- Answer tokens (output + thinking), all questions: 2,098

## Retrieval and citations (checked in code)

- Needed pages were in the excerpts: **28/33**
- Cited the right pages: **21/33** (multi-hop: all needed pages)
- Unanswerable questions that pointed to related pages: 0/7 (allowed: decision 0007)
- Every cited page was one of the excerpts: **40/40**
- Answerable questions not fully correct: 8 (5 search missed the page, 3 the model had the page but still missed)

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.
