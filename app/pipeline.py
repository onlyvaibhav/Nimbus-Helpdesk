"""Shared text and voice entry point with guarded sentence streaming."""

import asyncio
import re
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, AsyncIterator

from app.agent import run_agent
from app.guardrails.input_guard import check_input, classify_error
from app.guardrails.messages import PII_NOTICE, REFUSALS
from app.guardrails.output_guard import check_output
from app.guardrails.pii import redact


@dataclass
class PipelineResult:
    """Answer and guard details used by the UI and tests."""

    answer: str
    spoken: str
    sources: list[str] = field(default_factory=list)
    tools_called: list[str] = field(default_factory=list)
    verdict: str = "ok"
    blocked: bool = False
    provider: str = ""
    debug: dict[str, Any] = field(default_factory=dict)


def _spoken_text(answer: str) -> str:
    """Create short, plain speech text and mention sources are on screen."""
    has_sources = bool(re.search(r"(?im)^sources:\s*.+$", answer))
    answer = re.sub(r"(?im)^sources:\s*.*$", "", answer)
    answer = re.sub(r"[*_`#]", "", answer)
    words = answer.split()
    if has_sources:
        words = words[:54]
        words.append("I've listed the sources on screen.")
    else:
        words = words[:60]
    return " ".join(words)


