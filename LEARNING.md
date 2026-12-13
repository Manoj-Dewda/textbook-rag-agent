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

---

## Phase 3: better search, then RAG v2

### Retrieval experiments

Eight setups measured with `eval-retrieval` (free, seconds each). Full table
and reasoning: [decision 0006](docs/decisions/0006-embedding-model.md).
Winner: `embeddinggemma-300m` with its query/passage prefixes. The right page
now comes first for 73% of questions (was 42%), Hindi 67% (was 0%).

Lessons:
- **The embedding model was the biggest lever.** No prompt change could have
  fixed Hindi search.
- **Read the model card, then read the library source.** The prefixes are
  documented but fastembed doesn't add them; only its source showed that.
- **Hybrid search (BM25 + embeddings, merged by RRF) helps a weak model, not a
  strong one.** Keyword search can't match Hindi questions to English text.

### Two prompt fixes

- **Page markers inside excerpts** (`[p. 71] … [p. 72] …`), so the model sees
  which sentence is on which page. The embedded text is unchanged: search
  scores stayed identical, which proves the change only affects the model.
- **Explicit script instruction** in the RAG prompt (not the system prompt, so
  the baseline comparison stays fair).

### Results

| | closed-book | RAG v1 | **RAG v2** |
|---|---|---|---|
| Accuracy | 91% | 85% | **96%** |
| Wrongly declined answerable questions | 2/33 | 3/33 | **0/33** |
| Hindi answers in the right script | most | 4/11 | **10/11** |
| Needed page in the excerpts | n/a | 26/33 | **32/33** |
| Cited the right pages | impossible | 18/33 | **25/33** |
| Invented citations | n/a | 0/40 | **0/40** |
| Median latency | 2.7 s | 1.1 s | 1.3 s |

The gap from RAG v1 to v2 is 11 points, about 4–5 questions; from closed-book
it's 2 questions, which is within noise for 40 questions. The difference
that matters isn't the score: **every RAG v2 answer points to a page a student
can check, and none points to a page it wasn't given.**

### Reading the 8 citation misses (checked against the book text)

- **3 multi-hop answers cited only one of the two needed pages.** The answer was
  right; the citation was incomplete.
- **3 cited a neighbouring page** (e.g. the inputs of photosynthesis are on
  PDF p. 133; the model cited 132). Genuine errors.
- **1 was our answer key being too narrow:** thylakoids are described on both
  p. 84 and p. 134; the model cited 134, the key only lists 84.
- **1 trap question:** "Who first discovered photosynthesis?" The book doesn't
  say, but it names who discovered the *two-stage process*. The model reported
  that fact accurately instead of saying the book doesn't answer the question
  asked. The judge marked it incorrect. A close call, saved for judge calibration
  in phase 4.

Also: one question failed on a dropped connection. The SDK retries HTTP error
codes but not "server hung up", so `generate()` now retries those twice.

### Interview questions

- **How did you pick an embedding model?**
  Measured 5 models and 3 search setups on the same labelled questions with
  hit@k and MRR, before spending any LLM calls; picked by data and wrote the
  decision down with the alternatives.
- **What is hybrid search, and did you use it?**
  Keyword (BM25) and embedding search merged by Reciprocal Rank Fusion. I built
  and measured it: it helped a weak model by 10 points but added nothing to the
  strong one, so it's off. Measured, not assumed.
- **Why is your accuracy number not the whole story?**
  With 40 questions, one is 2.5 points. I report the noise, and I check
  failures by hand: one "wrong citation" was actually my answer key being too
  narrow.

---

## Phase 4: checking the judge

### Method

40 judged answers from three runs, sampled to include every answer the judge
did not call correct (14), plus 26 random correct ones. Labelled blind: no
judge verdict, no run name. Compared with Cohen's kappa as well as plain
agreement, because on mostly-correct data a judge that always says "correct"
agrees often and is useless (kappa = 0).

### Round 1: 65% agreement, kappa 0.29 ([original labels](evals/judge-calibration/labels-original.md))

