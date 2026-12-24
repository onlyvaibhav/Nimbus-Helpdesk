"""Speech synthesis helpers using the free edge-tts client."""

import tempfile
from pathlib import Path

import edge_tts

from app.config import TTS_VOICE


async def synthesize(text: str) -> bytes:
    """Create speech audio and return its MP3 bytes."""
    if not text.strip():
        return b""
    with tempfile.TemporaryDirectory(prefix="helpbee-tts-") as folder:
        audio_path = Path(folder) / "reply.mp3"
        communicate = edge_tts.Communicate(text, TTS_VOICE)
        await communicate.save(str(audio_path))
        return audio_path.read_bytes()
