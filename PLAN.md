# Plan

Every phase follows the same loop: **learn the idea → build → measure → write
down the decision.** A phase is done only when it has a number and a note.

| # | Phase | Learn | Produces | Status |
|---|---|---|---|---|
| 0 | Setup and eval set | Project structure, CI, why evals come first | Repo, tests, CI, 40 hand-written questions | done |
| 1 | Baseline (no retrieval) | Why plain LLMs make things up | The score to beat | done (91%) |
| 2 | RAG v1 | Loading PDFs, chunking, embeddings, vector DB, citations | Grounded answers; recall@k | done (85%, 0 invented citations) |
| 3 | Retrieval experiments | Chunk size, hybrid search, re-ranking | Results table; best setup chosen by data | done (96%, decision 0006) |
| 4 | Answer evals | LLM-as-a-judge, checking the judge against hand labels | Groundedness and correctness scores | done (judge checked; decision 0007) |
| 5 | Agent | Tool-calling loop written by hand; structured output; memory; failure handling; logs | Study agent with 2–3 tools | done (agent v1 94%, agent v2 96% = tie with RAG v2; RAG stays default, decision 0009) |
| 6 | Indian languages | Hindi questions; roman-script input; optional Bodhan tools | Scores per language | |
| 7 | Safety | Prompt injection; content unsuitable for students | Attack set, defences, report | |
| 8 | Productize | FastAPI, UI, Docker | One-command demo; demo video | done: API, web page, Docker, CI image build; answer cache + quota protection (decision 0010); demo video next. No public deploy: free hosts lack the ~2 GB RAM the embedding model needs |

**Show-ready after phase 4** (resume + follow-up email). Phases 5–8 continue after.

## Stack (decided)

- Python 3.12, `uv`, `ruff`, `pytest`, GitHub Actions
- LLM: Gemini free tier (answers and tool calls)
- Embeddings: a small multilingual model run locally (free)
- Textbook: OpenStax *Concepts of Biology*, chapters 3 and 5 (CC BY-NC-SA 4.0; see decision 0002)
- Bodhan API: optional plug-in for Indian-language tools; the project works without it

## Done means

- README opens with the problem, an architecture diagram and a results table
- `docs/decisions/`, `docs/eval-report.md`, `docs/safety-report.md`
- A limitations section
- Tests and CI green; settings in `.env`; logs; retries; cost and latency per question
- Runs with one Docker command; demo video
