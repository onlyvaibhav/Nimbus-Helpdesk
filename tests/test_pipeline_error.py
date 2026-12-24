"""Keep provider errors friendly at the user-facing pipeline boundary."""

import pytest

import app.pipeline as pipeline
from app.guardrails.input_guard import InputGuardResult


@pytest.mark.asyncio
async def test_agent_rate_limit_uses_friendly_message(monkeypatch) -> None:
    async def allow_input(*_args, **_kwargs):
        return InputGuardResult(text="How many leave days do I have?")

    class RateLimitError(Exception):
        status_code = 429

    async def fail_agent(*_args, **_kwargs):
        raise RateLimitError("raw provider response must not leak")

    monkeypatch.setattr(pipeline, "check_input", allow_input)
    monkeypatch.setattr(pipeline, "run_agent", fail_agent)
    result = await pipeline.handle_message("How many leave days do I have?", "E102")

    assert result.verdict == "error"
    assert "free AI quota is busy" in result.answer
    assert "raw provider response" not in result.answer
    assert result.debug["error"] == "rate_limit"