def _history_text(content: Any) -> str:
    """Convert chat history content into safe plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            str(item["text"]) for item in content
            if isinstance(item, dict) and item.get("text")
        )
    if isinstance(content, dict):
        return str(content.get("text", ""))
    return ""


def _history(history: list[dict[str, str]] | None, limit: int) -> list[dict[str, str]]:
    """Keep a small, redacted history for the classifier or agent."""
    return [
        {"role": item.get("role", ""), "content": redact(_history_text(item.get("content", "")))}
        for item in (history or [])[-limit:]
    ]


def _sentences(buffer: str, final: bool = False) -> tuple[list[str], str]:
    """Split complete sentences and preserve an unfinished tail."""
    matches = list(re.finditer(r".+?[.!?][*_`]*(?=\s|$)", buffer, flags=re.DOTALL))
    if not matches:
        return ([buffer.strip()], "") if final and buffer.strip() else ([], buffer)
    end = matches[-1].end()
    found = [match.group(0).strip() for match in matches if match.group(0).strip()]
    tail = buffer[end:]
    if final and tail.strip():
        found.append(tail.strip())
        tail = ""
    return found, tail


def _voice_sentence(text: str) -> str:
    """Strip markdown and links before a sentence reaches voice playback."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"[*_`#]", "", text).strip()


def _is_source_line(text: str) -> bool:
    """Keep generated source labels out of speech events."""
    return text.lstrip().casefold().startswith("sources:")


def _finish_result(
    answer: str,
    input_result: Any,
    sources: list[str],
    tools_called: list[str],
    retrieved_chunks: list[dict[str, Any]],
    provider: str,
    started: float,
) -> PipelineResult:
    """Apply the final output checks and attach source and debug details."""
    output = check_output(answer)
    answer = output.text
    if input_result.pii_redacted and not output.canary_found:
        answer = answer.rstrip() + PII_NOTICE
    if any(name in tools_called for name in (
        "get_my_leave_balance", "get_my_profile", "list_my_tickets", "create_ticket"
    )):
        sources.append("HR database")
    sources = list(dict.fromkeys(sources))
    if sources:
        answer = f"{answer.rstrip()}\n\nSources: " + "; ".join(sources)
    return PipelineResult(
        answer=answer,
        spoken=_spoken_text(answer),
        sources=sources,
        tools_called=tools_called,
        verdict=output.verdict,
        blocked=output.canary_found,
        provider=provider,
        debug={"reason": input_result.reason,
               "pii_redacted": input_result.pii_redacted or output.pii_redacted,
               "canary_found": output.canary_found,
               "retrieved_chunks": retrieved_chunks,
               "tools_called": tools_called,
               "elapsed_ms": round((perf_counter() - started) * 1000)},
    )


async def handle_message_stream(
    text: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
) -> AsyncIterator[dict[str, Any]]:
    """Yield safe status and sentence events, then one complete result."""
    started = perf_counter()
    guard_started = perf_counter()
    input_result = await check_input(text, employee_id, _history(history, 4))
    guard_ms = round((perf_counter() - guard_started) * 1000)
    if input_result.blocked:
        if input_result.verdict == "error":
            answer = REFUSALS.get(input_result.reason, REFUSALS["error"])
        else:
            answer = REFUSALS.get(input_result.verdict, REFUSALS["error"])
        result = PipelineResult(
            answer=answer, spoken=_spoken_text(answer), verdict=input_result.verdict,
            blocked=True, provider=input_result.provider,
            debug={"reason": input_result.reason, "pii_redacted": input_result.pii_redacted,
                   "guard_ms": guard_ms,
                   "elapsed_ms": round((perf_counter() - started) * 1000)},
        )
        yield {"type": "blocked", "result": result}
        yield {"type": "final", "result": result}
        return

    agent_started = perf_counter()
    yield {"type": "status", "text": "Checking company policies…"}
    events: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    async def send_event(event: dict[str, str]) -> None:
        await events.put((event["type"], event))

    async def run_agent_task() -> None:
        try:
            result = await run_agent(
                input_result.text, employee_id, _history(history, 12), channel,
                event_callback=send_event,
            )
            await events.put(("agent_result", result))
        except Exception as error:
            await events.put(("agent_error", error))
        finally:
            await events.put(("agent_done", None))

    task = asyncio.create_task(run_agent_task())
    raw_buffer = ""
    rolling_buffer = ""
    final_result: PipelineResult | None = None
    canary_blocked = False
    try:
        while True:
            kind, payload = await events.get()
            if kind == "agent_done":
                break
            if kind == "status":
                yield payload
            elif kind == "chunk":
                piece = payload.get("text", "")
                raw_buffer += piece
                rolling_buffer = (rolling_buffer + piece)[-512:]
                if check_output(rolling_buffer).canary_found:
                    canary_blocked = True
                    task.cancel()
                    break
                sentences, raw_buffer = _sentences(raw_buffer)
                for sentence in sentences:
                    checked = check_output(sentence)
                    if checked.canary_found:
                        canary_blocked = True
                        task.cancel()
                        break
                    if channel == "voice" and _is_source_line(checked.text):
                        continue
                    visible = _voice_sentence(checked.text) if channel == "voice" else checked.text
                    if visible:
                        yield {"type": "sentence", "text": visible}
                if canary_blocked:
                    break
            elif kind == "agent_result":
                answer, sources, tools, chunks, provider = payload
                agent_ms = round((perf_counter() - agent_started) * 1000)
                final_result = _finish_result(
                    answer, input_result, sources, tools, chunks, provider, started
                )
                final_result.debug["guard_ms"] = guard_ms
                final_result.debug["agent_ms"] = agent_ms
                print(
                    f"[timing] guard={guard_ms}ms agent={agent_ms}ms "
                    f"total={final_result.debug['elapsed_ms']}ms "
                    f"provider={provider or 'none'} tools={tools}",
                    flush=True,
                )
            elif kind == "agent_error":
                category = classify_error(payload)
                answer = REFUSALS.get(category, REFUSALS["error"])
                final_result = PipelineResult(
                    answer=answer, spoken=answer, verdict="error", blocked=True,
                    debug={"error": category,
                           "elapsed_ms": round((perf_counter() - started) * 1000)},
                )

        if canary_blocked:
            answer = REFUSALS["injection"]
            final_result = PipelineResult(
                answer=answer, spoken=_spoken_text(answer), verdict="injection", blocked=True,
                debug={"canary_found": True,
                       "elapsed_ms": round((perf_counter() - started) * 1000)},
            )
            yield {"type": "blocked", "result": final_result}
        else:
            tail, _remainder = _sentences(raw_buffer, final=True)
            for sentence in tail:
                checked = check_output(sentence)
                if checked.canary_found:
                    answer = REFUSALS["injection"]
                    final_result = PipelineResult(
                        answer=answer, spoken=_spoken_text(answer), verdict="injection", blocked=True,
                        debug={"canary_found": True},
                    )
                    yield {"type": "blocked", "result": final_result}
                    break
                if channel == "voice" and _is_source_line(checked.text):
                    continue
                visible = _voice_sentence(checked.text) if channel == "voice" else checked.text
                if visible:
                    yield {"type": "sentence", "text": visible}
        if final_result is None:
            raise RuntimeError("Agent stream ended without a final result")
        yield {"type": "final", "result": final_result}
    finally:
        if not task.done():
            task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def handle_message(
    text: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
) -> PipelineResult:
    """Collect the guarded stream for callers that need one complete result."""
    async for event in handle_message_stream(text, employee_id, history, channel):
        if event["type"] == "final":
            return event["result"]
    raise RuntimeError("Pipeline stream ended without a final result")
