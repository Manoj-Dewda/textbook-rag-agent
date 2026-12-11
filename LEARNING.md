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
