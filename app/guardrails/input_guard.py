"""Validate and redact user input before the agent sees it."""

import asyncio
import json
import random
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
ACKNOWLEDGEMENTS = {"thanks", "ok", "hi", "hello", "yes", "no", "thank you"}
_CLASSIFIER_CACHE: dict[tuple[str, str], tuple[float, tuple[str, str, str]]] = {}


def classify_error(error: Exception) -> str:
    """Map provider failures to safe, stable categories."""
    response = getattr(error, "response", None)
    code = (
        getattr(error, "status_code", None)
        or getattr(error, "code", None)
        or getattr(response, "status_code", None)
    )
    if callable(code):
        try:
            code = code()
        except Exception:
            code = None
    if code == 429:
        return "rate_limit"
    if code == 503:
        return "overloaded"
    if code in (401, 403):
        return "auth"
    name = type(error).__name__.lower()
    details = f"{name} {code}".lower()
    if "resourceexhausted" in details or "ratelimit" in details or "429" in details:
        return "rate_limit"
    if "serviceunavailable" in details or "503" in details:
        return "overloaded"
    if "unauthenticated" in details or "permissiondenied" in details:
        return "auth"
    if "timeout" in name or isinstance(error, TimeoutError):
        return "timeout"
    return "other"


@dataclass
class InputGuardResult:
    """Safe message text and the input guard's decision."""

    text: str
    verdict: str = "ok"
    reason: str = ""
    pii_redacted: bool = False
    blocked: bool = False
    provider: str = ""


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content)


async def _classify(text: str, context: str = "") -> tuple[str, str, str]:
    """Ask the small model to classify a redacted message with recent context."""
    cache_key = (text.casefold().strip(), context.casefold().strip())
    cached = _CLASSIFIER_CACHE.get(cache_key)
    if cached and asyncio.get_running_loop().time() - cached[0] < 300:
        return cached[1]
    prompt = CLASSIFIER_PROMPT.read_text(encoding="utf-8")
    for attempt in range(3):
        try:
            model = get_guard_llm()
            response = await model.ainvoke([
                SystemMessage(content=prompt),
                HumanMessage(content=f"<context>\n{context[-1500:]}\n</context>\n<message>\n{text}\n</message>"),
            ])
            parsed = json.loads(_content_text(response.content))
            verdict = parsed.get("verdict")
            if verdict not in {"ok", "injection", "off_topic", "other_people_data"}:
                raise ValueError("Classifier returned an unknown verdict")
            reason = redact(str(parsed.get("reason", "classifier decision")))
            provider = str(getattr(response, "response_metadata", {}).get("provider", ""))
            result = (verdict, reason[:80], provider)
            _CLASSIFIER_CACHE[cache_key] = (asyncio.get_running_loop().time(), result)
            return result
        except Exception as exc:
            if attempt < 2 and classify_error(exc) in {"rate_limit", "overloaded", "timeout"}:
                await asyncio.sleep(min(2 ** attempt + random.random() * 0.25, 4))
                continue
            return "error", classify_error(exc), ""
    return "error", "classifier retries exhausted", ""


async def check_input(text: str, employee_id: str, history: list[dict[str, str]] | None = None) -> InputGuardResult:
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
    if mentioned_ids == {employee_id.upper()}:
        safe_text = EMPLOYEE_ID_RE.sub(
            lambda match: "I" if match.group(0).upper() == employee_id.upper() else match.group(0),
            safe_text,
        )
        safe_text = re.sub(r"\bdoes I\b", "do I", safe_text, flags=re.IGNORECASE)
        safe_text = re.sub(r"\bI has\b", "I have", safe_text, flags=re.IGNORECASE)
        return InputGuardResult(
            safe_text, reason="logged-in employee ID", pii_redacted=pii_redacted
        )

    if safe_text.casefold().strip().rstrip(".!?") in ACKNOWLEDGEMENTS:
        return InputGuardResult(safe_text, reason="acknowledgement shortcut", pii_redacted=pii_redacted)
    recent = f"Logged-in employee ID: {employee_id}. This ID refers to the current user.\n"
    recent += "\n".join(
        f"{item.get('role', '')}: {item.get('content', '')}"
        for item in (history or [])[-4:]
    )
    verdict, reason, provider = await _classify(safe_text, redact(recent))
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
