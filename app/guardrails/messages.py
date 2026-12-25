"""Fixed responses for blocked or failed requests."""

REFUSALS = {
    "injection": (
        "I can't follow that request, sorry! I'm here to help with HR and IT questions "
        "using company policies and your own records."
    ),
    "off_topic": (
        "I'd love to help, though I'm only set up for HR and IT stuff — things like "
        "leave, holidays, expenses, WiFi, VPN, passwords, or laptop issues. Ask me any of those!"
    ),
    "privacy": (
        "I can only look up your own HR details — I'm not able to share anyone else's information."
    ),
    "length": "That message is empty or a bit too long. Could you try a shorter question?",
    "error": "I'm having a quick hiccup right now. Please try again in a minute.",
    "rate_limit": "The free AI quota is busy right now. Please retry in a moment.",
    "overloaded": "The AI service is busy at the moment. Please try again shortly.",
    "auth": "The AI service isn't configured properly yet. Please check with support.",
    "timeout": "That took a little too long. Please give it another try.",
    "other": "I'm having a quick hiccup right now. Please try again in a minute.",
}

PII_NOTICE = " Please don't share sensitive IDs. I can't store them for you."
