"""Command line entry point. Grows a subcommand per phase."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from textbook_rag_agent.evalset import EvalSetError, load_eval_set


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="textbook-rag-agent")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check-evals", help="validate an eval set and print its make-up")
    p.add_argument("path", type=Path, nargs="?", default=Path("evals/questions.jsonl"))

    args = parser.parse_args(argv)
    if args.command == "check-evals":
        return _check_evals(args.path)
    return 2  # unreachable: argparse rejects unknown commands


if __name__ == "__main__":
    raise SystemExit(main())
