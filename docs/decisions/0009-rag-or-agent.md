# 0009: RAG or agent as the default answer mode

- **Status:** accepted (2026-12-13). The rule below was written down
  **before** agent v2 was judged, so the result can't shape the rule.
- **Date:** 2026-12-12

## Context

Three answer modes are built and measured on the same 40 questions:

| | Correct (of 40) | LLM calls | Input tokens | Cited the right pages |
|---|---|---|---|---|
| RAG v2 | 38 | 1 | 1,657 | 28/33 |
| Agent v1 (searches per part of the question) | 37 | 2.5 | 4,470 | 30/33 |
| Agent v2 (starts from the RAG excerpts) | 38 (judged after the rule) | 1.45 | 4,166 | 27/33 |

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

Agent v2: 38 correct, 1 partly correct, 1 incorrect (96%), the same score as
RAG v2. By rule 1 that is a tie, so by rule 2 **RAG v2 stays the default.**
Agent v2 costs 1.45 calls and 2.5× the input tokens for the same accuracy.

The two modes differ on two questions, in opposite directions:
- `hi-c-stomata-closed`: RAG v2 partly right, agent v2 right. Agent v2's
  prompt rule was aimed at this question.
- `en-c-muscle-mitochondria`: RAG v2 right, agent v2 partly right. The two
  answers are nearly the same (43 vs 42 tokens, both leave out ATP); the
  judge called one correct and the other partial. That is judge noise on a
  borderline answer, not a difference between the modes.

Both still fail `hi-u-photosynthesis-discoverer` (naming a scientist the book
mentions instead of saying the book doesn't answer it).

The agent stays available as `--mode agent` and in the demo. It is the right
base for what one search can't do: follow-up questions, questions spanning
distant pages, and more tools.
