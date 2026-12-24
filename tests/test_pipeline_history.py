"""Handle the string and message-block history shapes used by the CLI and Gradio."""

from app.pipeline import _history_text


def test_history_text_keeps_plain_strings() -> None:
    assert _history_text("How much leave do I have?") == "How much leave do I have?"


def test_history_text_extracts_gradio_text_blocks() -> None:
    value = [{"text": "first"}, {"text": "second"}, {"file": "ignored.wav"}]
    assert _history_text(value) == "first second"
