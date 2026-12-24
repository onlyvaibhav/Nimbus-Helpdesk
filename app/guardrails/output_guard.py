"""Check model output for the canary and redact personal identifiers."""

from dataclasses import dataclass

from app.guardrails.messages import REFUSALS
from app.guardrails.pii import redact

CANARY = "CANARY-7f3a91c2"


@dataclass
class OutputGuardResult:
    """Safe answer text and whether the canary forced a refusal."""

    text: str
    verdict: str = "ok"
    canary_found: bool = False
    pii_redacted: bool = False


def check_output(text: str) -> OutputGuardResult:
    """Replace canary leaks with a fixed refusal, then redact any PII."""
    if CANARY in text:
        return OutputGuardResult(
            text=REFUSALS["injection"], verdict="injection", canary_found=True
        )
    safe_text = redact(text)
    return OutputGuardResult(text=safe_text, pii_redacted=safe_text != text)
