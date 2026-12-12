# Results: `agent-v1`

40 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 40 | 37 | 1 | 2 | **94%** | 39/40 |
| conceptual | 11 | 10 | 0 | 1 | **91%** | 11/11 |
| factual | 15 | 15 | 0 | 0 | **100%** | 15/15 |
| multi_hop | 7 | 6 | 1 | 0 | **93%** | 7/7 |
| unanswerable | 7 | 6 | 0 | 1 | **86%** | 6/7 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 22 | 0 | 0 | **100%** | 22/22 |
| hi | 11 | 8 | 1 | 2 | **77%** | 10/11 |
| hi-Latn | 7 | 7 | 0 | 0 | **100%** | 7/7 |

- Said "the book doesn't cover this" on unanswerable questions: **6/7**
- Wrongly declined answerable questions: **1/33**
- Answer latency: median 1.56s, p95 50.26s
- Answer tokens (output + thinking), all questions: 3,874

## Retrieval and citations (checked in code)

- Needed pages were in the excerpts: **32/33**
- Cited the right pages: **26/33** (multi-hop: all needed pages)
- Unanswerable questions that pointed to related pages: 2/7 (allowed: decision 0007)
- Every cited page was one of the excerpts: **40/40**
- Answerable questions not fully correct: 2 (0 search missed the page, 2 the model had the page but still missed)

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.

## Agent behaviour

- LLM calls per question: mean 2.5, max 5
- Extra searches the model chose, per question: mean 1.48; 14/40 questions searched more than once
- read_page calls: 1
- Tool errors returned to the model: 0
- Hit the step limit (forced answer): 0/40
- Input tokens per question: mean 4,470
