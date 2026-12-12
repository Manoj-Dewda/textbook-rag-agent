# Learning notes

What each phase taught, in plain words, and the interview questions it prepares
me for.

---

## Phase 0: What RAG is, and why we measure first

### RAG in one paragraph

An LLM only knows what it saw in training, so when asked about a specific
textbook it can produce a fluent answer that the book never says
(*hallucination*). **RAG (Retrieval-Augmented Generation)** changes the model's
job from *remembering* to *reading*: find the relevant passages
(**retrieval**), put them in the prompt (**augmentation**), and have the model
answer from them, with citations (**generation**).

### The two stages

- **Indexing (once):** split the book into **chunks** → turn each chunk into an
  **embedding** (numbers that capture meaning) → store them in a **vector
  database**.
- **Querying (every question):** embed the question → find the nearest chunks
  → send them with the question to the LLM.

### Why the eval set comes first

Each stage fails differently: bad chunks, missed search results, or a model
that ignores the text. If each question records **which pages hold the
answer**, retrieval can be scored on its own ("did search find page 9?"),
separately from the answer. Without that, a bad answer can't be traced to the
stage that caused it.

The four question types each catch a different failure:

| Type | Catches |
|---|---|
| factual | search missing a single fact |
| conceptual | answers that copy text without explaining |
| multi_hop | search that finds only one of the needed passages |
| unanswerable | a system that makes things up instead of saying "the book doesn't say" |

### Engineering habits in this phase

- **Validate strictly, fail loudly.** `load_eval_set` stops at the first bad
  line and names it. Skipping bad lines would quietly change what the scores
  mean.
- **`extra="forbid"`** in the Pydantic models catches typos in field names
  (`"refrence_answer"`) instead of ignoring them.
- **CI runs lint, format, tests and the eval check on every push**, so the main
  branch always works.

### Interview questions

- **What is RAG, and when would you use it instead of fine-tuning?**
  RAG when the knowledge is specific, changes, or must be cited: the model
  reads it at question time. Fine-tuning changes the model's behaviour or
  style, and is a poor way to add facts: it is expensive to update and can't
  cite a source.
- **Your RAG app gives a wrong answer. How do you debug it?**
  First check retrieval: were the right passages found? If not, it's a
  chunking or search problem. If they were found and the answer is still
  wrong, it's the prompt or the model. That's why my eval set records the
  source pages of each answer.
- **Why include unanswerable questions?**
  To measure whether the system admits it doesn't know. For students, a
  confident wrong answer is worse than "the textbook doesn't cover this."

---

## Phase 0, part 2: Choosing the data, and building the test set

### Check the license before you build

The first choice (NCERT) failed a license check: its terms prohibit using the
books inside software. Checking the license of a data source *before* building
on it is a standard industry step. Rebuilding on a different source later costs
far more. See [decision 0002](docs/decisions/0002-openly-licensed-textbook.md).

### What the test set looks like

40 questions from two chapters (cells; photosynthesis):

| | factual | conceptual | multi-hop | unanswerable |
|---|---|---|---|---|
| English (`en`) | 8 | 6 | 4 | 4 |
| Hindi (`hi`) | 4 | 3 | 2 | 2 |
| Hinglish (`hi-Latn`) | 3 | 2 | 1 | 1 |

- **`hi-Latn`** is the standard way (BCP 47) to say "Hindi written in Latin
  letters." Using a standard tag, not a made-up `"hinglish"`, means other
  tools understand it.
- **Cross-lingual retrieval:** Hindi questions, English book. Keyword search
  can't match "प्रकाश संश्लेषण" to "photosynthesis", since no words are shared.
  Only meaning-based search (embeddings) can. This is the hardest and most
  interesting part of our tests.
- **Trap questions:** "What is the chromosome number of a dog?" The book gives
  the number for humans and fruit flies on the same page, so search finds a
  page that *looks* relevant. A good system must still say "the book doesn't
  give this" instead of guessing.

### Page numbers: one fixed convention

The PDF's page 72 is printed as page 58. We store **PDF page numbers** because
that's what the code sees, and write the conversion down once (`data/README.md`).
Mixing conventions is a classic silent bug: every retrieval score would be
wrong and nothing would crash.

### "Any page" vs "all pages"

Some answers appear on two pages. For a factual question, finding *either* page
is a success; for a multi-hop question, *every* listed page is needed. This
rule is written in `evalset.py` so the scoring code in phase 2 follows it.

### How the test set was checked

1. Each question was written from the page text, with the page number.
2. A script checked that a key term from each answer appears on **every** cited
   page (0 misses).
3. For trap questions, a script checked that the answer is truly absent from
   both chapters.
