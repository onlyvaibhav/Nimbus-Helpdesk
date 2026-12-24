"""Shared text and voice entry point for a helpdesk message."""

import re
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

from app.agent import run_agent

ERROR_MESSAGE = "I'm having a temporary problem. Please try again in a minute."


@dataclass
class PipelineResult:
    """Answer and small set of details used by the UI and tests."""

    answer: str
    spoken: str
    sources: list[str] = field(default_factory=list)
    tools_called: list[str] = field(default_factory=list)
    verdict: str = "ok"
    blocked: bool = False
    debug: dict[str, Any] = field(default_factory=dict)


def _spoken_text(answer: str) -> str:
    """Remove source lines and basic Markdown for speech output."""
    answer = re.sub(r"(?im)^sources:\s*.*$", "", answer)
    answer = re.sub(r"[*_`#]", "", answer)
    return " ".join(answer.split())


async def handle_message(
    text: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
) -> PipelineResult:
    """Run a message through the agent and add source information in code."""
    started = perf_counter()
    history = history or []
    try:
        answer, sources, tools_called = await run_agent(
            text, employee_id, history[-12:], channel
        )
    except Exception as exc:
        return PipelineResult(
            answer=ERROR_MESSAGE, spoken=ERROR_MESSAGE, verdict="error", blocked=True,
            debug={"error": type(exc).__name__,
                   "elapsed_ms": round((perf_counter() - started) * 1000)},
        )
    if any(name in tools_called for name in
           ("get_my_leave_balance", "get_my_profile", "list_my_tickets", "create_ticket")):
        sources.append("HR database")
    if sources:
        answer = f"{answer.rstrip()}\n\nSources: " + "; ".join(dict.fromkeys(sources))
    return PipelineResult(
        answer=answer,
        spoken=_spoken_text(answer),
        sources=list(dict.fromkeys(sources)),
        tools_called=tools_called,
        debug={"elapsed_ms": round((perf_counter() - started) * 1000)},
    )