Reading all 14 disagreements showed the low score was mostly about the rules,
not the judge:
- **6 used a different rule for questions the book doesn't answer:** the labels
  rewarded answering from general knowledge or the web. That's a product
  decision, settled in [decision 0007](docs/decisions/0007-textbook-only-answers.md):
  textbook only.
- **6 were answers that read well but miss what the question asks** (e.g. "what
  does each organelle do?" answered for only one). The judge marked these
  partially correct, which the rules support.
- 1 likely labelling slip, 1 partial vs incorrect close call.

### Round 2: 98% agreement, kappa 0.95, with a caveat

The disputed labels were revised to the agreed rules. **These revisions were
made while seeing the judge's verdicts, so they are not blind** and the 98%
overstates the judge. Each revised label is marked in
[labels.md](evals/judge-calibration/labels.md) with its reason and the
original label. The one remaining disagreement: an answer that falsely said
the book doesn't explain something, then answered the rest correctly; the
judge says incorrect, the label says half right.

What can honestly be claimed: under the agreed rules, the judge's verdicts
held up on every disputed item but one. A clean, independent number needs a
new blind batch labelled with the written rules (planned for agent answers).

### Interview questions

- **How do you know your LLM judge is any good?**
  Label a sample by hand, blind, and measure agreement and Cohen's kappa.
  Sample the rare verdicts on purpose, or the test barely exercises them.
- **Your humans and your judge disagree a lot. What now?**
  First check the humans agree on the rules. Here, most disagreement came from
  an unsettled product rule, not from the judge. Fix the labelling guide,
  then re-measure.
- **What's wrong with re-labelling after seeing the judge's answers?**
  It's anchored: the labeller tends toward the judge. Report it as adjudicated,
  not independent, and get a fresh blind sample for the real number.

---

## Phase 5 (in progress): the agent

### First results (30 of 40 judged; judge quota ran out)

On the same 30 questions: closed-book 92%, RAG v2 98%, agent 95%. The gap
is one question: noise. The agent uses about 3× the input tokens of RAG v2.
On this benchmark, the simpler pipeline is the better default.

### Reading the traces

- **Stomata question: the model had the facts but wouldn't combine them.**
  The agent's second search returned "CO2 enters the leaf through the
  stomata ... the site of the Calvin cycle". The book never states the
  consequence in one sentence, and the strict "no general knowledge" rule
  made the model refuse to reason. Fix: an explicit rule that combining facts
  stated in the excerpts is allowed. Retested once: it now reasons to "less
  CO2 reaches photosynthesis". One question is an anecdote; the full run
  decides.
- **Dog chromosome question: the agent did what decision 0007 asks** (says
  the book doesn't give it, points to the numbers it does give), and the
  citation metric marked it wrong. The metric was out of date with the
  decision; fixed, and stored checks recomputed with `recheck-citations`
  (no LLM, verdicts unchanged).
- **Eval-set lesson:** that stomata question copies a question printed in
  the textbook, so search finds the question instead of the answer.

### A mistake worth remembering: test leakage

The first fix put the stomata eval question into the agent prompt as an
example. That's leakage: a prompt tuned on a test question makes the score
on that question meaningless. Replaced with a general rule, no eval
question in any prompt. Rule: **never tune on the test set; if you must
iterate, hold out questions you don't look at.**

### Interview questions

- **Your agent didn't beat plain RAG. Was it a waste?**
  No: it was measured, so the decision is evidence-based. Plain RAG stays the
  default; the agent earns its cost where one search can't work (questions
  spanning distant pages, follow-up questions, extra tools).
- **What is test-set leakage, and how did it happen to you?**
  Using a test question to shape the system. I used one as a prompt
  example while debugging; caught it and replaced it with a general rule.

### Agent v2: start from the RAG excerpts (accuracy judged below)

After an independent review (7 bugs fixed: stats miscount, missing call ids,
history corruption on a failed request, no retry for an empty turn, and
edge cases), agent v2 starts from the same top-5 excerpts as RAG and only
searches further when they fall short.

| | RAG v2 | agent v1 | agent v2 |
|---|---|---|---|
| LLM calls per question | 1 | 2.5 | **1.45** |
| Median latency | 1.33 s | 1.56 s | **1.09 s** |
| Input tokens per question | **1,657** | 4,470 | 4,166 |
| Needed page found | 32/33 | 32/33 | 32/33 |
| Cited the right pages | 25/33 | 26/33 | 25/33 |
| Multi-hop: cited all needed pages | 3/7 | 3/7 | 3/7 |
| Right script | 39/40 | 39/40 | **40/40** |
| Invented citations | 0 | 0 | 0 |

- Prefetch cut LLM calls by 42%: most questions are now answered in one step.
- **Tokens stay ~2.5× RAG's even at ~1 call**, because every agent call also
  carries the tool declarations and the longer agent instructions. Cost isn't
  only the number of calls.
- Multi-hop citation completeness didn't move in any version: the model cites
  the page of its main fact, not every page it combined. That's the next
  thing to fix, measured on its own.
- Accuracy needs the judge, whose daily quota is used up. No further prompt
  changes until it's measured.

### Agent v1: all 40 judged

| | Correct | Partly | Incorrect |
|---|---|---|---|
| Closed book | 36 | 1 | 3 |
| RAG v2 | **38** | 1 | 1 |
| Agent v1 | 37 | 1 | 2 |

Agent v1 and RAG v2 differ on only two questions, both in agent v1's
disfavour:
- `hi-c-stomata-closed`: RAG v2 partly right, agent v1 wrong. This is the
  reasoning-across-pages question that agent v2's prompt rule targets.
- `hi-m-atp-nadph-use`: agent v1 left out RuBP regeneration.

Both failed `hi-u-photosynthesis-discoverer`, an unanswerable question.
Each one named a scientist the book mentions instead of saying the book
doesn't say who discovered photosynthesis first. "Related page, wrong
claim" is a separate failure from inventing a citation, and the citation
checks can't catch it. Only the judge does.

With one question per point, two questions is within noise. **On this eval
set, agent v1 bought nothing over RAG and cost 2.5× the calls.** Agent v2 is
judged next.

### The multi-hop citation score was a broken ruler ([decision 0008](docs/decisions/0008-multi-hop-facts.md))

"Cited all needed pages" was 3/7 for every version, so it looked like a
stubborn model problem. Before changing any prompt, I read each miss
against the book:

| Question | Old rule required | Model cited | What the book shows |
|---|---|---|---|
| Chloroplast and the two stages | p. 84 + 135 | 134–135 | p. 135 alone states all of it |
| ATP in two organelles | p. 97 + 140 | 140 | p. 140 covers both: "just as in the mitochondrion" |
| Where oxygen comes from | p. 135 + 138 | 138 | p. 138 alone supports the answer given |
| Nucleus makes ribosomes | p. 80 + 83 | 80 | "Ribosomes make proteins" isn't on p. 80: **a real miss** |

Textbooks repeat facts, so "cite these exact pages" penalised supported
answers. Now each multi-hop question lists its facts and every page that
states each one; a citation passes when every fact has one of its pages.

Rechecked, no API calls:

| | Found the pages | Cited the right pages | Multi-hop cited (old rule) |
|---|---|---|---|
| RAG v1 | 28/33 | 21/33 | 4/7 (1/7) |
| RAG v2 | 33/33 | 28/33 | 6/7 (3/7) |
| Agent v1 | 33/33 | **30/33** | **7/7** (3/7) |
| Agent v2 | 33/33 | 27/33 | 5/7 (3/7) |

What the fixed ruler shows, which the broken one hid:
- **Agent v1 cites best.** It searches once per part of the question, so
  each fact arrives with its own page. Agent v2 starts from the RAG excerpts
  and rarely searches again: cheaper (1.45 calls instead of 2.5), but it
  cites less completely (5/7 instead of 7/7). **Prefetch traded citation
  completeness for cost.** The old metric couldn't show this trade-off,
  because every version scored 3/7.
- The one real RAG v2 miss (ribosomes) is small and specific: a fact used in
  the answer with no page cited for it.

Rules I kept, because the problem was found by looking at results: facts
come from the reference answers, pages only from reading the book's
sentences (not keyword hits), the same rule applies to every run, and it
went both ways (RuBP regeneration was missing and is now required).

**Lesson:** when a metric doesn't move no matter what you change, suspect
the metric. This was the second eval bug found by reading failures (the
stomata question was the first).

### Interview questions

- *Your metric didn't move across three versions. What did you do?*
  Read every failure against the source before changing the model. 3 of 4
  were label errors: the fact was on the cited page too.
- *Isn't changing labels after seeing results cheating?* It can be. So the
  fix used only the book text, applied to every run equally, was documented
  as a decision, and also made one label stricter.
- *Why did the cheaper agent cite worse?* Searching per sub-question brings
  a page for each fact. Starting from one shared top-5 makes the model reuse
  what it already has.

## Phase 8: from scripts to a running product

What was built: an HTTP API (`POST /ask`, `GET /health`), a one-file web
page, a Docker image, and a CI job that keeps the image building.

Decisions, each with its reason:

- **`create_app(answerer)` takes the answering function as an argument.**
  The server builds the real one (Gemini + index) once at startup, in the
  lifespan. Tests pass a fake, so the 10 API tests run in milliseconds with
  no key, no index and no network. This is dependency injection without a
  framework.
- **A `Question` protocol instead of `EvalQuestion`.** The answer code only
  needs `id` and `question`. A live question has no reference answer or
  source pages, and faking them would have been a lie in the types.
- **Plain `def` endpoints, not `async def`.** Gemini and Qdrant calls block.
  FastAPI runs plain endpoints in a thread pool. An `async def` with blocking
  calls inside would freeze the whole server, `/health` included.
- **A lock: one question at a time.** The free tier allows a few requests a
  minute. Stated plainly in the docs instead of pretending to scale.
- **Clean errors.** Quota used up → 503 "try again later". A failed model
  call → 502. Internal error text never reaches the user (a test checks it).
- **Model output is set with `textContent`, never `innerHTML`.** An answer
  is untrusted text; inserting it as HTML would let it run script (XSS).
- **The textbook, index and model aren't in the image.** The PDF's license
  doesn't allow redistribution, and the model cache is 3.6 GB. Compose
  mounts `./data` at run time. Image: 577 MB, mostly onnxruntime.
- **Two-stage build.** uv builds the environment; the final image has only
  Python and the `.venv`, and runs as a non-root user.
- **The demo examples aren't eval questions.** Vesicles, centrosomes and
  peroxisomes are in the book, but no eval question is about them. A demo
  that only shows eval questions shows the system at its best, which is
  test leakage in a different form.

Checked for real: the server and the container both answered live
questions. English RAG took 1.2 s. Hindi agent mode used 1 call, with the
answer in Devanagari. Hinglish RAG answered in Latin script.

### Interview questions

- *Why is your endpoint `def` and not `async def`?* The work inside blocks.
  `async def` only helps when every call inside awaits; otherwise it blocks
  the event loop for everyone.
- *How do you test an API that calls a paid LLM?* Inject the dependency.
  The app takes an answerer, and tests pass a fake one.
- *Why isn't the model in the Docker image?* License and size. Data is
  mounted as a volume; the image holds only code and dependencies.
- *What would you change to serve 1,000 users?* A paid model tier, no global
  lock, a proper vector database server instead of local files, request
  queuing and per-user rate limits, caching for repeated questions, and
  tracing.

### Agent v2 judged: a tie, so RAG stays the default ([decision 0009](docs/decisions/0009-rag-or-agent.md))

| | Correct | Partly | Incorrect | Accuracy | LLM calls | Input tokens |
|---|---|---|---|---|---|---|
| RAG v2 | 38 | 1 | 1 | 96% | **1** | **1,657** |
| Agent v1 | 37 | 1 | 2 | 94% | 2.5 | 4,470 |
| Agent v2 | 38 | 1 | 1 | 96% | 1.45 | 4,166 |

The rule was written before the judge ran: 2 or fewer correct answers apart
is a tie, and a tie goes to the cheaper mode. Agent v2 tied, so RAG v2 stays
the default.

Same score, but not the same questions:
- **Agent v2 fixed `hi-c-stomata-closed`**, the question its prompt rule
  was aimed at.
- **It "lost" `en-c-muscle-mitochondria`**, but the two answers are almost
  word for word the same and both leave out ATP. The judge called RAG's
  correct and the agent's partial. **That's judge noise on a borderline
  answer**, so one "win" for either side shouldn't count as evidence.

What I take from it: on single-textbook questions, one good search already
finds the page 33/33 times, so an agent has nothing left to fix. The agent
earns its cost when one search can't work: follow-ups, distant pages, more
tools.

**Interview questions**
- **Your agent didn't beat plain RAG. Was building it wasted?**
  No. It answered a question with a measured result: on this task, the extra
  calls buy nothing, so the product ships the cheaper mode. The agent stays
  behind a flag for the cases one search can't handle, and I can name those
  cases.
- **Why decide the rule before seeing the result?**
  After seeing the numbers, I could argue any result into "the agent is
  better". Setting the threshold and tie-breaker first is pre-registration,
  the same idea as in clinical trials.
- **Two near-identical answers got different verdicts. What does that tell
  you?**
  The judge has noise on borderline answers. A single-question difference
  isn't a signal. Fixes would be: judge each answer 3 times and take the
  majority, a stricter rubric for "partial", or more questions.

### Answer cache and quota protection ([decision 0010](docs/decisions/0010-answer-cache.md))

A public demo on 20 free requests a day breaks after a few visitors. Two
fixes: don't pay twice for the same question (a cache), and don't let anyone
spend everyone's budget (limits).

**Cache, in two layers.** An exact match on the normalised question, then
the closest earlier question by embedding. The embedding model already runs
locally for search, so the cache check costs no API calls.

**The threshold was measured, not guessed.** 35 new pairs (none from the
eval set): paraphrases that should match, and traps that must not
(negation, another organelle, another question about the same thing,
another language).

| Prefix | Worst trap | Threshold | False hits | Paraphrases matched |
|---|---|---|---|---|
| similarity | 0.940 | 0.950 | 0 | 10/16 |
| search | 0.927 | 0.940 | 0 | 9/16 |
| none | 0.906 | 0.920 | 0 | 6/16 |

What the measurement taught me:
- **Embeddings measure meaning, and that's the problem.** "What is the
  function of the centrosome?" vs "centrosome ka function kya hai?" scored
  0.949: same meaning, but each needs an answer in its own language. A
  script check can't separate them (both are Latin), so a language check
  (Hindi / Hinglish / English) runs before the similarity.
- **The heuristic had its own trap.** My first Hinglish word list included
  "me", which is also English: "Explain to me what vesicles do" would have
  been tagged Hinglish and could have got a Hinglish answer. Words that are
  also English are now left out, with a test.
- **Misses are cheap, false hits are not.** A miss costs one API call; a
  false hit is a confident wrong answer. So the threshold is set for zero
  false hits and catches only 10 of 16 paraphrases. That's the right side
  to err on.

**Versioned keys.** Each entry stores a hash of the model, prompts, tools,
index and book. Change any of them and old answers stop matching, so the
cache never needs a manual flush.

**Limits.** A daily budget counted in LLM calls (an agent answer can take
several), and a per-visitor limit. Cached answers skip both. A refused or
failed question gives the visitor's share back.

Live check: a new question took 1 call; the exact repeat and a paraphrase
(0.988) came from the cache with 0 calls; the same question in Hinglish was
correctly *not* matched; the visitor's 3rd live question was refused.

**Interview questions**
- **How would you cut LLM costs in production?**
  A semantic cache: reuse answers for questions close enough to earlier
  ones. The local embedding model makes the check free. The key detail is
  the threshold: measured on near-miss pairs, set for zero false hits.
- **What can go wrong with a semantic cache?**
  False hits: "What do X do?" vs "What do X *not* do?" are close in
  embedding space. Also answers in the wrong language, and stale answers
  after a prompt change. Fixes: a measured threshold, a language check,
  versioned keys, and showing the user which question was matched.
- **Why count the budget in LLM calls, not questions?**
  The quota is per request. An agent answer can take up to 6 calls, so
  counting questions would undercount.
- **Your per-visitor limit trusts X-Forwarded-For. Isn't that spoofable?**
  Yes. Faking it only gets a visitor around their own limit; the daily
  budget still caps the total, which is what protects the quota.
