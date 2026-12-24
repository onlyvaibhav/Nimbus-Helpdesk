"""Reject silence and common speech-recognition hallucinations."""

from io import BytesIO
import struct
import wave

import pytest

import app.voice.stt as stt


def _wav(samples: list[int], rate: int = 16000) -> bytes:
    """Create a tiny mono PCM WAV fixture in memory."""
    output = BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(b"".join(struct.pack("<h", value) for value in samples))
    return output.getvalue()


@pytest.mark.parametrize("phrase", [
    "Thanks for watching!", "We'll see you in the next one.",
    "Write it in the comments", "Like and subscribe", "Thank you.", "you",
])
def test_phantom_phrases_are_filtered(phrase: str) -> None:
    assert stt.is_phantom_phrase(phrase)


def test_real_sentence_is_not_a_phantom_phrase() -> None:
    assert not stt.is_phantom_phrase("My laptop has stopped connecting to WiFi.")


@pytest.mark.parametrize("samples", [
    [0] * 8000,
    [0] * 8000,
    [12000 if i % 2 else -12000 for i in range(8000)],
])
def test_silence_and_noise_with_no_vad_segments_return_no_speech(monkeypatch, samples) -> None:
    class NoSpeechModel:
        def transcribe(self, *_args, **_kwargs):
            return iter(()), None

    monkeypatch.setattr(stt, "get_model", lambda: NoSpeechModel())
    result = stt.transcribe(_wav(samples))
    assert result.text == ""
    assert result.reason == "voice activity detection found no speech"


def test_short_audio_is_rejected_before_whisper(monkeypatch) -> None:
    monkeypatch.setattr(stt, "get_model", lambda: pytest.fail("Whisper should not run"))
    assert stt.transcribe(_wav([0] * 1000)).reason == "recording shorter than 0.4 seconds"
