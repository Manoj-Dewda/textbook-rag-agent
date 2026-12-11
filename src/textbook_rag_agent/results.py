"""Reading and writing run results as JSONL, one record per line.

Records are appended one at a time and flushed, so a run that stops halfway
(quota, network, Ctrl+C) keeps everything it finished. Running it again
skips ids that are already saved: you never pay twice for the same answer.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel


def append_record(path: Path, record: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json() + "\n")
        f.flush()


def read_records[T: BaseModel](path: Path, cls: type[T]) -> Iterator[T]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield cls.model_validate_json(line)


def saved_ids(path: Path, cls: type[BaseModel]) -> set[str]:
    return {r.id for r in read_records(path, cls)}  # type: ignore[attr-defined]
