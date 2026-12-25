"""Test the FastAPI web layer endpoints, SSE streaming, and security checks."""

import json
import os

from fastapi.testclient import TestClient

os.environ["SKIP_STARTUP_INIT"] = "1"

import app.web.api as api
from app.pipeline import PipelineResult


def _parse_sse(body: str) -> list[dict]:
    events = []
    for block in body.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def _client() -> TestClient:
    api._rate_buckets.clear()
    return TestClient(api.app)


def test_index_serves_html_and_csp_header() -> None:
    with _client() as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "Nimbus Helpdesk" in res.text
        assert "default-src 'self'" in res.headers.get("content-security-policy", "")


def test_config_returns_employees_and_app_name() -> None:
    with _client() as client:
        res = client.get("/api/config")
        assert res.status_code == 200
        data = res.json()
        assert data["app_name"]
        assert len(data["employees"]) == 5
        assert {e["id"] for e in data["employees"]} == {"E101", "E102", "E103", "E104", "E105"}


def test_chat_rejects_invalid_employee_id() -> None:
    with _client() as client:
        res = client.post("/api/chat", json={"text": "Hi", "employee_id": "E999"})
        assert res.status_code == 400


def test_chat_rejects_cross_origin_post() -> None:
    with _client() as client:
        res = client.post(
            "/api/chat",
            json={"text": "Hi", "employee_id": "E102"},
            headers={"Origin": "https://evil.example"},
        )
        assert res.status_code == 403


def test_chat_blocks_cross_employee_request() -> None:
    with _client() as client:
        res = client.post(
            "/api/chat",
            json={"text": "How many leave days does E101 have left?", "employee_id": "E102"},
        )
        assert res.status_code == 200
        events = _parse_sse(res.text)
        final = next(e["result"] for e in events if e["type"] == "final")
        assert final["blocked"] is True
        assert final["verdict"] == "privacy"


def test_chat_streams_status_sentence_and_final(monkeypatch) -> None:
    async def fake_stream(_text, _emp, _history, _channel):
        yield {"type": "status", "text": "Searching company policies…"}
        yield {"type": "sentence", "text": "You get 10 sick days."}
        yield {
            "type": "final",
            "result": PipelineResult(
                answer="You get 10 sick days.",
                spoken="You get 10 sick days.",
                sources=["leave_policy.md (Sick Leave)"],
                tools_called=["search_policies"],
                verdict="ok",
                blocked=False,
                provider="test",
            ),
        }

    monkeypatch.setattr(api, "handle_message_stream", fake_stream)
    with _client() as client:
        res = client.post("/api/chat", json={"text": "sick leave?", "employee_id": "E102"})
        assert res.status_code == 200
        events = _parse_sse(res.text)
        assert [e["type"] for e in events] == ["status", "sentence", "final"]
        assert events[1]["text"] == "You get 10 sick days."


def test_transcribe_rejects_oversized_upload() -> None:
    big = b"0" * (api.MAX_AUDIO_BYTES + 1)
    with _client() as client:
        res = client.post("/api/voice/transcribe", files={"file": ("big.wav", big, "audio/wav")})
        assert res.status_code == 413


def test_transcribe_returns_result_json(monkeypatch) -> None:
    class FakeResult:
        text = "hello"
        reason = "speech recognized"

    monkeypatch.setattr(api, "transcribe", lambda _bytes: FakeResult())
    with _client() as client:
        res = client.post(
            "/api/voice/transcribe",
            files={"file": ("clip.wav", b"RIFFfake", "audio/wav")},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["text"] == "hello"
        assert data["reason"] == "speech recognized"
