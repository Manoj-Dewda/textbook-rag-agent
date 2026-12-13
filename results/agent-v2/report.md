# Results: `agent-v2`

40 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 40 | 38 | 1 | 1 | **96%** | 40/40 |
| conceptual | 11 | 10 | 1 | 0 | **95%** | 11/11 |
| factual | 15 | 15 | 0 | 0 | **100%** | 15/15 |
| multi_hop | 7 | 7 | 0 | 0 | **100%** | 7/7 |
| unanswerable | 7 | 6 | 0 | 1 | **86%** | 7/7 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 21 | 1 | 0 | **98%** | 22/22 |
| hi | 11 | 10 | 0 | 1 | **91%** | 11/11 |
| hi-Latn | 7 | 7 | 0 | 0 | **100%** | 7/7 |

- Said "the book doesn't cover this" on unanswerable questions: **6/7**
- Wrongly declined answerable questions: **0/33**
- Answer latency: median 1.09s, p95 44.75s
- Answer tokens (output + thinking), all questions: 2,802

## Retrieval and citations (checked in code)

- Needed pages were in the excerpts: **33/33**
- Cited the right pages: **27/33** (multi-hop: per fact)
- Unanswerable questions that pointed to related pages: 3/7 (allowed: decision 0007)
- Every cited page was one of the excerpts: **40/40**
- Answerable questions not fully correct: 1 (0 search missed the page, 1 the model had the page but still missed)

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.

## Agent behaviour

- LLM calls per question: mean 1.45, max 6
- Extra searches the model chose, per question: mean 0.45; 5/40 questions searched more than once
- read_page calls: 0
- Tool errors returned to the model: 0
- Hit the step limit (forced answer): 0/40
- Input tokens per question: mean 4,166
