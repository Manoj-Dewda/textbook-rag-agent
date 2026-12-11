# Data

Textbook PDFs are **not** stored in this repo. Each user downloads them from the
publisher.

- `data/raw/`: the downloaded PDF (git-ignored).
- `data/index/`: the search index built from it (git-ignored; rebuild any time).

## The textbook

**Concepts of Biology**, OpenStax, Rice University.
License: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
Book page: https://openstax.org/details/books/concepts-biology

Used: Chapter 3, *Cell Structure and Function* (PDF pages 71–103), and Chapter 5,
*Photosynthesis* (PDF pages 131–147). Why this book:
[decision 0002](../docs/decisions/0002-openly-licensed-textbook.md).

## Download

```bash
curl -L -o data/raw/concepts-of-biology.pdf \
  "https://assets.openstax.org/oscms-prodcms/media/documents/Concepts-Biology_-_WEB.pdf"
echo "da0ffc8585e172f04eb0abb08949087baf85cc229ef2736ef06e5aa17094b1f6  data/raw/concepts-of-biology.pdf" \
  | sha256sum --check
```

The checksum makes sure everyone indexes the exact same file. If OpenStax
publishes a new edition, the check fails; page numbers in
`evals/questions.jsonl` must then be checked again before updating it.

## Page numbers

All page numbers in this project are **PDF page numbers** (1-based).
Printed page = PDF page − 14.

## Attribution

Textbook content © OpenStax, licensed under CC BY-NC-SA 4.0. Access for free at
openstax.org. This project is non-commercial and does not modify or
redistribute the book.
