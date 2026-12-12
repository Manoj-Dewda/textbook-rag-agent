"""Checking the LLM judge against human labels.

1. `make_sheet` picks a sample of judged answers and writes a Markdown sheet for
   a person to label. The sheet is blind: it shows neither the judge's verdict
   nor which run produced the answer (those go in a separate key file).
2. The person fills in one label per item.
3. `agreement` compares the human labels with the judge's verdicts.

Sampling: every answer the judge did NOT call correct is included (these are
the rare, informative cases), then random correct ones fill the sample. The
order is shuffled so runs and verdicts are mixed.
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from textbook_rag_agent.answer import AnswerRecord
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.judge import Judgement, Verdict

LABELS = {
    "c": Verdict.CORRECT,
    "correct": Verdict.CORRECT,
    "p": Verdict.PARTIAL,
    "partial": Verdict.PARTIAL,
    "partially_correct": Verdict.PARTIAL,
    "i": Verdict.INCORRECT,
    "incorrect": Verdict.INCORRECT,
}
ORDER = (Verdict.CORRECT, Verdict.PARTIAL, Verdict.INCORRECT)


class KeyEntry(BaseModel):
    item: str  # "item-01"
    run: str
    id: str  # question id


class Candidate(BaseModel):
    run: str
    question: EvalQuestion
    answer: AnswerRecord
    judgement: Judgement


def sample(cands: Sequence[Candidate], size: int, seed: int = 7) -> list[Candidate]:
    rng = random.Random(seed)
    hard = [c for c in cands if c.judgement.verdict is not Verdict.CORRECT]
    easy = [c for c in cands if c.judgement.verdict is Verdict.CORRECT]
    picked = hard[:size] + rng.sample(easy, max(0, min(len(easy), size - len(hard))))
    rng.shuffle(picked)
    return picked


INSTRUCTIONS = """\
# Judge calibration: label each answer

For each item, read the question, the reference answer and the student-facing
answer, then replace the question mark on its `label:` line with one of:

- `c`: correct. It answers the question and agrees with the reference. Wording
  doesn't matter.
- `p`: partially correct. Right as far as it goes, but misses a key point, or
  mixes right with wrong.
- `i`: incorrect. Wrong, or doesn't answer the question.

Special rules (the same ones the judge gets):
- **Unanswerable** questions: the textbook doesn't cover them. Correct only if
  the answer says so; any other answer is incorrect.
- An answerable question answered with "the textbook doesn't give this" is
  incorrect.
- An answer in the wrong language or script is still judged on its content
  (script is checked separately).

Optional: add a reason after `note:`. Notes on disagreements are the most
useful part of this exercise.

