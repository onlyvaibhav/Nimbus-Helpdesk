"""Speech synthesis helpers using the free edge-tts client."""

import edge_tts

from app.config import TTS_VOICE


async def synthesize(text: str) -> bytes:
    """Stream speech audio into memory and return its MP3 bytes."""
    if not text.strip():
        return b""
    communicate = edge_tts.Communicate(text, TTS_VOICE)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)
