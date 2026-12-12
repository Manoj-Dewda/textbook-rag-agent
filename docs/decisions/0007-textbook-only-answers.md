# 0007: Answer only from the textbook

- **Status:** accepted
- **Date:** 2026-12-12

## Context

During judge calibration, the first round of human labels rewarded answers
that went beyond the textbook ("the model should search the web or use its
own knowledge"), while the system prompt and the judge treat those as wrong.
The rule had to be settled before the judge could be measured.

## Options

- **A. Textbook only.** If the book doesn't cover it, say so, and point to
  what the book does cover nearby.
- **B. Textbook first, then a clearly labelled general-knowledge fallback.**

## Decision

A, textbook only.

## Why

- The product promise is that every answer comes with a page the student can
  check. A general-knowledge answer can't keep that promise.
- Students preparing for exams need what is in their syllabus.
- Web content brings prompt-injection risk (phase 7) and unverified facts.

## Consequences

- Questions the book doesn't cover get "the textbook doesn't give this"
  answers. That is scored as correct for unanswerable questions.
- Option B stays possible later as a separate, labelled tool with its own
  evaluation, if users need it.
