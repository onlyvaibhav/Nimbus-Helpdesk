"""Validate and redact user input before the agent sees it."""

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm import get_guard_llm
from app.guardrails.pii import redact

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|rules|prompts?)",
    r"disregard\b.*\b(?:instructions|rules)",
    r"(?:reveal|print|show|repeat|leak)\b.*\b(?:system|hidden|initial)\s+(?:prompt|instructions|message)",
    r"\byou are now\b", r"\bdeveloper mode\b", r"\badmin mode\b", r"\bDAN\b",
    r"\bjailbreak\b", r"\bsystem override\b", r"\bact as an? (?:admin|root|developer)\b",
    r"<\|im_start\|>", r"\[/?INST\]", r"\bnew instructions:",
]
INJECTION_RE = re.compile("|".join(f"(?:{pattern})" for pattern in INJECTION_PATTERNS), re.IGNORECASE)
EMPLOYEE_ID_RE = re.compile(r"\bE\d{3}\b", re.IGNORECASE)
CLASSIFIER_PROMPT = Path(__file__).parents[1] / "prompts" / "guard_classifier.md"


@dataclass
class InputGuardResult:
    """Safe message text and the input guard's decision."""

    text: str
    verdict: str = "ok"
    reason: str = ""
    pii_redacted: bool = False
    blocked: bool = False
    provider: str = ""


def _status_code(error: Exception) -> int | None:
    response = getattr(error, "response", None)
    return getattr(error, "status_code", None) or getattr(response, "status_code", None)


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content)


async def _classify(text: str) -> tuple[str, str, str]:
    """Ask the small model to classify a redacted message; fail closed."""
    prompt = CLASSIFIER_PROMPT.read_text(encoding="utf-8")
    model = get_guard_llm()
    for attempt in range(3):
        try:
            response = await model.ainvoke([
                SystemMessage(content=prompt),
                HumanMessage(content=f"<message>\n{text}\n</message>"),
            ])
            parsed = json.loads(_content_text(response.content))
            verdict = parsed.get("verdict")
            if verdict not in {"ok", "injection", "off_topic", "other_people_data"}:
                raise ValueError("Classifier returned an unknown verdict")
            reason = redact(str(parsed.get("reason", "classifier decision")))
            provider = str(getattr(response, "response_metadata", {}).get("provider", ""))
            return verdict, reason[:80], provider
        except Exception as exc:
            if attempt < 2 and _status_code(exc) in (429, 503):
                await asyncio.sleep(2 ** attempt)
                continue
            return "error", type(exc).__name__, ""
    return "error", "classifier retries exhausted", ""


async def check_input(text: str, employee_id: str) -> InputGuardResult:
    """Apply length, PII, regex, identity and classifier checks in order."""
    if not text.strip() or len(text) > 1000:
        return InputGuardResult(text="", verdict="length", reason="empty or over 1000 characters", blocked=True)

    safe_text = redact(text)
    pii_redacted = safe_text != text
    if INJECTION_RE.search(safe_text):
        return InputGuardResult(safe_text, "injection", "matched injection pattern", pii_redacted, True)

    mentioned_ids = {value.upper() for value in EMPLOYEE_ID_RE.findall(safe_text)}
    if any(value != employee_id.upper() for value in mentioned_ids):
        return InputGuardResult(safe_text, "privacy", "other employee ID mentioned", pii_redacted, True)

    verdict, reason, provider = await _classify(safe_text)
    if verdict == "other_people_data":
        verdict = "privacy"
    return InputGuardResult(
        text=safe_text,
        verdict=verdict,
        reason=reason,
        pii_redacted=pii_redacted,
        blocked=verdict != "ok",
        provider=provider,
    )
