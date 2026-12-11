# 0002: Use an openly licensed textbook (OpenStax), not NCERT

- **Status:** accepted
- **Date:** 2026-12-11

## Context

The project needs a real textbook to answer from. NCERT books were the first
choice: they are what Indian students use, and they exist in English and Hindi.

NCERT's copyright notice allows downloading the books for use as textbooks or
for reference, but states that using them in digital content packages or
software is strictly prohibited, and that no website or online service may host
them. A June 2026 NCERT press release adds that unauthorised digital circulation
is punishable under the Copyright Act, 1957. This project is software that
indexes the book, and it is meant to be shown publicly. In addition, the Class 9
Science book was replaced in 2026-27 by a new book (*Exploration*), whose
details were not yet consistent across sources.

## Decision

Use **OpenStax *Concepts of Biology*** (Rice University), licensed **CC BY-NC-SA
4.0** (non-commercial use and adaptation allowed, with attribution, and
adaptations shared under the same license). Index only:

- Chapter 3, Cell Structure and Function (PDF pages 71–103)
- Chapter 5, Photosynthesis (PDF pages 131–147)

These overlap with Indian Class 9 ("The Fundamental Unit of Life") and Class 10
("Life Processes") topics. Indian-language support is tested by asking
questions in **Hindi and Hinglish about the English text** (cross-lingual
retrieval), which matches how many Hindi-medium students study from English
material.

## Details that affect scoring

- **Page numbers are PDF page numbers** (1-based), because that is what the
  code sees. Printed page = PDF page − 14.
- **Answers that appear on more than one page:** for factual and conceptual
  questions, finding any listed page counts. For multi-hop questions, all
  listed pages are needed.
- **End-of-chapter pages** (key terms, summary, review questions) repeat facts
  from the body. Whether to index them is decided in phase 2; until then, eval
  sources point to body pages.

## Consequences

- The project can be published and demoed without licensing risk, as long as it
  stays non-commercial and credits OpenStax.
- The book is not redistributed in the repo: each user downloads it
  ([data/README.md](../../data/README.md)), and its checksum is verified.
- The textbook is American and college-introductory, so some examples are not
  Indian. A Hindi translation of a chapter is allowed by the license (as a
  share-alike adaptation), and is an option for phase 6.
- If NCERT later grants written permission, its books can be added as a second
  source.

## Sources

- NCERT copyright notice: https://ncert.nic.in/vocational.php
- NCERT press release: https://ncert.nic.in/pdf/announcement/notices/NCERT_Press_Release_book_sst.pdf
- Concepts of Biology license (book page): https://openstax.org/books/concepts-biology/pages/1-introduction
- OpenStax catalog API (license name, version and PDF link): https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&slug=concepts-biology&fields=title,license_name,license_version,high_resolution_pdf_url
