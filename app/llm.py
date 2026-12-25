"""Create the ordered LLM providers used by the agent and input guard."""

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable, RunnableLambda

from app.config import (
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_GUARD_MODEL,
    GROQ_MODEL,
    GUARD_MODEL,
    LLM_FALLBACK_ORDER,
    OPENAI_COMPAT_API_KEY,
    OPENAI_COMPAT_BASE_URL,
    OPENAI_COMPAT_GUARD_MODEL,
    OPENAI_COMPAT_MODEL,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
    OPENROUTER_GUARD_MODEL,
    OPENROUTER_MODEL,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def _provider_order() -> list[str]:
    """Read the fallback order and reject unknown provider names."""
    order = [name.strip().lower() for name in LLM_FALLBACK_ORDER.split(",") if name.strip()]
    supported = {"gemini", "groq", "openrouter", "openai_compat"}
    unknown = [name for name in order if name not in supported]
    if unknown:
        raise ValueError(f"Unsupported LLM_FALLBACK_ORDER provider: {unknown[0]}")
    return order


def _make_model(
    provider: str, model_name: str, temperature: float, retries: int
) -> BaseChatModel:
    """Create one chat model without exposing provider keys to the caller."""
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=GEMINI_API_KEY,
            temperature=temperature,
            max_retries=retries,
            request_timeout=15,
        )
    from langchain_openai import ChatOpenAI

    if provider == "groq":
        legacy_groq = "groq" in OPENAI_COMPAT_BASE_URL.lower()
        api_key = GROQ_API_KEY or (OPENAI_COMPAT_API_KEY if legacy_groq else "")
        base_url = GROQ_BASE_URL
    elif provider == "openrouter":
        legacy_openrouter = "openrouter" in OPENAI_COMPAT_BASE_URL.lower()
        api_key = OPENROUTER_API_KEY or (OPENAI_COMPAT_API_KEY if legacy_openrouter else "")
        base_url = OPENROUTER_BASE_URL
    else:
        api_key = OPENAI_COMPAT_API_KEY
        base_url = OPENAI_COMPAT_BASE_URL
    if not api_key:
        raise ValueError(f"No API key configured for {provider}.")
    return ChatOpenAI(
        model=model_name,
        base_url=base_url,
        api_key=api_key,
        temperature=temperature,
        max_retries=retries,
    )


def _provider_settings(provider: str, guard: bool) -> tuple[str, str] | None:
    """Return the provider's configured API key and model for one task."""
    if provider == "gemini":
        model = GUARD_MODEL if guard else GEMINI_MODEL
        return (GEMINI_API_KEY, model) if GEMINI_API_KEY else None
    if provider == "groq":
        legacy_groq = "groq" in OPENAI_COMPAT_BASE_URL.lower()
        key = GROQ_API_KEY or (OPENAI_COMPAT_API_KEY if legacy_groq else "")
        if guard:
            model = GROQ_GUARD_MODEL or OPENAI_COMPAT_GUARD_MODEL or GROQ_MODEL
        else:
            model = GROQ_MODEL or OPENAI_COMPAT_MODEL
        return (key, model) if key and model else None
    if provider == "openrouter":
        legacy_openrouter = "openrouter" in OPENAI_COMPAT_BASE_URL.lower()
        key = OPENROUTER_API_KEY or (OPENAI_COMPAT_API_KEY if legacy_openrouter else "")
        model = OPENROUTER_GUARD_MODEL or OPENROUTER_MODEL
        return (key, model) if key and model else None
    if guard:
        model = OPENAI_COMPAT_GUARD_MODEL or OPENAI_COMPAT_MODEL
    else:
        model = OPENAI_COMPAT_MODEL
    return (OPENAI_COMPAT_API_KEY, model) if OPENAI_COMPAT_API_KEY and OPENAI_COMPAT_BASE_URL and model else None


def _models(guard: bool = False) -> list[tuple[str, BaseChatModel]]:
    """Create every configured provider in the requested failover order."""
    candidates = []
    for provider in _provider_order():
        configured = _provider_settings(provider, guard)
        if configured is None:
            continue
        _key, model_name = configured
        # The input guard handles retries; provider chains handle answer-call failover.
        retries = 0 if guard else 1
        candidates.append((provider, _make_model(provider, model_name, 0.0 if guard else 0.1, retries)))
        if provider == "gemini" and GEMINI_FALLBACK_MODEL and GEMINI_FALLBACK_MODEL != model_name:
            candidates.append(("gemini fallback", _make_model(
                "gemini", GEMINI_FALLBACK_MODEL, 0.0 if guard else 0.1, retries
            )))
    if not candidates:
        raise ValueError(
            "No LLM provider is configured. Add at least one provider key to .env."
        )
    return candidates


def get_llm_candidates() -> list[BaseChatModel]:
    """Return main answer models ordered from primary to final fallback."""
    return [model for _provider, model in _models(guard=False)]


def get_named_llm_candidates() -> list[tuple[str, BaseChatModel]]:
    """Return provider names with answer models for UI diagnostics."""
    return _models(guard=False)


def _tag_provider(message: object, provider: str) -> object:
    """Attach the successful provider name to a model response for diagnostics."""
    metadata = getattr(message, "response_metadata", None)
    if isinstance(metadata, dict):
        metadata["provider"] = provider
    return message


def get_llm() -> BaseChatModel:
    """Return the first configured answer model for startup validation."""
    return get_llm_candidates()[0]


def get_resilient_llm() -> Runnable:
    """Return a startup probe chain that can test configured provider fallbacks."""
    models = get_llm_candidates()
    if len(models) == 1:
        return models[0]
    return models[0].with_fallbacks(models[1:], exceptions_to_handle=(Exception,))


def get_guard_llm() -> Runnable:
    """Return the input-classifier model with the same ordered failover."""
    models = [
        model | RunnableLambda(lambda message, name=provider: _tag_provider(message, name))
        for provider, model in _models(guard=True)
    ]
    if len(models) == 1:
        return models[0]
    return models[0].with_fallbacks(models[1:], exceptions_to_handle=(Exception,))
