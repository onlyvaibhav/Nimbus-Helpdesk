"""Local speech-to-text helpers using faster-whisper."""

import tempfile
from functools import lru_cache
from pathlib import Path

from faster_whisper import WhisperModel

from app.config import WHISPER_COMPUTE_TYPE, WHISPER_MODEL


@lru_cache(maxsize=1)
def get_model() -> WhisperModel:
    """Load the small CPU model once for the running app process."""
    return WhisperModel(
        WHISPER_MODEL,
        device="cpu",
        compute_type=WHISPER_COMPUTE_TYPE,
    )


def transcribe(audio_bytes: bytes) -> str:
    """Transcribe a browser-recorded WAV file and return plain text."""
    if not audio_bytes:
        return ""
    with tempfile.TemporaryDirectory(prefix="helpbee-stt-") as folder:
        audio_path = Path(folder) / "recording.wav"
        audio_path.write_bytes(audio_bytes)
        segments, _info = get_model().transcribe(
            str(audio_path), language="en", vad_filter=True
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
