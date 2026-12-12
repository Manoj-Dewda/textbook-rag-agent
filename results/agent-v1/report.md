# Results: `agent-v1`

30 questions. Accuracy counts a partially correct answer as half.

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| **all** | 30 | 28 | 1 | 1 | **95%** | 30/30 |
| conceptual | 9 | 8 | 0 | 1 | **89%** | 9/9 |
| factual | 12 | 12 | 0 | 0 | **100%** | 12/12 |
| multi_hop | 5 | 4 | 1 | 0 | **90%** | 5/5 |
| unanswerable | 4 | 4 | 0 | 0 | **100%** | 4/4 |

| | n | correct | partial | incorrect | accuracy | right script |
|---|---|---|---|---|---|---|
| en | 22 | 22 | 0 | 0 | **100%** | 22/22 |
| hi | 8 | 6 | 1 | 1 | **81%** | 8/8 |

- Said "the book doesn't cover this" on unanswerable questions: **4/4**
- Wrongly declined answerable questions: **1/26**
- Answer latency: median 1.53s, p95 51.45s
- Answer tokens (output + thinking), all questions: 2,857

## Retrieval and citations (checked in code)

- Needed pages were in the excerpts: **25/26**
- Cited the right pages: **20/26** (multi-hop: all needed pages)
- Unanswerable questions that pointed to related pages: 1/4 (allowed: decision 0007)
- Every cited page was one of the excerpts: **30/30**
- Answerable questions not fully correct: 2 (0 search missed the page, 2 the model had the page but still missed)

With 40 questions, one question is 2.5 points: differences of a few points between runs are noise, not progress.

## Agent behaviour

- LLM calls per question: mean 2.5, max 5
- Searches per question: mean 1.48; 14/40 questions searched more than once
- read_page calls: 1
- Tool errors returned to the model: 0
- Hit the step limit (forced answer): 0/40
- Input tokens per question: mean 4,470
