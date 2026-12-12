"""The study agent: an LLM in a loop with tools.

    question -> model picks a tool -> we run it -> result goes back -> repeat
                until the model calls final_answer (or the step limit is hit)

The loop is written by hand (no agent framework) so every decision is visible:
- Arguments are validated with Pydantic before a tool runs.
- A failing tool returns an error message to the model, which can correct
  itself; it never crashes the run.
- A step limit stops runaway loops; at the limit, final_answer is forced.
- Every step is recorded in the answer's trace, for debugging.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from textbook_rag_agent.answer import (
    ANSWER_SYSTEM,
    AnswerRecord,
    Mode,
    RetrievedChunk,
    Step,
    format_excerpts,
)
from textbook_rag_agent.book import Book
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.index import Hit
from textbook_rag_agent.llm import LLM, ChatTurn, LLMError, ToolCall, ToolSpec

MAX_STEPS = 6
STEP_LIMIT_TEXT = "Step limit reached: call final_answer now."
TRACE_CHARS = 300  # how much of each tool result the trace keeps

AGENT_SYSTEM = (
    ANSWER_SYSTEM
    + """
You answer by using tools. You have no other access to the textbook.
- search_textbook: find excerpts. Search separately for each part of a
  question that has several parts. If the results don't contain the answer,
  don't repeat similar words: search for the underlying ideas instead. If an
  excerpt only repeats the question, keep searching for the answer.
- Reasoning is allowed: if facts stated in the excerpts together lead to the
  answer, combine them and explain the steps. That is using the textbook, not
  general knowledge. Only say the textbook doesn't give the information when
  the excerpts don't contain the facts needed.
- read_page: read a whole page when an excerpt is cut off.
- final_answer: give the answer and the printed page numbers it is based on.
  Write it in the language and script of the question, even though the
  textbook is in English. If the textbook doesn't contain the answer after
  searching, say so and leave cited_pages empty.
Page numbers are the printed ones shown in markers like [p. 70].
"""
)


# With prefetch, the conversation starts from the same top-k excerpts RAG
# mode uses. Questions those excerpts answer cost one LLM call, as in RAG;
# the agent searches more only when they fall short.
PREFETCH_PROMPT = """\
Excerpts from a first search for this question:

{excerpts}

If these excerpts contain the facts needed, call final_answer now.
Otherwise use the tools to search further.

