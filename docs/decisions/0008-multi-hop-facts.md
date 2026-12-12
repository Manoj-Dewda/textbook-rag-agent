# 0008: Score multi-hop questions per fact, not per page

- **Status:** accepted
- **Date:** 2026-12-12

## Context

Multi-hop questions needed *every* listed page to be found and cited. The
"cited all pages" score sat at 3/7 in every version, so it looked like a
model problem. Reading the 4 misses against the book showed it was mostly
the labels: textbooks repeat facts. For example, p. 135 alone states
everything the chloroplast question needs, and p. 140 covers both halves of
the ATP question ("just as in the mitochondrion"). Answers were being marked
unsupported when they were supported.

## Options

- **A. Per-fact page lists.** Each multi-hop question lists the facts its
  answer combines, and every page that states each fact. A citation passes
  when every fact has one of its pages cited. It's still a code check.
- **B. Drop the strict rule** and let the LLM judge decide support. It uses
  judge quota, and the score is no longer deterministic.

## Decision

A, per-fact page lists.

## Why

- It's free, deterministic and repeatable, like the other citation checks.
- It measures what matters: is each claim backed by a page the student can
  check?

## Guarding against moving the goalposts

The problem was found by looking at results, so the fix had rules:

- The facts come from each question's reference answer, and their pages come
  only from the book text. Every page was confirmed by reading the sentence,
  not by keyword match.
- The rule applies the same way to every run and to retrieval scoring.
- It went both ways. RuBP regeneration (pp. 141–142) was missing from the
  old labels, and it is now a required fact.

## Consequences

- Multi-hop "cited" scores rose. RAG v2 went from 3/7 to 6/7 (the remaining
  miss is real), and all retrieval hit rates rose slightly. The ranking of
  setups in 0006 did not change.
- Factual and conceptual questions are unchanged: any listed page counts.
- New multi-hop questions must list facts (a test checks the real eval set).
