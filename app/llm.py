"""Create the configured chat models for the agent and guardrail classifier."""

from langchain_core.language_models import BaseChatModel

from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GUARD_MODEL,
    LLM_PROVIDER,
    OPENAI_COMPAT_API_KEY,
    OPENAI_COMPAT_BASE_URL,
    OPENAI_COMPAT_GUARD_MODEL,
    OPENAI_COMPAT_MODEL,
)


def _model(model_name: str, temperature: float, retries: int = 3) -> BaseChatModel:
    """Build one chat model from the selected provider settings."""
    if LLM_PROVIDER == "gemini":
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model_name, google_api_key=GEMINI_API_KEY,
            temperature=temperature, max_retries=retries, request_timeout=30,
        )
    if LLM_PROVIDER == "openai_compat":
        if not OPENAI_COMPAT_BASE_URL or not OPENAI_COMPAT_MODEL:
            raise ValueError("Set OPENAI_COMPAT_BASE_URL and OPENAI_COMPAT_MODEL.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model_name, base_url=OPENAI_COMPAT_BASE_URL,
            api_key=OPENAI_COMPAT_API_KEY or "not-needed",
            temperature=temperature, max_retries=retries,
        )
    raise ValueError("LLM_PROVIDER must be 'gemini' or 'openai_compat'.")


def get_llm() -> BaseChatModel:
    """Return the main model at a low temperature."""
    model = OPENAI_COMPAT_MODEL if LLM_PROVIDER == "openai_compat" else GEMINI_MODEL
    return _model(model, 0.1)


def get_guard_llm() -> BaseChatModel:
    """Return the smaller model used later by the input classifier."""
    model = (OPENAI_COMPAT_GUARD_MODEL or OPENAI_COMPAT_MODEL
             if LLM_PROVIDER == "openai_compat" else GUARD_MODEL)
    return _model(model, 0.0, retries=0)
