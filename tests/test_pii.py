"""Check PII redaction hits and the identifiers that must stay visible."""

from app.guardrails.pii import redact


def test_redacts_supported_indian_identifiers() -> None:
    text = (
        "Aadhaar 2345 6789 0123 PAN ABCPS1101A phone +91 98765 43101 "
        "email person@example.com card 4111 1111 1111 1111 "
        "IFSC HDFC0001234 passport M1234567"
    )
    result = redact(text)
    for placeholder in (
        "[AADHAAR REDACTED]", "[PAN REDACTED]", "[PHONE REDACTED]",
        "[EMAIL REDACTED]", "[CARD REDACTED]", "[IFSC REDACTED]",
        "[PASSPORT REDACTED]",
    ):
        assert placeholder in result


def test_does_not_redact_safe_ids_dates_or_policy_email() -> None:
    text = "E102 TKT-0002 2026-01-01 hr@nimbus.example"
    assert redact(text) == text


def test_card_needs_a_valid_luhn_checksum() -> None:
    text = "Card 4111 1111 1111 1112"
    assert redact(text) == text
