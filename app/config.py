# -*- coding: utf-8 -*-
"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Pydantic Settings class loading all config from .env and env environment."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    # Providers are attempted in this order whenever one request fails.
    LLM_FALLBACK_ORDER: str = "gemini,groq,openrouter"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GEMINI_FALLBACK_MODEL: str = ""
    GUARD_MODEL: str = "gemini-3.5-flash-lite"

    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    GROQ_GUARD_MODEL: str = ""

    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "openrouter/free"
    OPENROUTER_GUARD_MODEL: str = ""

    # openai_compat fallback
    OPENAI_COMPAT_BASE_URL: str = ""
    OPENAI_COMPAT_API_KEY: str = ""
    OPENAI_COMPAT_MODEL: str = ""
    OPENAI_COMPAT_GUARD_MODEL: str = ""

    # RAG
    RAG_TOP_K: int = 4
    RAG_MAX_DISTANCE: float = 0.6

    # Voice
    WHISPER_MODEL: str = "small"
    WHISPER_COMPUTE_TYPE: str = "int8"
    TTS_VOICE: str = "en-IN-NeerjaNeural"

    # App
    APP_NAME: str = "Nimbus Helpdesk"
    UI: str = "web"
    DEFAULT_EMPLOYEE_ID: str = "E102"
    LOG_LEVEL: str = "INFO"

    # Eval
    EVAL_SLEEP_SECONDS: int = 6

    # Database (demo credentials, not published outside Docker)
    POSTGRES_USER: str = "helpdesk"
    POSTGRES_PASSWORD: str = "helpdesk_pw"


settings = Settings()

# Convenience exports
LLM_FALLBACK_ORDER = settings.LLM_FALLBACK_ORDER
GEMINI_API_KEY = settings.GEMINI_API_KEY
GEMINI_MODEL = settings.GEMINI_MODEL
GEMINI_FALLBACK_MODEL = settings.GEMINI_FALLBACK_MODEL
GUARD_MODEL = settings.GUARD_MODEL
GROQ_API_KEY = settings.GROQ_API_KEY
GROQ_MODEL = settings.GROQ_MODEL
GROQ_GUARD_MODEL = settings.GROQ_GUARD_MODEL
OPENROUTER_API_KEY = settings.OPENROUTER_API_KEY
OPENROUTER_BASE_URL = settings.OPENROUTER_BASE_URL
OPENROUTER_MODEL = settings.OPENROUTER_MODEL
OPENROUTER_GUARD_MODEL = settings.OPENROUTER_GUARD_MODEL
OPENAI_COMPAT_BASE_URL = settings.OPENAI_COMPAT_BASE_URL
OPENAI_COMPAT_API_KEY = settings.OPENAI_COMPAT_API_KEY
OPENAI_COMPAT_MODEL = settings.OPENAI_COMPAT_MODEL
OPENAI_COMPAT_GUARD_MODEL = settings.OPENAI_COMPAT_GUARD_MODEL
RAG_TOP_K = settings.RAG_TOP_K
RAG_MAX_DISTANCE = settings.RAG_MAX_DISTANCE
WHISPER_MODEL = settings.WHISPER_MODEL
WHISPER_COMPUTE_TYPE = settings.WHISPER_COMPUTE_TYPE
TTS_VOICE = settings.TTS_VOICE
APP_NAME = settings.APP_NAME
UI = settings.UI
DEFAULT_EMPLOYEE_ID = settings.DEFAULT_EMPLOYEE_ID
LOG_LEVEL = settings.LOG_LEVEL
EVAL_SLEEP_SECONDS = settings.EVAL_SLEEP_SECONDS
POSTGRES_USER = settings.POSTGRES_USER
POSTGRES_PASSWORD = settings.POSTGRES_PASSWORD
