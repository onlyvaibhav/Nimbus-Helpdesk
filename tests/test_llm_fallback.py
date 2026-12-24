"""Check provider ordering and skip behavior without making network calls."""

import asyncio

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

import app.llm as llm


def test_models_follow_configured_provider_order(monkeypatch) -> None:
    monkeypatch.setattr(llm, "LLM_FALLBACK_ORDER", "openrouter,gemini,groq")
    monkeypatch.setattr(llm, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "gemini-test")
    monkeypatch.setattr(llm, "GROQ_API_KEY", "groq-test")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_API_KEY", "")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_BASE_URL", "")
    monkeypatch.setattr(llm, "_make_model", lambda provider, *_args: provider)

    assert [provider for provider, _model in llm._models()] == ["openrouter", "gemini", "groq"]


def test_unconfigured_providers_are_skipped(monkeypatch) -> None:
    monkeypatch.setattr(llm, "LLM_FALLBACK_ORDER", "gemini,groq,openrouter")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm, "GROQ_API_KEY", "")
    monkeypatch.setattr(llm, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_API_KEY", "")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_BASE_URL", "")
    monkeypatch.setattr(llm, "_make_model", lambda provider, *_args: provider)

    assert [provider for provider, _model in llm._models()] == ["openrouter"]


def test_unknown_provider_name_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(llm, "LLM_FALLBACK_ORDER", "gemini,unknown")

    try:
        llm._provider_order()
    except ValueError as error:
        assert "unknown" in str(error)
    else:
        raise AssertionError("unknown provider should be rejected")


def test_gemini_model_fallback_precedes_next_provider(monkeypatch) -> None:
    monkeypatch.setattr(llm, "LLM_FALLBACK_ORDER", "gemini,groq")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "gemini-test")
    monkeypatch.setattr(llm, "GEMINI_FALLBACK_MODEL", "gemini-backup")
    monkeypatch.setattr(llm, "GROQ_API_KEY", "groq-test")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_API_KEY", "")
    monkeypatch.setattr(llm, "OPENAI_COMPAT_BASE_URL", "")
    monkeypatch.setattr(llm, "_make_model", lambda provider, model, *_args: f"{provider}:{model}")

    models = llm._models()
    assert [provider for provider, _model in models] == ["gemini", "gemini fallback", "groq"]
    assert models[1][1] == "gemini:gemini-backup"


def test_guard_falls_back_after_rate_limit(monkeypatch) -> None:
    class RateLimitError(Exception):
        status_code = 429

    def limited(_value):
        raise RateLimitError("provider details stay internal")

    monkeypatch.setattr(llm, "_models", lambda guard=False: [
        ("gemini", RunnableLambda(limited)),
        ("groq", RunnableLambda(lambda _value: AIMessage(content='{"verdict":"ok","reason":"normal"}'))),
    ])

    response = asyncio.run(llm.get_guard_llm().ainvoke("question"))
    assert '"verdict":"ok"' in response.content
    assert response.response_metadata["provider"] == "groq"
