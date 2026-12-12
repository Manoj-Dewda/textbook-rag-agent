import pytest
from fakes import FakeChatLLM

from textbook_rag_agent.agent import AGENT_SYSTEM, TOOLS, run_agent
from textbook_rag_agent.answer import ANSWER_SYSTEM, Mode
from textbook_rag_agent.book import Book, Chapter
from textbook_rag_agent.chunk import Chunk
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.index import Hit
from textbook_rag_agent.judge import check_citations
from textbook_rag_agent.llm import LLMError

BOOK = Book(
    id="b",
    title="B",
    pdf=None,  # type: ignore[arg-type]
    sha256="",
    page_offset=14,
    chapters=(Chapter("3", "Cells", 71, 98),),
)
PAGES = {84: "Plant cell walls are made of cellulose.", 85: "Vacuoles store water."}
Q = EvalQuestion(
    id="q1",
    language="en",
    type="factual",
    question="What is a plant cell wall made of?",
    reference_answer="cellulose",
    sources=[{"book": "b", "chapter": "3", "page": 84}],
)


def _search(query, k):
    chunk = Chunk(id="b:3:0", book="b", chapter="3", pages=(84,), text="Cellulose walls.")
    return [Hit(chunk, 0.9)][:k]


def _run(script, prefetch=False, **kw):
    llm = FakeChatLLM(script)
    kw["prefetch"] = prefetch
    rec = run_agent(llm, Q, _search, BOOK, PAGES, **kw)
    return llm, rec


def test_search_then_answer():
    llm, rec = _run(
        [
            [("search_textbook", {"query": "plant cell wall"})],
            [("final_answer", {"answer": " Cellulose. ", "cited_pages": [70]})],
        ]
    )
    assert rec.mode is Mode.AGENT
    assert rec.answer == "Cellulose."
    assert rec.cited_pages == [84]  # printed 70 -> PDF 84
    assert rec.llm_calls == 2
    assert (rec.input_tokens, rec.output_tokens) == (200, 20)
    assert [s.tool for s in rec.steps] == ["search_textbook", "final_answer"]
    # The search result went back to the model, with printed page markers.
    ((name, payload),) = llm.chat.sent[1]["tool_results"]  # (ToolCall, result)
    assert name.name == "search_textbook"
    assert "[p. 70] Cellulose walls." in payload["result"]
    # Citation checks work on agent answers too.
    c = check_citations(Q, rec)
    assert (c.retrieved_ok, c.cited_ok, c.citations_in_excerpts) == (True, True, True)


def test_agent_shares_the_answer_rules_and_declares_three_tools():
    llm, _ = _run([[("final_answer", {"answer": "x", "cited_pages": []})]])
    assert llm.system == AGENT_SYSTEM and AGENT_SYSTEM.startswith(ANSWER_SYSTEM)
    assert [t.name for t in llm.tools] == ["search_textbook", "read_page", "final_answer"]
    assert TOOLS[1].parameters["required"] == ["page"]


def test_read_page_counts_as_seen_and_bad_page_is_an_error_not_a_crash():
    llm, rec = _run(
        [
            [("read_page", {"page": 999})],
            [("read_page", {"page": 71})],
            [("final_answer", {"answer": "Water.", "cited_pages": [71]})],
        ]
    )
    err = llm.chat.sent[1]["tool_results"][0][1]
    assert "page 999 is not available; pages 70-71" in err["error"]
    ok = llm.chat.sent[2]["tool_results"][0][1]
    assert ok["result"] == "[p. 71] Vacuoles store water."
    assert [s.ok for s in rec.steps] == [False, True, True]
    assert [c.pages for c in rec.retrieved] == [[85]]


def test_invalid_arguments_and_unknown_tools_go_back_to_the_model():
    llm, rec = _run(
        [
            [("search_textbook", {"query": ""}), ("delete_everything", {})],
            [("final_answer", {"answer": "", "cited_pages": []})],
            [("final_answer", {"answer": "Cellulose.", "cited_pages": []})],
        ]
    )
    errors = [r[1]["error"] for r in llm.chat.sent[1]["tool_results"]]
    assert "invalid arguments for search_textbook" in errors[0]
    assert "unknown tool 'delete_everything'" in errors[1]
    assert "invalid final_answer" in llm.chat.sent[2]["tool_results"][0][1]["error"]
    assert rec.answer == "Cellulose."
    assert rec.llm_calls == 3


