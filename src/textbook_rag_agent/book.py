"""The textbook: where it is, which pages we use, and how to read them."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf


@dataclass(frozen=True)
class Chapter:
    number: str
    title: str
    first_page: int  # PDF page numbers, 1-based, inclusive
    last_page: int


@dataclass(frozen=True)
class Book:
    id: str
    title: str
    pdf: Path
    sha256: str
    page_offset: int  # printed page = PDF page - page_offset
    chapters: tuple[Chapter, ...]

    def printed_page(self, pdf_page: int) -> int:
        return pdf_page - self.page_offset


# Body pages only. The end-of-chapter pages (key terms, summary, review
# questions) are left out: review questions match student questions word for
# word without containing the answer. See docs/decisions/0004.
CONCEPTS_OF_BIOLOGY = Book(
    id="concepts-of-biology",
    title="Concepts of Biology (OpenStax)",
    pdf=Path("data/raw/concepts-of-biology.pdf"),
    sha256="da0ffc8585e172f04eb0abb08949087baf85cc229ef2736ef06e5aa17094b1f6",
    page_offset=14,
    chapters=(
        Chapter("3", "Cell Structure and Function", 71, 98),
        Chapter("5", "Photosynthesis", 131, 144),
    ),
)


@dataclass(frozen=True)
class Page:
    book: str
    chapter: str
    page: int  # PDF page number
    text: str


class BookError(RuntimeError):
    pass


def verify(book: Book) -> None:
    if not book.pdf.exists():
        raise BookError(f"{book.pdf} not found. Download it: see data/README.md")
    digest = hashlib.sha256(book.pdf.read_bytes()).hexdigest()
    if digest != book.sha256:
        raise BookError(
            f"{book.pdf} is a different file than expected (sha256 {digest[:12]}...). "
            "Page numbers in the eval set may not match it; see data/README.md."
        )


# Lines that repeat on every page and carry no content.
_NOISE = [
    re.compile(r"^\s*\d+\s*$"),  # page number on its own line
    re.compile(r"^\s*Access for free at openstax\.org\s*$"),
    re.compile(r"^\s*CHAPTER OUTLINE\s*$"),
    # Running headers like "3 • Cell Structure and Function" or
    # "3.1 • How Cells Are Studied", sometimes with the page number attached.
    re.compile(r"^\s*(\d+\s+)?\d+(\.\d+)?\s+•\s+.{1,80}?(\s+\d+)?\s*$"),
]


def clean(text: str) -> str:
    lines = [ln for ln in text.splitlines() if not any(p.match(ln) for p in _NOISE)]
    # The PDF breaks lines at the page width; join them back into running
    # text. A line ending in "-" is re-joined without a space, keeping the
    # hyphen: in this book every such case is a real compound word
    # ("membrane-\nbound", "light-\ndependent"); it never splits plain words.
    out = ""
    for ln in (ln.strip() for ln in lines):
        if not ln:
            continue
        if out.endswith("-") and ln[:1].islower():
            out += ln
        else:
            out += (" " if out else "") + ln
    return out


def read_pages(book: Book) -> list[Page]:
    verify(book)
    pages: list[Page] = []
    with pymupdf.open(book.pdf) as doc:
        for ch in book.chapters:
            for n in range(ch.first_page, ch.last_page + 1):
                text = clean(doc[n - 1].get_text())
                if text:
                    pages.append(Page(book.id, ch.number, n, text))
    return pages
