# 0010: Answer cache and quota protection for the web demo

- **Status:** accepted
- **Date:** 2026-12-13

## Context

The web demo runs on the Gemini free tier: about 20 answer-model requests
a day. Shared with others, even a few visitors (or one bot) would spend the
day's quota and break the page for everyone else. Many visitors also ask the same
questions, starting with the example buttons.

## Decision

**Answer cache, two layers.**
1. **Exact:** the question, normalised for case, spaces and end punctuation.
2. **Semantic:** the closest earlier question by embedding, if its cosine
   similarity is at least **0.95**. The embedding model already runs locally
   for search, so this check uses no API calls.

Entries match only within the same mode and the same **language** (Hindi,
Hinglish, English), and only within the same **version**: a hash of the
answer model, the prompts, the agent's tools, the index and the book. A hit
says which question it matched, so a wrong match is visible to the user.

**Quota protection**, off unless set (set it whenever the demo is shared):
- `DEMO_DAILY_CALLS`: LLM calls per day (Pacific day, when Gemini's quota
  resets), kept below the real quota.
- `DEMO_QUESTIONS_PER_VISITOR`: live questions per visitor per day.
- Cached answers count against neither. A refused or failed question
  doesn't use up the visitor's share. Gemini's own quota error marks the day
  as spent.

## How the threshold was chosen

35 new question pairs (`evals/cache/pairs.jsonl`, none from the eval set):
16 paraphrases that should share an answer, and 19 that must not: a
negation, another organelle, another question about the same thing, and the
same question in another language. Command: `textbook-rag-agent eval-cache`.

| Prefix | Worst must-not similarity | Threshold | False hits | Paraphrases matched |
|---|---|---|---|---|
| **similarity** (`task: sentence similarity`) | 0.940 | **0.950** | 0 | **10/16** |
| search (`task: search result`) | 0.927 | 0.940 | 0 | 9/16 |
| none | 0.906 | 0.920 | 0 | 6/16 |

Threshold = the highest must-not similarity, plus a 0.01 margin, rounded up.

Two findings shaped the design:
- **The script check alone wasn't enough.** "What is the function of the
  centrosome?" and "centrosome ka function kya hai?" scored 0.949. The
  embedding model correctly sees the same meaning, but each question needs
  an answer in its own language, and both are in Latin script. So Latin
  questions with common Hindi words (kya, hai, mein…) are tagged Hinglish
  and kept apart from English, before the similarity is checked.
- **The closest real trap is "What are peroxisomes?" vs "…made of?" (0.940).**
  Different questions about the same thing get close. The margin is there
  because 35 pairs are a small sample of what visitors will type.

## Trade-offs

- **Misses are cheap; false hits are not.** A miss costs one API call. A
  false hit gives a wrong answer with full confidence. So the threshold is
  set for zero false hits, and it matches only 10 of 16 paraphrases.
- **The Hinglish check is a word list.** An English question tagged Hinglish
  could match a Hinglish entry and get a Hinglish answer, so words that are
  also English ("me", "to", "do") are left out of the list. A Hinglish
  question tagged English is only a cache miss.
- **Counts are in memory** and reset on restart. The real quota doesn't, but
  Gemini's quota error is still turned into a friendly message.
- **Per-visitor counting trusts X-Forwarded-For behind a proxy.** A visitor
  can fake it, which only gets them around their own limit: the daily
  budget still caps the total. Addresses are never written to disk.
- **The cache file resets** on hosts with temporary disks. It refills
  from use.
- **Not deployed publicly (yet).** The embedding model needs about 2 GB of
  RAM; free hosts offer 512 MB, and the hosts that fit need a card or a paid
  plan. The limits are ready for when it is.

## Revisit when

- Visitors' real questions show false hits: add the pair to the set, rerun
  `eval-cache`, raise the threshold.
- The demo moves to a paid tier: the limits can go, the cache stays (speed).