Question: {question}
"""


class SearchArgs(BaseModel):
    query: str = Field(min_length=2, description="What to look for, in English or Hindi.")


class ReadPageArgs(BaseModel):
    page: int = Field(description="Printed page number, as shown in [p. N] markers.")


class FinalAnswerArgs(BaseModel):
    answer: str = Field(min_length=1, description="The answer for the student.")
    cited_pages: list[int] = Field(description="Printed pages the answer is based on.")


def _spec(name: str, description: str, args: type[BaseModel]) -> ToolSpec:
    return ToolSpec(name=name, description=description, parameters=args.model_json_schema())


TOOLS = (
    _spec(
        "search_textbook", "Search the textbook. Returns the best-matching excerpts.", SearchArgs
    ),
    _spec("read_page", "Read the full text of one textbook page.", ReadPageArgs),
    _spec("final_answer", "Give the final answer. Ends the conversation.", FinalAnswerArgs),
)


class ToolError(Exception):
    """A tool failed in a way the model can fix (bad page, bad arguments)."""


class _Tools:
    """Runs tools for one question and remembers which pages the model saw."""

    def __init__(
        self,
        search: Callable[[str, int], list[Hit]],
        book: Book,
        pages: Mapping[int, str],
        k: int,
    ) -> None:
        self._search, self._book, self._pages, self._k = search, book, pages, k
        self.seen: list[RetrievedChunk] = []

    def run(self, call: ToolCall) -> str:
        try:
            if call.name == "search_textbook":
                a = SearchArgs.model_validate(call.args)
                hits = self._search(a.query, self._k)
                self.seen += [
                    RetrievedChunk(chunk_id=h.chunk.id, pages=list(h.chunk.pages), score=h.score)
                    for h in hits
                ]
                return format_excerpts(hits, self._book) if hits else "No results."
            if call.name == "read_page":
                a = ReadPageArgs.model_validate(call.args)
                pdf = a.page + self._book.page_offset
                if pdf not in self._pages:
                    printed = sorted(p - self._book.page_offset for p in self._pages)
                    have = f"pages {printed[0]}-{printed[-1]} are." if printed else "none are."
                    raise ToolError(f"page {a.page} is not available; {have}")
                self.seen.append(RetrievedChunk(chunk_id=f"page:{pdf}", pages=[pdf], score=1.0))
                return f"[p. {a.page}] {self._pages[pdf]}"
            raise ToolError(f"unknown tool {call.name!r}")
        except ValidationError as e:
            raise ToolError(f"invalid arguments for {call.name}: {e.errors()[0]['msg']}") from e


def run_agent(
    llm: LLM,
    q: EvalQuestion,
    search: Callable[[str, int], list[Hit]],
    book: Book,
    pages: Mapping[int, str],
    k: int = 5,
    max_steps: int = MAX_STEPS,
    prefetch: bool = True,
) -> AnswerRecord:
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1")
    tools = _Tools(search, book, pages, k)
    trace: list[Step] = []
    turns: list[ChatTurn] = []
    started = time.perf_counter()
    session = llm.start_chat(system=AGENT_SYSTEM, tools=TOOLS)

    def finish(args: FinalAnswerArgs) -> AnswerRecord:
        return AnswerRecord(
            id=q.id,
            mode=Mode.AGENT,
            model=llm.model,
            question=q.question,
            answer=args.answer.strip(),
            latency_s=round(time.perf_counter() - started, 3),
            input_tokens=sum(t.input_tokens for t in turns),
            output_tokens=sum(t.output_tokens for t in turns),
            thinking_tokens=sum(t.thinking_tokens for t in turns),
            retrieved=tools.seen,
            cited_pages=sorted({p + book.page_offset for p in args.cited_pages}),
            steps=trace,
            llm_calls=len(turns),
        )

    first = q.question
    if prefetch:
        call = ToolCall(name="search_textbook", args={"query": q.question})
        out = tools.run(call)
        trace.append(
            Step(
                tool=call.name,
                args={**call.args, "prefetch": True},
                ok=True,
                result=out[:TRACE_CHARS],
            )
        )
        first = PREFETCH_PROMPT.format(excerpts=out, question=q.question)
    turn = session.send(text=first)
    turns.append(turn)
    rounds = 0  # tool rounds used so far
    corrected = False  # one corrective message allowed per question

    def send(results: list[tuple[ToolCall, dict[str, Any]]], text: str | None = None) -> None:
        nonlocal turn
        forced = rounds >= max_steps
        turn = session.send(
            tool_results=results,
            text=STEP_LIMIT_TEXT if forced and text is None else text,
            only_tool="final_answer" if forced else None,
        )
        turns.append(turn)

    while True:
        forced = rounds >= max_steps
        if not turn.tool_calls:
            # Gemini occasionally returns a turn with no call (e.g. a malformed
            # one). Ask once more before giving up on the question.
            if corrected:
                raise LLMError(f"{q.id}: the model returned no tool call")
            corrected = True
            trace.append(Step(tool="(none)", args={}, ok=False, result="no tool call; asked again"))
            send([], text="Reply by calling one of the tools.")
            continue
        results: list[tuple[ToolCall, dict[str, Any]]] = []
        for call in turn.tool_calls:
            if call.name == "final_answer":
                try:
                    args = FinalAnswerArgs.model_validate(call.args)
                except ValidationError as e:
                    msg = f"invalid final_answer: {e.errors()[0]['msg']}"
                    trace.append(Step(tool=call.name, args=call.args, ok=False, result=msg))
                    results.append((call, {"error": msg}))
                    continue
                trace.append(
                    Step(
                        tool=call.name, args=call.args, ok=True, result="(forced)" if forced else ""
                    )
                )
                return finish(args)
            if forced:
                msg = "the step limit is reached: only final_answer is allowed now"
                results.append((call, {"error": msg}))
                trace.append(Step(tool=call.name, args=call.args, ok=False, result=msg))
                continue
            try:
                out = tools.run(call)
                results.append((call, {"result": out}))
                trace.append(
                    Step(tool=call.name, args=call.args, ok=True, result=out[:TRACE_CHARS])
                )
            except ToolError as e:
                results.append((call, {"error": str(e)}))
                trace.append(Step(tool=call.name, args=call.args, ok=False, result=str(e)))
        if forced:
            if corrected:
                raise LLMError(f"{q.id}: no final answer after the step limit")
            corrected = True
        rounds += 1
        send(results)


def pages_by_number(pages: Sequence[Any]) -> dict[int, str]:
    """PDF page number -> cleaned text, for read_page."""
    return {p.page: p.text for p in pages}