4. Final check: a human reads each question against the book.

### Interview questions

- **How did you build your evaluation set?**
  By hand, from the textbook pages, with the source page of each answer, across
  four question types and three language forms. I verified it with scripts
  (each cited page contains the answer; trap answers are absent) and then read
  every question myself.
- **Why not generate eval questions with an LLM?**
  You can, to start, but then you're testing the model against its own
  assumptions. Hand-checked questions with page references are the ground truth
  everything else is measured against, so they have to be right.
- **What is cross-lingual retrieval, and why is it hard?**
  The question and the document are in different languages, so they share no
  words. Keyword search (like BM25) fails; you need embeddings that put the
  same meaning in different languages close together.

---

## Phase 1: The closed-book baseline

### What we measured

The same 40 questions, answered by `gemini-3.5-flash-lite` with **no textbook**,
graded by `gemini-3.5-flash` ([results](results/baseline/report.md)):

- **Accuracy 91%** (36 correct, 1 partial, 3 incorrect).
- Said "the book doesn't cover this" on **6 of 7** trap questions.

### Why the number is misleading

Reading the answers showed what accuracy hides:

1. **It guesses what the book covers.** It said the book doesn't give the human
   chromosome number; the book does (page 80). It can't know without the text.
2. **Trap questions were right partly by luck**: it refused questions that
   *sound* out of scope (dogs, auxin, wheat yield), not ones it checked.
3. **It invents its source**: "Textbook ke mutabiq..." followed by an answer
   that isn't in the book.
4. **Refusals came in English for Hindi questions.**

Lesson: **always read a sample of outputs, not just the score.** A modern LLM
already knows school biology, so the value of RAG here isn't mainly accuracy;
it's *verifiability*: answers tied to a page, and refusals based on what the
book actually says.

### Engineering lessons

- **Free-tier limits are per day and per model.** The first run died at 20
  requests. A daily limit and a per-minute limit both return HTTP 429 but need
  opposite handling: stop vs wait and retry. We parse the error to tell them
  apart ([decision 0005](docs/decisions/0005-free-tier-strategy.md)).
- **Batching**: when you pay per request, grade 10 answers per request.
  Validate that the reply has exactly the ids you sent.
- **Never mix models in one results file**; the code refuses.

### Interview questions

- **Your RAG system scores 91%, and so does the LLM without RAG. Is RAG useless?**
  Not necessarily. Check *what* it gets right: closed-book answers can't cite a
  page, can't know what the source covers, and invent "according to the
  textbook." Measure grounding and citations, not just accuracy.
- **How do you handle API rate limits?**
  Read the error: a short "retry in 4 s" means wait and retry with backoff; a
  daily quota means stop and resume later, keeping finished results on disk so
  nothing is paid for twice.

---

## Phase 2: RAG v1, and reading its failures

### Results ([report](results/rag-v1/report.md))

| | closed-book | RAG v1 |
|---|---|---|
| Accuracy | 91% | 85% |
| Trap questions: "the book doesn't say" | 6/7 (partly luck) | **7/7, with no citations** |
| Correct answers that cite the page | impossible | 18/33 |
| Invented citations | n/a | **0/40** |
| Median latency | 2.7 s | 1.1 s |

The accuracy difference is about 2 questions: within noise for 40 questions.
The important part is *why* answers fail.

### Failure analysis

1. **Search is the bottleneck: 6 of the 8 wrong answers had no right page in
   the excerpts.** When the page isn't there, the model obeys its rules and
   says "the textbook doesn't give this" (plant cell wall, fluid mosaic model,
   mitochondria in Hindi). Closed-book got these right from general knowledge.
   RAG trades "answers from memory" for "answers only from the book", so search
   must be good enough to make that trade worth it.
2. **Hindi answers came back in romanized Hindi** (4/11 in the right script).
   With English excerpts, the model drifts away from Devanagari. That's a prompt
   problem.
3. **Citations are off by one page.** A chunk crossing a page break was labelled
   "pp. 60-61", and the model cited the first page while the fact was on the
   second (cell-word cited 74, answer on 75). The fix is to mark page breaks
   *inside* the chunk text.

Every one of these points to a specific fix, measured in phase 3.

### Interview questions

- **Your RAG system scored lower than the plain LLM. What do you do?**
  Split failures by cause. Here 6 of 8 were retrieval misses, so the fix is
  search (better multilingual embeddings, translating the query, hybrid
  search), not the prompt or the model.
- **How do you make citations checkable?**
  Ask for them as structured output (a list of page numbers), not in free text,
  and verify them in code against the pages retrieved and the pages known to
  hold the answer.