You don't see the judge's verdict or which system wrote the answer, on
purpose. Don't open `key.jsonl` until you're done.
"""


def make_sheet(picked: Sequence[Candidate]) -> tuple[str, list[KeyEntry]]:
    parts = [INSTRUCTIONS]
    key = []
    for n, c in enumerate(picked, start=1):
        item = f"item-{n:02d}"
        q = c.question
        pages = ", ".join(str(s.page) for s in q.sources) or "none"
        parts.append(
            f"---\n\n## {item}\n\n"
            f"- **Type:** {q.type.value} · **Language:** {q.language} · "
            f"**Source pages (PDF):** {pages}\n"
            f"- **Question:** {q.question}\n"
            f"- **Reference:** {q.reference_answer}\n"
            f"- **Answer:** {c.answer.answer}\n\n"
            "label: ?\n"
            "note:\n"
        )
        key.append(KeyEntry(item=item, run=c.run, id=q.id))
    return "\n".join(parts), key


class SheetError(ValueError):
    pass


_ITEM = re.compile(r"^## (item-\d+)\s*$", re.M)
_LABEL = re.compile(r"^label:[ \t]*(.*?)[ \t]*$", re.M)
_NOTE = re.compile(r"^note:[ \t]*(.*?)[ \t]*$", re.M)


class HumanLabel(BaseModel):
    item: str
    verdict: Verdict
    note: str = ""


def parse_sheet(text: str) -> list[HumanLabel]:
    """Read the filled-in sheet. Raises SheetError listing every bad item."""
    heads = list(_ITEM.finditer(text))
    labels, problems = [], []
    for i, h in enumerate(heads):
        body = text[h.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        m = _LABEL.search(body)
        raw = (m.group(1) if m else "").lower()
        if raw not in LABELS:
            problems.append(f"{h.group(1)}: label is {raw or 'missing'!r}, expected c, p or i")
            continue
        note = _NOTE.search(body)
        labels.append(
            HumanLabel(item=h.group(1), verdict=LABELS[raw], note=note.group(1) if note else "")
        )
    if not heads:
        problems.append("no items found")
    if problems:
        more = f"; and {len(problems) - 3} more" if len(problems) > 3 else ""
        raise SheetError("; ".join(problems[:3]) + more)
    return labels


class Agreement(BaseModel):
    n: int
    agree: int
    kappa: float
    # confusion[human][judge] = count
    confusion: dict[str, dict[str, int]]
    disagreements: list[dict[str, str]]

    @property
    def rate(self) -> float:
        return self.agree / self.n if self.n else 0.0


def cohens_kappa(pairs: Sequence[tuple[Verdict, Verdict]]) -> float:
    """Agreement corrected for chance: (observed - expected) / (1 - expected).

    1 = perfect, 0 = no better than two raters guessing with the same label
    frequencies, below 0 = worse than chance.
    """
    n = len(pairs)
    if n == 0:
        return 0.0
    observed = sum(a is b for a, b in pairs) / n
    expected = sum(
        (sum(a is v for a, _ in pairs) / n) * (sum(b is v for _, b in pairs) / n) for v in ORDER
    )
    if expected == 1:
        return 1.0  # both raters used one label throughout and agree
    return (observed - expected) / (1 - expected)


def agreement(
    human: Sequence[HumanLabel],
    key: Mapping[str, KeyEntry],
    judged: Mapping[tuple[str, str], Judgement],
) -> Agreement:
    pairs, rows = [], []
    confusion = {h.value: {j.value: 0 for j in ORDER} for h in ORDER}
    for lab in human:
        k = key[lab.item]
        j = judged[(k.run, k.id)]
        pairs.append((lab.verdict, j.verdict))
        confusion[lab.verdict.value][j.verdict.value] += 1
        if lab.verdict is not j.verdict:
            rows.append(
                {
                    "item": lab.item,
                    "run": k.run,
                    "id": k.id,
                    "human": lab.verdict.value,
                    "judge": j.verdict.value,
                    "human_note": lab.note,
                    "judge_reason": j.reason,
                }
            )
    return Agreement(
        n=len(pairs),
        agree=sum(a is b for a, b in pairs),
        kappa=round(cohens_kappa(pairs), 3),
        confusion=confusion,
        disagreements=rows,
    )


def to_markdown(a: Agreement) -> str:
    lines = [
        "# Judge vs human labels",
        "",
        f"- Items: {a.n}",
        f"- Agreement: **{a.agree}/{a.n} ({a.rate:.0%})**",
        f"- Cohen's kappa: **{a.kappa:.2f}** (1 = perfect, 0 = chance level)",
        "",
        "Rows: human label. Columns: judge verdict.",
        "",
        "| human \\ judge | " + " | ".join(v.value for v in ORDER) + " |",
        "|---|" + "---|" * len(ORDER),
    ]
    for h in ORDER:
        row = a.confusion[h.value]
        lines.append(f"| **{h.value}** | " + " | ".join(str(row[j.value]) for j in ORDER) + " |")
    lines += ["", "## Disagreements", ""]
    if not a.disagreements:
        lines.append("None.")
    for d in a.disagreements:
        lines += [
            f"### {d['item']} · `{d['run']}` · `{d['id']}`",
            "",
            f"- Human: **{d['human']}**" + (f": {d['human_note']}" if d["human_note"] else ""),
            f"- Judge: **{d['judge']}**: {d['judge_reason']}",
            "",
        ]
    return "\n".join(lines)
