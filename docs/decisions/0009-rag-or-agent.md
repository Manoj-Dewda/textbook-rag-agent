# 0009: RAG or agent as the default answer mode

- **Status:** proposed. The rule below was written down **before** agent v2
  was judged, so the result can't shape the rule.
- **Date:** 2026-12-12

## Context

Three answer modes are built and measured on the same 40 questions:

| | Correct (of 40) | LLM calls | Input tokens | Cited the right pages |
|---|---|---|---|---|
| RAG v2 | 38 | 1 | 1,657 | 28/33 |
| Agent v1 (searches per part of the question) | 37 | 2.5 | 4,470 | 30/33 |
| Agent v2 (starts from the RAG excerpts) | not yet judged | 1.45 | 4,166 | 27/33 |

With 40 questions, one question is 2.5 points. A gap of one or two questions
is within noise.

## The rule

1. A difference of **2 or fewer correct answers counts as a tie.**
2. On a tie, the **cheaper mode wins** (fewer calls and tokens), so RAG v2.
3. Agent v2 becomes the default only if it beats RAG v2 by **3 or more**
   correct answers.
4. Whatever wins, every mode stays available (`--mode rag|agent`), and the
   README reports all of them.

## Why decide this now

If the rule were picked after seeing the numbers, any result could be
argued into "the agent is better". Fixing the threshold and the tie-breaker
first keeps the comparison honest.

## Outcome

To be filled in when agent v2 is judged.
