"""Redact common Indian personal identifiers with small regular expressions."""

import re

_AADHAAR = re.compile(r"(?<!\d)([2-9]\d{3}(?:[ -]?\d{4}){2})(?![ -]?\d)")
_PAN = re.compile(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\w)(?:\+91[ -]?|0)?[6-9](?:[ -]?\d){9}(?![ -]?\d)")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Z]{2,}(?!\w)", re.IGNORECASE)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,15}\d(?!\d)")
_IFSC = re.compile(r"(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])", re.IGNORECASE)
_PASSPORT = re.compile(r"(?<![A-Z0-9])[A-PR-WY]\d{7}(?![A-Z0-9])", re.IGNORECASE)


def _passes_luhn(value: str) -> bool:
    """Return whether a digit string has a valid Luhn checksum."""
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 16:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def redact(text: str) -> str:
    """Replace likely PII with type labels while preserving safe identifiers."""
    text = _AADHAAR.sub("[AADHAAR REDACTED]", text)
    text = _PAN.sub("[PAN REDACTED]", text)
    text = _PHONE.sub("[PHONE REDACTED]", text)

    def replace_email(match: re.Match[str]) -> str:
        return match.group(0) if match.group(0).lower().endswith("@nimbus.example") else "[EMAIL REDACTED]"

    text = _EMAIL.sub(replace_email, text)

    def replace_card(match: re.Match[str]) -> str:
        return "[CARD REDACTED]" if _passes_luhn(match.group(0)) else match.group(0)

    text = _CARD.sub(replace_card, text)
    text = _IFSC.sub("[IFSC REDACTED]", text)
    return _PASSPORT.sub("[PASSPORT REDACTED]", text)
