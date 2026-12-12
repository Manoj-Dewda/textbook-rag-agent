# Results: `baseline`

40 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 40 | 36 | 1 | 3 | **91%** | 38/40 |
| conceptual | 11 | 10 | 1 | 0 | **95%** | 11/11 |
| factual | 15 | 14 | 0 | 1 | **93%** | 15/15 |
| multi_hop | 7 | 6 | 0 | 1 | **86%** | 7/7 |
| unanswerable | 7 | 6 | 0 | 1 | **86%** | 5/7 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 19 | 1 | 2 | **89%** | 22/22 |
| hi | 11 | 11 | 0 | 0 | **100%** | 9/11 |
| hi-Latn | 7 | 6 | 0 | 1 | **86%** | 7/7 |

- Said "the book doesn't cover this" on unanswerable questions: **6/7**
- Wrongly declined answerable questions: **2/33**
- Answer latency: median 2.72s, p95 23.21s
- Answer tokens (output + thinking), all questions: 1,843

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.
