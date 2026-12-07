"""Unit tests for the Groq-powered Thirukkural voice agent helpers."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from crewai_app.voice_agent import clean_text_for_tts, synthesize_speech, transcribe_audio


class _FakeSpeechResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def write_to_file(self, path: str) -> None:
        Path(path).write_bytes(self.payload)


class _FakeTranscriptions:
    def create(self, file, model, **kwargs):
        return SimpleNamespace(text=f"transcribed({model}, {file[0]})")


class _FakeSpeech:
    def create(self, model, voice, input, response_format):
        assert model == "canopylabs/orpheus-v1-english"
        assert voice == "troy"
        assert response_format == "wav"
        assert len(input) > 0
        return _FakeSpeechResponse(b"RIFFmockwav")


class _FakeGroqClient:
    def __init__(self) -> None:
        self.audio = SimpleNamespace(
            transcriptions=_FakeTranscriptions(),
            speech=_FakeSpeech(),
        )


class TestVoiceAgent(unittest.TestCase):
    def test_clean_text_for_tts_strips_markdown_and_truncates(self):
        raw = "### **Kural #305**\n> Guard against *anger*!\n```python\nx=1\n```"
        cleaned = clean_text_for_tts(raw, max_chars=200)
        self.assertEqual(cleaned, "Kural 305 Guard against anger!")

    def test_transcribe_and_synthesize_with_mock_groq_client(self):
        client = _FakeGroqClient()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            audio_in = tmp_dir / "q.wav"
            audio_in.write_bytes(b"RIFFdummy")
            transcript = transcribe_audio(audio_in, client=client)
            self.assertIn("whisper-large-v3-turbo", transcript)
            self.assertIn("q.wav", transcript)

            audio_out = tmp_dir / "reply.wav"
            out_path = synthesize_speech("**Kural #1**: Learning begins with A.", audio_out, client=client)
            self.assertTrue(out_path.exists())
            self.assertEqual(out_path.read_bytes(), b"RIFFmockwav")

    def test_missing_groq_key_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio_in = Path(tmp) / "q.wav"
            audio_in.write_bytes(b"RIFFdummy")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    transcribe_audio(audio_in)
                self.assertIn("GROQ_API_KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
