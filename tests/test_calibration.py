import pytest

from textbook_rag_agent.answer import AnswerRecord, Mode
from textbook_rag_agent.calibration import (
    Candidate,
    HumanLabel,
    KeyEntry,
    SheetError,
    agreement,
    cohens_kappa,
    make_sheet,
    parse_sheet,
    sample,
    to_markdown,
)
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.judge import Judgement, Verdict

C, P, X = Verdict.CORRECT, Verdict.PARTIAL, Verdict.INCORRECT


def _cand(n, verdict, run="r"):
    q = EvalQuestion(
        id=f"q{n}",
        language="en",
        type="factual",
        question=f"Question number {n}?",
        reference_answer="ref",
        sources=[{"book": "b", "chapter": "3", "page": 80}],
    )
    a = AnswerRecord(
        id=q.id,
        mode=Mode.RAG,
        model="m",
        question=q.question,
        answer=f"answer {n}",
        latency_s=1,
        input_tokens=1,
        output_tokens=1,
        thinking_tokens=0,
    )
    j = Judgement(
        id=q.id,
        language="en",
        type="factual",
        judge_model="m",
        verdict=verdict,
        says_not_in_book=False,
        script_ok=True,
        reason=f"reason {n}",
        answer_latency_s=1,
        answer_tokens=1,
    )
    return Candidate(run=run, question=q, answer=a, judgement=j)


def test_sample_keeps_every_non_correct_answer():
    cands = [_cand(n, C) for n in range(20)] + [_cand(100, P), _cand(101, X)]
    picked = sample(cands, size=6)
    assert len(picked) == 6
    assert {"q100", "q101"} <= {c.question.id for c in picked}
    assert picked == sample(cands, size=6)  # same seed, same sample


def test_sheet_is_blind_and_round_trips():
    picked = [_cand(1, C, run="baseline"), _cand(2, X, run="rag-v2")]
    sheet, key = make_sheet(picked)
    assert "baseline" not in sheet and "rag-v2" not in sheet
    assert sheet.count("label: ?") == 2  # only in the items, never in the instructions
    assert "reason 1" not in sheet and "incorrect" not in sheet.split("---")[1]
    assert [(k.item, k.run, k.id) for k in key] == [
        ("item-01", "baseline", "q1"),
        ("item-02", "rag-v2", "q2"),
    ]
    filled = sheet.replace("label: ?", "label: c", 1).replace("label: ?", "label: Incorrect", 1)
    filled = filled.replace("note:\n", "note: wrong organelle\n", 1)
    labels = parse_sheet(filled)
    assert [(lab.item, lab.verdict) for lab in labels] == [("item-01", C), ("item-02", X)]
    assert labels[0].note == "wrong organelle"
    assert labels[1].note == ""


def test_parse_reports_every_unlabelled_item():
    sheet, _ = make_sheet([_cand(1, C), _cand(2, C)])
    with pytest.raises(SheetError, match=r"item-01: label is '\?'.*item-02"):
        parse_sheet(sheet)


@pytest.mark.parametrize(
    ("pairs", "expected"),
    [
        ([(C, C), (X, X), (P, P)], 1.0),
        # A judge that always says "correct" agrees 90% of the time, but
        # kappa shows it adds nothing.
        ([(C, C)] * 9 + [(X, C)], 0.0),
        ([(C, X), (X, C)], -1.0),
        ([(C, C), (C, C)], 1.0),
    ],
)
def test_cohens_kappa(pairs, expected):
    assert cohens_kappa(pairs) == pytest.approx(expected)


def test_agreement_and_report():
    picked = [_cand(1, C), _cand(2, C), _cand(3, X)]
    _, key = make_sheet(picked)
    human = [
        HumanLabel(item="item-01", verdict=C),
        HumanLabel(item="item-02", verdict=P, note="misses a step"),
        HumanLabel(item="item-03", verdict=X),
    ]
    judged = {(c.run, c.question.id): c.judgement for c in picked}
    a = agreement(human, {k.item: k for k in key}, judged)
    assert (a.n, a.agree) == (3, 2)
    assert a.confusion["partially_correct"]["correct"] == 1
    assert a.disagreements[0]["id"] == "q2"
    md = to_markdown(a)
    assert "**2/3 (67%)**" in md
    assert "Human: **partially_correct**: misses a step" in md
    assert "Judge: **correct**: reason 2" in md


def test_key_entry_fields():
    assert set(KeyEntry.model_fields) == {"item", "run", "id"}
