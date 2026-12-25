"""FastAPI backend serving the static chat UI and guarded SSE endpoints."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlparse

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import APP_NAME, DEFAULT_EMPLOYEE_ID
from app.guardrails.input_guard import classify_error
from app.llm import get_resilient_llm
from app.pipeline import PipelineResult, handle_message_stream
from app.rag.ingest import ingest
from app.voice.stt import get_model, transcribe
from app.voice.tts import synthesize

STATIC_DIR = Path(__file__).parent / "static"
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assests"
MAX_AUDIO_BYTES = 5 * 1024 * 1024  # 5 MB
RATE_LIMIT_REQUESTS = 30
RATE_LIMIT_WINDOW_SECONDS = 60.0

EMPLOYEES = [
    {"id": "E101", "name": "Priya Sharma", "first_name": "Priya", "role": "Senior Engineer"},
    {"id": "E102", "name": "Rohan Mehta", "first_name": "Rohan", "role": "Software Engineer"},
    {"id": "E103", "name": "Ananya Iyer", "first_name": "Ananya", "role": "HR Executive"},
    {"id": "E104", "name": "Karan Verma", "first_name": "Karan", "role": "Accountant"},
    {"id": "E105", "name": "Sneha Reddy", "first_name": "Sneha", "role": "IT Support Engineer"},
]
VALID_EMPLOYEE_IDS = {emp["id"] for emp in EMPLOYEES}

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)

_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_app_state: dict[str, Any] = {"llm_status": "unknown", "chunk_count": 0}


class ChatRequest(BaseModel):
    text: str = Field(default="", max_length=2000)
    employee_id: str
    history: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    channel: str = Field(default="text")


class TTSRequest(BaseModel):
    text: str = Field(default="", max_length=1000)


def _check_rate_limit(request: Request) -> None:
    """Apply a simple per-IP sliding-window limit on API calls."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _rate_buckets[client_ip]
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a moment and try again.",
        )
    bucket.append(now)


def _check_same_origin(request: Request) -> None:
    """Reject cross-origin browser POSTs when an Origin header is sent."""
    origin = request.headers.get("origin")
    if not origin:
        return
    origin_host = urlparse(origin).netloc.lower()
    request_host = request.headers.get("host", "").lower()
    if origin_host and request_host and origin_host != request_host:
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")


async def _wait_for_mcp(timeout_seconds: int = 30) -> None:
    """Wait for the MCP server to respond before serving traffic."""
    from langchain_mcp_adapters.client import MultiServerMCPClient

    mcp_url = os.getenv("MCP_SERVER_URL", "http://mcp:8000/mcp")
    client = MultiServerMCPClient({"helpdesk": {"transport": "streamable_http", "url": mcp_url}})
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    delay = 1.0
    while asyncio.get_running_loop().time() < deadline:
        try:
            if await client.get_tools():
                return
        except Exception:
            pass
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining > 0:
            await asyncio.sleep(min(delay, remaining))
            delay = min(delay * 2, 8.0)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize provider probe, Whisper model, MCP wait, and policy index."""
    if os.getenv("SKIP_STARTUP_INIT") == "1":
        yield
        return
    try:
        await asyncio.to_thread(lambda: get_resilient_llm().invoke("Reply with OK."))
        _app_state["llm_status"] = "OK"
    except Exception as exc:
        _app_state["llm_status"] = classify_error(exc)
    try:
        await asyncio.to_thread(get_model)
    except Exception:
        pass
    await _wait_for_mcp(timeout_seconds=30)
    try:
        _app_state["chunk_count"] = await asyncio.to_thread(ingest)
    except Exception:
        _app_state["chunk_count"] = 0
    yield


app = FastAPI(title=APP_NAME, lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP_HEADER
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")


def _serialize_result(result: PipelineResult) -> dict[str, Any]:
    return {
        "answer": result.answer,
        "spoken": result.spoken,
        "sources": result.sources,
        "tools_called": result.tools_called,
        "verdict": result.verdict,
        "blocked": result.blocked,
        "provider": result.provider,
        "debug": result.debug,
    }


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
async def get_config() -> JSONResponse:
    default_id = DEFAULT_EMPLOYEE_ID if DEFAULT_EMPLOYEE_ID in VALID_EMPLOYEE_IDS else "E102"
    return JSONResponse({
        "app_name": APP_NAME,
        "employees": EMPLOYEES,
        "default_employee_id": default_id,
        "llm_status": _app_state["llm_status"],
        "chunk_count": _app_state["chunk_count"],
    })


@app.post("/api/chat")
async def chat(payload: ChatRequest, request: Request) -> StreamingResponse:
    _check_same_origin(request)
    _check_rate_limit(request)
    employee_id = payload.employee_id.upper()
    if employee_id not in VALID_EMPLOYEE_IDS:
        raise HTTPException(status_code=400, detail="Invalid employee ID.")
    channel = payload.channel if payload.channel in {"text", "voice"} else "text"

    async def event_stream() -> AsyncIterator[str]:
        stream = handle_message_stream(payload.text, employee_id, payload.history, channel)
        try:
            async for event in stream:
                if await request.is_disconnected():
                    await stream.aclose()
                    break
                if event["type"] in {"blocked", "final"}:
                    yield _sse({"type": event["type"], "result": _serialize_result(event["result"])})
                else:
                    yield _sse(event)
        except asyncio.CancelledError:
            await stream.aclose()
            raise
        except Exception:
            fallback = PipelineResult(
                answer="I'm having a temporary problem. Please try again in a minute.",
                spoken="I'm having a temporary problem. Please try again in a minute.",
                verdict="error",
                blocked=True,
                debug={"error": "stream_error"},
            )
            yield _sse({"type": "final", "result": _serialize_result(fallback)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/voice/transcribe")
async def voice_transcribe(request: Request, file: UploadFile = File(...)) -> JSONResponse:
    _check_same_origin(request)
    _check_rate_limit(request)
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file exceeds the 5 MB limit.")
    started = time.perf_counter()
    try:
        result = await asyncio.to_thread(transcribe, audio_bytes)
    except Exception:
        return JSONResponse(
            status_code=500,
            content={"text": "", "reason": "transcription_error", "stt_ms": 0},
        )
    stt_ms = round((time.perf_counter() - started) * 1000)
    return JSONResponse({"text": result.text, "reason": result.reason, "stt_ms": stt_ms})


@app.post("/api/tts")
async def tts(payload: TTSRequest, request: Request) -> Response:
    _check_same_origin(request)
    _check_rate_limit(request)
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is required.")
    try:
        audio = await synthesize(text)
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"detail": "Audio synthesis is temporarily unavailable."},
        )
    if not audio:
        return JSONResponse(status_code=503, content={"detail": "No audio generated."})
    return Response(content=audio, media_type="audio/mpeg")
