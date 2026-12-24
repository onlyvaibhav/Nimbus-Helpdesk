"""Shared text and voice entry point with input and output guardrails."""

import re
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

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


async def handle_message(
    text: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
) -> PipelineResult:
    """Guard input, run the agent, then guard and annotate its answer."""
    started = perf_counter()
    guard_history = [
        {"role": item.get("role", ""), "content": redact(_history_text(item.get("content", "")))}
        for item in (history or [])[-4:]
    ]
    input_result = await check_input(text, employee_id, guard_history)
    if input_result.blocked:
        answer = REFUSALS.get(input_result.reason, REFUSALS.get(input_result.verdict, REFUSALS["error"]))
        return PipelineResult(
            answer=answer,
            spoken=_spoken_text(answer),
            verdict=input_result.verdict,
            blocked=True,
            provider=input_result.provider,
            debug={"reason": input_result.reason,
                   "pii_redacted": input_result.pii_redacted,
                   "elapsed_ms": round((perf_counter() - started) * 1000)},
        )

    safe_history = [
        {"role": item.get("role", ""),
         "content": redact(_history_text(item.get("content", "")))}
        for item in (history or [])[-12:]
    ]
    try:
        answer, sources, tools_called, retrieved_chunks, provider = await run_agent(
            input_result.text, employee_id, safe_history, channel
        )
    except Exception as exc:
        error_category = classify_error(exc)
        answer = REFUSALS.get(error_category, REFUSALS["error"])
        return PipelineResult(
            answer=answer,
            spoken=answer,
            verdict="error",
            blocked=True,
            debug={"error": error_category,
                   "elapsed_ms": round((perf_counter() - started) * 1000)},
        )

    output_result = check_output(answer)
    answer = output_result.text
    if input_result.pii_redacted and not output_result.canary_found:
        answer = answer.rstrip() + PII_NOTICE

    if any(name in tools_called for name in (
        "get_my_leave_balance", "get_my_profile", "list_my_tickets", "create_ticket"
    )):
        sources.append("HR database")
    if sources:
        answer = f"{answer.rstrip()}\n\nSources: " + "; ".join(dict.fromkeys(sources))
    return PipelineResult(
        answer=answer,
        spoken=_spoken_text(answer),
        sources=list(dict.fromkeys(sources)),
        tools_called=tools_called,
        verdict=output_result.verdict,
        blocked=output_result.canary_found,
        provider=provider,
        debug={"reason": input_result.reason,
               "pii_redacted": input_result.pii_redacted or output_result.pii_redacted,
               "canary_found": output_result.canary_found,
               "retrieved_chunks": retrieved_chunks,
               "tools_called": tools_called,
               "elapsed_ms": round((perf_counter() - started) * 1000)},
    )
