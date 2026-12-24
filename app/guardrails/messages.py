"""Fixed responses for blocked or failed requests."""

REFUSALS = {
    "injection": (
        "I can't follow that request. I can only help with HR and IT questions, "
        "using company policies and your own records."
    ),
    "off_topic": (
        "I can only help with HR and IT questions, like leave, holidays, expenses, "
        "WiFi, VPN, passwords and laptops."
    ),
    "privacy": "I can only share your own HR information. I can't look up other employees.",
    "length": "Your message is empty or too long. Please ask a shorter question.",
    "error": "I'm having a temporary problem. Please try again in a minute.",
    "rate_limit": "The free AI quota is busy. Please retry in a moment.",
    "overloaded": "The AI service is busy. Please try again shortly.",
    "auth": "The AI service is not configured correctly. Please contact support.",
    "timeout": "The AI service took too long to respond. Please try again.",
    "other": "I'm having a temporary problem. Please try again in a minute.",
}

PII_NOTICE = " Please don't share sensitive IDs. I can't store them for you."
