# 0001: Write the evaluation set before building anything

- **Status:** accepted
- **Date:** 2026-12-11

## Context

A RAG system has several parts that fail in different ways: chunking, search,
and answer writing. Without fixed test questions, every change is judged by
trying a few questions by hand, which is slow and depends on which questions
come to mind.

## Decision

Before any retrieval code, write 40 questions with reference answers and the
textbook pages that hold each answer (`evals/questions.jsonl`). Include four
types: factual, conceptual, multi-hop and unanswerable. The file is validated
strictly (`check-evals`, also run in CI), and every phase reports its scores
against it.

## Consequences

- Every improvement claim comes with a number from the same questions.
- Because each question records its source pages, retrieval can be scored on
  its own, separately from the answer.
- Unanswerable questions measure whether the system admits "the book doesn't
  say this" instead of making something up.
- Cost: writing the questions takes about two hours. The set is small, so a
  difference of one or two questions is noise; reports must say so.
