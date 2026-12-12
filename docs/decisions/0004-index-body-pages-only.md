# 0004: Index only the body pages of each chapter

- **Status:** accepted for phase 2; revisit in phase 3
- **Date:** 2026-12-11

## Context

Each chapter ends with key terms, a summary, and review questions. These
repeat facts from the body, and the review questions often match student
questions almost word for word ("The ______ is the basic unit of life")
without containing the answer.

## Decision

Index only body pages: chapter 3, PDF pages 71–98; chapter 5, PDF pages
131–144. The eval set's source pages are all body pages.

## Consequences

- Search can't return a review question instead of the passage that answers it.
- Facts that appear in the summary also appear in the body, so nothing is lost.
- Phase 3 tests adding the key terms and summary pages (they're short and dense,
  and might help short factual questions); the eval would then accept those
  pages as sources too.
