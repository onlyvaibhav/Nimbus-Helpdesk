"""Check provider ordering and skip behavior without making network calls."""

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
