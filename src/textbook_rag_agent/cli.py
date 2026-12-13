"""Command line entry point.

A run lives in results/<run>/:
    answers.jsonl   one answer per question       (textbook-rag-agent answer)
    judged.jsonl    one verdict per answer        (textbook-rag-agent judge)
    report.md       the results table             (textbook-rag-agent report)
    summary.json    the same numbers, for scripts
Each step reads the previous step's file, so a step can be re-run alone, and
an interrupted step continues where it stopped.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from textbook_rag_agent.evalset import EvalSetError, load_eval_set

DEFAULT_EVALS = Path("evals/questions.jsonl")
RESULTS = Path("results")


def _check_evals(path: Path) -> int:
    try:
        questions = load_eval_set(path)
    except EvalSetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    by_type = Counter(q.type.value for q in questions)
    by_lang = Counter(q.language for q in questions)
    print(f"{len(questions)} questions OK")
    print("  by type:     " + ", ".join(f"{k}={v}" for k, v in sorted(by_type.items())))
    print("  by language: " + ", ".join(f"{k}={v}" for k, v in sorted(by_lang.items())))
    return 0


def _llm(model_attr: str):
    # Imported here so `check-evals` and `report` work without an API key.
    from textbook_rag_agent.config import load_settings
    from textbook_rag_agent.llm import GeminiLLM

    s = load_settings()
    return s, GeminiLLM(
        api_key=s.gemini_api_key,
        model=getattr(s, model_attr),
        timeout_s=s.timeout_s,
        min_interval_s=s.min_interval_s,
    )


def _answer(args) -> int:
    from functools import partial

    from textbook_rag_agent.answer import answer_closed_book, answer_rag, run_answers
    from textbook_rag_agent.book import CONCEPTS_OF_BIOLOGY

    questions = load_eval_set(args.evals)[: args.limit]
    _, llm = _llm("answer_model")
    out = RESULTS / args.run / "answers.jsonl"
    retriever = None
    if args.mode in ("rag", "agent"):
        from textbook_rag_agent.index import Retriever

        cfg = _index_config(args.chunk_size, args.overlap, args.embedding_model)
        retriever = Retriever(cfg)
        if args.mode == "agent":
            from textbook_rag_agent.agent import pages_by_number, run_agent
            from textbook_rag_agent.book import read_pages

            answer = partial(
                run_agent,
                search=retriever.search,
                book=CONCEPTS_OF_BIOLOGY,
                pages=pages_by_number(read_pages(CONCEPTS_OF_BIOLOGY)),
                k=args.k,
                max_steps=args.max_steps,
                prefetch=not args.no_prefetch,
            )
            how = f"as an agent (max {args.max_steps} steps, search {cfg.name()})"
        else:
            answer = partial(
                answer_rag, search=retriever.search, book=CONCEPTS_OF_BIOLOGY, k=args.k
            )
            how = f"with top-{args.k} chunks from {cfg.name()}"
    else:
        answer = answer_closed_book
        how = "closed-book"
    print(f"answering {len(questions)} questions {how}, model {llm.model} -> {out}")
    try:
        answered, failed = run_answers(llm, questions, out, answer=answer)
    finally:
        if retriever is not None:
            retriever.close()
    print(f"done: {answered} new, {failed} failed" + (" (run again to retry)" if failed else ""))
    return 1 if failed else 0


def _judge(run: str, evals: Path) -> int:
    from textbook_rag_agent.judge import run_judging

    settings, llm = _llm("judge_model")
    answers = RESULTS / run / "answers.jsonl"
    if not answers.exists():
        print(f"error: {answers} not found; run `answer` first", file=sys.stderr)
        return 1
    out = RESULTS / run / "judged.jsonl"
    print(f"judging {answers} with {llm.model} -> {out}")
    judged, failed = run_judging(
        llm, load_eval_set(evals), answers, out, batch_size=settings.judge_batch_size
    )
    print(f"done: {judged} new, {failed} failed" + (" (run again to retry)" if failed else ""))
    return 1 if failed else 0


def _report(run: str) -> int:
    from textbook_rag_agent.judge import Judgement
    from textbook_rag_agent.report import summarize, to_markdown
    from textbook_rag_agent.results import read_records

    judged = RESULTS / run / "judged.jsonl"
    js = list(read_records(judged, Judgement))
    if not js:
        print(f"error: no judgements in {judged}; run `judge` first", file=sys.stderr)
        return 1
    from textbook_rag_agent.answer import AnswerRecord
    from textbook_rag_agent.report import agent_markdown, agent_stats

    s = summarize(run, js)
    md = to_markdown(s) + agent_markdown(
        agent_stats(list(read_records(RESULTS / run / "answers.jsonl", AnswerRecord)))
    )
    (RESULTS / run / "report.md").write_text(md, encoding="utf-8")
    (RESULTS / run / "summary.json").write_text(s.model_dump_json(indent=2) + "\n", "utf-8")
    print(md)
    return 0


def _index_config(size: int, overlap: int, model: str | None, prefixes: bool = True):
    from textbook_rag_agent.chunk import ChunkConfig
    from textbook_rag_agent.index import DEFAULT_EMBEDDING, IndexConfig

    return IndexConfig(
        embedding_model=model or DEFAULT_EMBEDDING,
        chunking=ChunkConfig(size=size, overlap=overlap),
        use_prefixes=prefixes,
    )


def _index(cfg) -> int:
    from textbook_rag_agent.book import CONCEPTS_OF_BIOLOGY, read_pages
    from textbook_rag_agent.chunk import chunk_pages
    from textbook_rag_agent.index import build_index

    pages = read_pages(CONCEPTS_OF_BIOLOGY)
    chunks = chunk_pages(pages, cfg.chunking)
    words = [len(c.text.split()) for c in chunks]
    print(f"{len(pages)} pages -> {len(chunks)} chunks ({min(words)}-{max(words)} words)")
    path = build_index(chunks, cfg)
    print(f"index saved to {path}")
    return 0


def _eval_retrieval(cfg, evals: Path, method: str = "dense") -> int:
    from textbook_rag_agent.book import CONCEPTS_OF_BIOLOGY, read_pages
    from textbook_rag_agent.chunk import chunk_pages
    from textbook_rag_agent.index import Retriever
    from textbook_rag_agent.keyword import BM25, hybrid
    from textbook_rag_agent.retrieval_eval import evaluate, report

    questions = load_eval_set(evals)
    bm25 = BM25(chunk_pages(read_pages(CONCEPTS_OF_BIOLOGY), cfg.chunking))
    if method == "bm25":
        name = f"bm25__{cfg.chunking.label()}"
        results = evaluate(bm25.search, questions)
    else:
        retriever = Retriever(cfg)
        try:
            search = hybrid(retriever.search, bm25) if method == "hybrid" else retriever.search
            results = evaluate(search, questions)
        finally:
            retriever.close()
        name = cfg.name() + ("__hybrid" if method == "hybrid" else "")
    out = RESULTS / "retrieval" / name
    out.mkdir(parents=True, exist_ok=True)
    md = report(name, results)
    (out / "report.md").write_text(md, encoding="utf-8")
    (out / "results.jsonl").write_text(
        "".join(r.model_dump_json() + "\n" for r in results), encoding="utf-8"
    )
    print(md)
    return 0


def _recheck_citations(run: str, evals: Path) -> int:
    from textbook_rag_agent.answer import AnswerRecord
    from textbook_rag_agent.judge import Judgement, recheck_citations
    from textbook_rag_agent.results import read_records

    path = RESULTS / run / "judged.jsonl"
    js = list(read_records(path, Judgement))
    answers = list(read_records(RESULTS / run / "answers.jsonl", AnswerRecord))
    new = recheck_citations(load_eval_set(evals), answers, js)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(j.model_dump_json() + "\n" for j in new), encoding="utf-8")
    tmp.replace(path)  # atomic: never leaves a half-written file
    changed = sum(a != b for a, b in zip(js, new, strict=True))
    print(f"{path}: {changed}/{len(new)} judgements updated (verdicts unchanged)")
    return 0


CALIBRATION = Path("evals/judge-calibration")
CALIBRATION_RUNS = ("baseline", "rag-v1", "rag-v2")


def _calibrate_make(size: int, evals: Path) -> int:
    from textbook_rag_agent.answer import AnswerRecord
    from textbook_rag_agent.calibration import Candidate, make_sheet, sample
    from textbook_rag_agent.judge import Judgement
    from textbook_rag_agent.results import read_records

    sheet_path = CALIBRATION / "labels.md"
    if sheet_path.exists():
        print(f"error: {sheet_path} exists; it may hold your labels. Delete it first.")
        return 1
    questions = {q.id: q for q in load_eval_set(evals)}
    cands = []
    for run in CALIBRATION_RUNS:
        answers = {a.id: a for a in read_records(RESULTS / run / "answers.jsonl", AnswerRecord)}
        for j in read_records(RESULTS / run / "judged.jsonl", Judgement):
            cands.append(
                Candidate(run=run, question=questions[j.id], answer=answers[j.id], judgement=j)
            )
    picked = sample(cands, size)
    sheet, key = make_sheet(picked)
    CALIBRATION.mkdir(parents=True, exist_ok=True)
    sheet_path.write_text(sheet, encoding="utf-8")
    (CALIBRATION / "key.jsonl").write_text(
        "".join(k.model_dump_json() + "\n" for k in key), encoding="utf-8"
    )
    print(f"{len(picked)} items from {len(cands)} judged answers -> {sheet_path}")
    return 0


def _calibrate_score() -> int:
    from textbook_rag_agent.calibration import KeyEntry, agreement, parse_sheet, to_markdown
    from textbook_rag_agent.judge import Judgement
    from textbook_rag_agent.results import read_records

    labels = parse_sheet((CALIBRATION / "labels.md").read_text(encoding="utf-8"))
    key = {k.item: k for k in read_records(CALIBRATION / "key.jsonl", KeyEntry)}
    judged = {
        (run, j.id): j
        for run in CALIBRATION_RUNS
        for j in read_records(RESULTS / run / "judged.jsonl", Judgement)
    }
    a = agreement(labels, key, judged)
    md = to_markdown(a)
    (CALIBRATION / "report.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def _eval_cache() -> int:
    from textbook_rag_agent.cache_eval import PAIRS, read_pairs, score, to_markdown
    from textbook_rag_agent.index import DEFAULT_EMBEDDING, PREFIXES, SIMILARITY_PREFIXES, Embedder

    pairs = read_pairs()
    emb = Embedder(DEFAULT_EMBEDDING)
    prefixes = {
        "similarity (chosen)": SIMILARITY_PREFIXES[DEFAULT_EMBEDDING],
        "search": PREFIXES[DEFAULT_EMBEDDING][0],
        "none": "",
    }
    results = [
        score(pairs, lambda t, pre=pre: emb.embed(t, pre), label) for label, pre in prefixes.items()
    ]
    md = to_markdown(results)
    (PAIRS.parent / "report.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="textbook-rag-agent")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check-evals", help="validate an eval set and print its make-up")
    p.add_argument("path", type=Path, nargs="?", default=DEFAULT_EVALS)

    p = sub.add_parser("answer", help="answer the eval questions")
    p.add_argument("--run", required=True, help="run name, e.g. baseline")
    p.add_argument("--mode", choices=["closed-book", "rag", "agent"], default="closed-book")
    p.add_argument("--max-steps", type=int, default=6, help="agent: tool calls before forcing")
    p.add_argument(
        "--no-prefetch", action="store_true", help="agent: start with no excerpts (agent-v1 setup)"
    )
    p.add_argument("--k", type=int, default=5, help="rag: chunks given to the model")
    p.add_argument("--chunk-size", type=int, default=200, help="rag: index chunk size")
    p.add_argument("--overlap", type=int, default=50, help="rag: index chunk overlap")
    p.add_argument("--embedding-model", help="rag: index embedding model")
    p.add_argument("--evals", type=Path, default=DEFAULT_EVALS)
    p.add_argument("--limit", type=int, help="only the first N questions (for a quick try)")

    p = sub.add_parser("judge", help="score a run's answers with the LLM judge")
    p.add_argument("--run", required=True)
    p.add_argument("--evals", type=Path, default=DEFAULT_EVALS)

    p = sub.add_parser("report", help="print and save a run's results table")
    p.add_argument("--run", required=True)

    for name, help_ in (
        ("index", "build the search index from the textbook"),
        ("eval-retrieval", "score search alone (no LLM) against the eval set"),
    ):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--chunk-size", type=int, default=200, help="words per chunk")
        p.add_argument("--overlap", type=int, default=50, help="words shared between chunks")
        p.add_argument("--embedding-model", help="fastembed model name")
        p.add_argument(
            "--no-prefixes", action="store_true", help="experiment: embed without model prefixes"
        )
        if name == "eval-retrieval":
            p.add_argument("--evals", type=Path, default=DEFAULT_EVALS)
            p.add_argument("--search", choices=["dense", "bm25", "hybrid"], default="dense")

    p = sub.add_parser("recheck-citations", help="recompute citation checks (no LLM)")
    p.add_argument("--run", required=True)
    p.add_argument("--evals", type=Path, default=DEFAULT_EVALS)

    p = sub.add_parser("calibrate", help="check the judge against human labels")
    p.add_argument("action", choices=["make", "score"])
    p.add_argument("--size", type=int, default=40, help="make: items to label")
    p.add_argument("--evals", type=Path, default=DEFAULT_EVALS)

    sub.add_parser("eval-cache", help="measure the answer cache's similarity threshold")

    args = parser.parse_args(argv)
    try:
        if args.command == "check-evals":
            return _check_evals(args.path)
        if args.command == "answer":
            return _answer(args)
        if args.command == "judge":
            return _judge(args.run, args.evals)
        if args.command == "report":
            return _report(args.run)
        if args.command == "recheck-citations":
            return _recheck_citations(args.run, args.evals)
        if args.command == "eval-cache":
            return _eval_cache()
        if args.command == "calibrate":
            if args.action == "make":
                return _calibrate_make(args.size, args.evals)
            return _calibrate_score()
        if args.command in ("index", "eval-retrieval"):
            cfg = _index_config(
                args.chunk_size, args.overlap, args.embedding_model, not args.no_prefixes
            )
            if args.command == "index":
                return _index(cfg)
            return _eval_retrieval(cfg, args.evals, args.search)
    except Exception as e:
        from textbook_rag_agent.book import BookError
        from textbook_rag_agent.config import ConfigError

        if isinstance(e, ConfigError | EvalSetError | BookError | FileNotFoundError | ValueError):
            print(f"error: {e}", file=sys.stderr)
            return 1
        raise
    return 2  # unreachable: argparse rejects unknown commands


if __name__ == "__main__":
    raise SystemExit(main())