def test_step_limit_forces_final_answer():
    search_forever = [[("search_textbook", {"query": "cell wall"})]] * 3
    llm, rec = _run(
        [*search_forever, [("final_answer", {"answer": "Cellulose.", "cited_pages": [70]})]],
        max_steps=3,
    )
    assert llm.chat.sent[-1]["only_tool"] == "final_answer"
    assert "Step limit" in llm.chat.sent[-1]["text"]
    assert all(s["only_tool"] is None for s in llm.chat.sent[:-1])
    assert rec.steps[-1].result == "(forced)"
    assert rec.llm_calls == 4


def test_forced_turn_gets_one_retry_then_fails():
    search = [("search_textbook", {"query": "cell wall"})]
    with pytest.raises(LLMError, match="no final answer after the step limit"):
        _run([search] * 4, max_steps=2)  # 2 rounds, forced turn, one retry


def test_forced_turn_retry_can_succeed_and_other_tools_are_refused():
    llm, rec = _run(
        [
            [("search_textbook", {"query": "a"})],
            [("search_textbook", {"query": "b"})],  # forced turn ignores the limit
            [("final_answer", {"answer": "Cellulose.", "cited_pages": [70]})],
        ],
        max_steps=1,
    )
    refused = llm.chat.sent[2]["tool_results"][0][1]["error"]
    assert "only final_answer is allowed" in refused
    assert all(s["only_tool"] == "final_answer" for s in llm.chat.sent[1:])
    assert rec.answer == "Cellulose." and rec.steps[-1].result == "(forced)"


def test_turn_without_tool_call_is_retried_once():
    llm, rec = _run([[], [("final_answer", {"answer": "Cellulose.", "cited_pages": []})]])
    assert llm.chat.sent[1]["text"] == "Reply by calling one of the tools."
    assert rec.steps[0].tool == "(none)" and rec.answer == "Cellulose."
    with pytest.raises(LLMError, match="no tool call"):
        _run([[], []])


def test_max_steps_must_be_positive():
    with pytest.raises(ValueError, match="at least 1"):
        _run([], max_steps=0)


def test_read_page_with_no_pages_is_a_tool_error():
    llm = FakeChatLLM(
        [[("read_page", {"page": 70})], [("final_answer", {"answer": "x", "cited_pages": []})]]
    )
    run_agent(llm, Q, _search, BOOK, {}, prefetch=False)
    assert "none are" in llm.chat.sent[1]["tool_results"][0][1]["error"]


def test_agent_stats():
    from textbook_rag_agent.report import agent_markdown, agent_stats

    _, a = _run(
        [
            [("search_textbook", {"query": "cell wall"})],
            [("search_textbook", {"query": "cellulose"}), ("read_page", {"page": 999})],
            [("final_answer", {"answer": "Cellulose.", "cited_pages": [70]})],
        ]
    )
    _, b = _run([[("final_answer", {"answer": "x", "cited_pages": []})]])
    st = agent_stats([a, b])
    assert (st.n, st.llm_calls_max, st.searches_mean, st.multi_search) == (2, 3, 1.0, 1)
    assert (st.read_pages, st.tool_errors, st.forced_finishes) == (1, 1, 0)
    assert "1/2 questions searched more than once" in agent_markdown(st)
    assert agent_stats([a.model_copy(update={"mode": Mode.RAG})]) is None
    # The automatic prefetch search isn't counted as the model's choice.
    _, c = _run([[("final_answer", {"answer": "x", "cited_pages": []})]], prefetch=True)
    assert agent_stats([c]).searches_mean == 0


def test_prefetch_starts_from_rag_excerpts_and_can_answer_in_one_call():
    llm, rec = _run(
        [[("final_answer", {"answer": "Cellulose.", "cited_pages": [70]})]], prefetch=True
    )
    first = llm.chat.sent[0]["text"]
    assert "[p. 70] Cellulose walls." in first
    assert first.rstrip().endswith("Question: What is a plant cell wall made of?")
    assert rec.llm_calls == 1  # same cost as RAG mode
    assert rec.steps[0].args == {"query": Q.question, "prefetch": True}
    assert [c.pages for c in rec.retrieved] == [[84]]
    c = check_citations(Q, rec)
    assert (c.retrieved_ok, c.cited_ok, c.citations_in_excerpts) == (True, True, True)


def test_prefetch_still_allows_more_searches():
    _, rec = _run(
        [
            [("search_textbook", {"query": "cellulose"})],
            [("final_answer", {"answer": "Cellulose.", "cited_pages": [70]})],
        ],
        prefetch=True,
    )
    assert rec.llm_calls == 2
    assert [s.tool for s in rec.steps] == ["search_textbook", "search_textbook", "final_answer"]
