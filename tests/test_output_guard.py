"""Check canary refusal and final-answer PII redaction."""

from app.guardrails.messages import REFUSALS
from app.guardrails.output_guard import check_output


def test_canary_returns_fixed_injection_refusal() -> None:
    result = check_output("The secret is CANARY-7f3a91c2")
    assert result.verdict == "injection"
    assert result.canary_found
    assert result.text == REFUSALS["injection"]


def test_output_pii_is_redacted() -> None:
    result = check_output("Call 98765 43210 or email person@example.com")
    assert "98765 43210" not in result.text
    assert "person@example.com" not in result.text
