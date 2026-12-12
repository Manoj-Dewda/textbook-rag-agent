import json
from pathlib import Path

import pytest

from textbook_rag_agent.cli import main
from textbook_rag_agent.evalset import EvalSetError, QuestionType, load_eval_set

SRC = {"book": "science-9", "chapter": "1", "page": 3}
SRC4 = {**SRC, "page": 4}
FACT_A = {"claim": "Water evaporates", "pages": [3]}
FACT_B = {"claim": "Vapour condenses", "pages": [3, 4]}


def _q(**overrides):
    q = {
        "id": "q1",
        "language": "en",
        "type": "factual",
        "question": "What is evaporation?",
        "reference_answer": "Liquid changing into vapour below its boiling point.",
        "sources": [SRC],
    }
    q.update(overrides)
    return q


def _write(tmp_path: Path, *rows, raw: str = "") -> Path:
    p = tmp_path / "q.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + raw, "utf-8")
    return p


def test_loads_valid_file_and_skips_blank_lines(tmp_path):
    p = _write(tmp_path, _q(), _q(id="q2", language="hi"), raw="\n\n")
    qs = load_eval_set(p)
    assert [q.id for q in qs] == ["q1", "q2"]
    assert qs[0].type is QuestionType.FACTUAL


@pytest.mark.parametrize("lang", ["en", "hi", "hi-Latn", "mai"])
def test_accepts_language_tags(tmp_path, lang):
    assert load_eval_set(_write(tmp_path, _q(language=lang)))[0].language == lang


@pytest.mark.parametrize("lang", ["EN", "hindi", "hi-latn", "hi_Latn", "hi-Latin"])
def test_rejects_bad_language_tags(tmp_path, lang):
    with pytest.raises(EvalSetError, match="language"):
        load_eval_set(_write(tmp_path, _q(language=lang)))


def test_unanswerable_needs_no_sources(tmp_path):
    p = _write(tmp_path, _q(type="unanswerable", sources=[]))
    assert load_eval_set(p)[0].sources == ()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"sources": []}, "needs at least one source"),
        ({"type": "unanswerable"}, "cannot have sources"),
        ({"type": "multi_hop"}, "two or more different sources"),
        ({"type": "multi_hop", "sources": [SRC, SRC]}, "two or more different sources"),
        ({"type": "guess"}, "type"),
        ({"id": "Bad ID"}, "id"),
        ({"surprise": 1}, "surprise"),  # typos in field names are caught
        ({"sources": [{**SRC, "page": 0}]}, "page"),
        ({"facts": [FACT_A, FACT_B]}, "only a multi_hop"),
        ({"type": "multi_hop", "sources": [SRC, SRC4], "facts": [FACT_A]}, "two or more facts"),
        (
            {
                "type": "multi_hop",
                "sources": [SRC, SRC4],
                "facts": [FACT_A, {**FACT_B, "pages": [9]}],
            },
            "must match source pages",
        ),
        (
            {
                "type": "multi_hop",
                "sources": [SRC, SRC4],
                "facts": [FACT_A, {**FACT_B, "pages": []}],
            },
            "pages",
        ),
    ],
)
def test_rejects_bad_question_and_names_the_line(tmp_path, overrides, message):
    p = _write(tmp_path, _q(id="ok"), _q(**overrides))
    with pytest.raises(EvalSetError, match=message) as e:
        load_eval_set(p)
    assert ":2:" in str(e.value)


def test_rejects_duplicate_id(tmp_path):
    p = _write(tmp_path, _q(), _q())
    with pytest.raises(EvalSetError, match=r"duplicate id 'q1' \(first used on line 1\)"):
        load_eval_set(p)


def test_rejects_bad_json(tmp_path):
    p = _write(tmp_path, _q(), raw="\n{not json")
    with pytest.raises(EvalSetError, match=":2:"):
        load_eval_set(p)


def test_rejects_empty_file(tmp_path):
    p = _write(tmp_path, raw="\n")
    with pytest.raises(EvalSetError, match="no questions"):
        load_eval_set(p)


def test_cli_reports_make_up(tmp_path, capsys):
    p = _write(tmp_path, _q(), _q(id="q2", language="hi", type="unanswerable", sources=[]))
    assert main(["check-evals", str(p)]) == 0
    out = capsys.readouterr().out
    assert "2 questions OK" in out
    assert "factual=1, unanswerable=1" in out
    assert "en=1, hi=1" in out


def test_cli_fails_on_bad_file(tmp_path, capsys):
    p = _write(tmp_path, _q(sources=[]))
    assert main(["check-evals", str(p)]) == 1
    assert "needs at least one source" in capsys.readouterr().err


def test_example_eval_file_is_valid():
    path = Path(__file__).parent.parent / "evals" / "questions.example.jsonl"
    assert len(load_eval_set(path)) >= 4


def test_page_groups_follow_the_question_type(tmp_path):
    rows = [
        _q(id="f", sources=[SRC, SRC4]),
        _q(id="m", type="multi_hop", sources=[SRC, SRC4]),
        _q(id="mf", type="multi_hop", sources=[SRC, SRC4], facts=[FACT_A, FACT_B]),
        _q(id="u", type="unanswerable", sources=[]),
    ]
    groups = {q.id: q.page_groups() for q in load_eval_set(_write(tmp_path, *rows))}
    assert groups == {
        "f": [{3, 4}],  # any page
        "m": [{3}, {4}],  # no facts: every page
        "mf": [{3}, {3, 4}],  # one page per fact
        "u": [],
    }


def test_real_eval_set_gives_every_multi_hop_question_facts():
    qs = load_eval_set(Path("evals/questions.jsonl"))
    multi = [q for q in qs if q.type is QuestionType.MULTI_HOP]
    assert multi and all(q.facts for q in multi)
