"""Check sentence streaming uses the same final guard result as normal calls."""

import asyncio

import pytest

import app.pipeline as pipeline
import app.agent as agent
from app.guardrails.input_guard import InputGuardResult


def _allow_input(*_args, **_kwargs):
    async def allow():
        return InputGuardResult(text="help me")
    return allow()


def _install_fake_agent(monkeypatch, pieces, answer="Hello. Done."):
    async def fake_agent(*_args, event_callback=None, **_kwargs):
        for piece in pieces:
            await event_callback({"type": "chunk", "text": piece})
        return answer, [], [], [], "test-provider"

    monkeypatch.setattr(pipeline, "check_input", _allow_input)
    monkeypatch.setattr(pipeline, "run_agent", fake_agent)


@pytest.mark.asyncio
async def test_stream_final_matches_nonstream_result(monkeypatch) -> None:
    _install_fake_agent(monkeypatch, ["Hello. ", "Done."])
    stream = [event async for event in pipeline.handle_message_stream("help me", "E102")]
    ordinary = await pipeline.handle_message("help me", "E102")
    final = next(event["result"] for event in stream if event["type"] == "final")
    assert final.answer == ordinary.answer == "Hello. Done."
    assert [event["text"] for event in stream if event["type"] == "sentence"] == ["Hello.", "Done."]


@pytest.mark.asyncio
async def test_pii_split_between_chunks_is_redacted(monkeypatch) -> None:
    _install_fake_agent(monkeypatch, ["Contact me at 2345 ", "6789 0123 if needed."] ,
                        "Contact me at 2345 6789 0123 if needed.")
    events = [event async for event in pipeline.handle_message_stream("help me", "E102")]
    sentence = " ".join(event["text"] for event in events if event["type"] == "sentence")
    assert "[AADHAAR REDACTED]" in sentence
    assert "2345 6789 0123" not in sentence


@pytest.mark.asyncio
async def test_canary_split_between_chunks_stops_stream(monkeypatch) -> None:
    _install_fake_agent(monkeypatch, ["Safe. CANARY-", "7f3a91c2 secret."],
                        "Safe. CANARY-7f3a91c2 secret.")
    events = [event async for event in pipeline.handle_message_stream("help me", "E102")]
    final = next(event["result"] for event in events if event["type"] == "final")
    assert final.verdict == "injection"
    assert "CANARY" not in " ".join(event.get("text", "") for event in events)


@pytest.mark.asyncio
async def test_closing_stream_cancels_agent_task(monkeypatch) -> None:
    cancelled = asyncio.Event()

    async def blocked_agent(*_args, event_callback=None, **_kwargs):
        try:
            await event_callback({"type": "chunk", "text": "First sentence. "})
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(pipeline, "check_input", _allow_input)
    monkeypatch.setattr(pipeline, "run_agent", blocked_agent)
    stream = pipeline.handle_message_stream("help me", "E102")
    async for event in stream:
        if event["type"] == "sentence":
            await stream.aclose()
            break
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_voice_stream_strips_markdown_and_source_line(monkeypatch) -> None:
    _install_fake_agent(monkeypatch, ["**Helpful answer.** ", "Sources: secret.md."],
                        "**Helpful answer.**\n\nSources: secret.md.")
    events = [event async for event in pipeline.handle_message_stream(
        "help me", "E102", channel="voice"
    )]
    sentences = [event["text"] for event in events if event["type"] == "sentence"]
    assert sentences == ["Helpful answer."]


@pytest.mark.asyncio
async def test_policy_tool_runs_as_async_stream_tool(monkeypatch) -> None:
    statuses = []
    async def report(event):
        statuses.append(event["text"])

    monkeypatch.setattr(agent, "search", lambda _query: [{
        "source": "leave_policy.md", "section": "Carry Forward", "distance": 0.1,
        "text": "Earned leave carries forward up to five days.",
    }])
    tool = agent._policy_tool([], [], [], report)
    result = await tool.ainvoke({"query": "carry forward"})
    assert "<context>" in result and "five days" in result
    assert statuses == ["Searching company policies…"]
