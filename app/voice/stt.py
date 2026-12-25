"""Local speech-to-text helpers using faster-whisper."""

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import tempfile
import wave

from faster_whisper import WhisperModel

from app.config import WHISPER_COMPUTE_TYPE, WHISPER_MODEL

MIN_AUDIO_SECONDS = 0.4
MAX_NO_SPEECH_PROBABILITY = 0.6
PHANTOM_PHRASES = (
    "thanks for watching", "see you in the next one", "in the comments",
    "subscribe", "like and subscribe", "thank you", "you",
)


@dataclass
class TranscriptionResult:
    """Recognized words or a safe reason why the recording was ignored."""

    text: str = ""
    reason: str = "no speech detected"


@lru_cache(maxsize=1)
def get_model() -> WhisperModel:
    """Load the small CPU model once for the running app process."""
    return WhisperModel(WHISPER_MODEL, device="cpu", compute_type=WHISPER_COMPUTE_TYPE)


def _duration_seconds(audio_bytes: bytes) -> float:
    """Read WAV duration without decoding audio samples."""
    with wave.open(BytesIO(audio_bytes), "rb") as audio:
        if audio.getframerate() <= 0:
            return 0.0
        return audio.getnframes() / audio.getframerate()


def is_phantom_phrase(text: str) -> bool:
    """Catch common Whisper hallucinations when a clip has no clear speech."""
    normalized = " ".join("".join(char.lower() if char.isalnum() else " " for char in text).split())
    return normalized in PHANTOM_PHRASES or normalized.endswith(" in the comments") or normalized in {
        "we will see you in the next one", "we ll see you in the next one",
        "we will see you in the next video", "we ll see you in the next video",
        "let s talk about it in the comments and we ll see you in the next one",
    }


def transcribe(audio_bytes: bytes) -> TranscriptionResult:
    """Transcribe a WAV clip, rejecting silence and common phantom phrases."""
    if not audio_bytes:
        return TranscriptionResult(reason="empty recording")
    try:
        duration = _duration_seconds(audio_bytes)
    except (wave.Error, EOFError):
        return TranscriptionResult(reason="invalid WAV recording")
    if duration < MIN_AUDIO_SECONDS:
        return TranscriptionResult(reason="recording shorter than 0.4 seconds")

    with tempfile.TemporaryDirectory(prefix="helpbee-stt-") as folder:
        audio_path = Path(folder) / "recording.wav"
        audio_path.write_bytes(audio_bytes)
        segments, _info = get_model().transcribe(
            str(audio_path),
            language="en",
            beam_size=5,
            initial_prompt=(
                "Nimbus Labs HR and IT helpdesk. Sick leave, casual leave, earned leave, "
                "leave balance, holiday, reimbursement, WiFi, VPN, password reset, laptop, "
                "ticket, complaint, E101, E102, E103, E104, E105."
            ),
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            condition_on_previous_text=False,
            no_speech_threshold=MAX_NO_SPEECH_PROBABILITY,
        )
        accepted = [
            segment for segment in segments
            if getattr(segment, "no_speech_prob", 0.0) < MAX_NO_SPEECH_PROBABILITY
            and segment.text.strip()
        ]
    if not accepted:
        return TranscriptionResult(reason="voice activity detection found no speech")
    text = " ".join(segment.text.strip() for segment in accepted).strip()
    if is_phantom_phrase(text):
        return TranscriptionResult(reason="filtered likely Whisper phantom phrase")
    return TranscriptionResult(text=text, reason="speech recognized")
