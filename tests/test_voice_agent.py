"""Unit tests for the Groq-powered Thirukkural voice agent helpers."""

import os
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from crewai_app.tools import ThirukkuralKnowledgeBase, build_local_wellbeing_response
from crewai_app.voice_agent import (
    _read_wav_pcm_float,
    clean_text_for_tts,
    run_wellbeing_voice_agent,
    synthesize_speech,
    transcribe_audio,
    transcribe_with_indicconformer,
)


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

    def test_wav_resampling_and_indicconformer_hf_router_mock(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "ta_sample.wav"
            samples = (np.sin(2 * np.pi * 440 * np.arange(8000) / 8000.0) * 10000).astype(np.int16)
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(8000)
                wf.writeframes(samples.tobytes())

            resampled, sr = _read_wav_pcm_float(wav_path)
            self.assertEqual(sr, 16000)
            self.assertEqual(len(resampled), 16000)

            fake_resp = SimpleNamespace(status_code=200, json=lambda: {"text": "மன அமைதி வேண்டும்"}, text="")
            with patch.dict("sys.modules", {"torch": None, "nemo": None, "nemo.collections": None, "nemo.collections.asr": None}):
                with patch("requests.post", return_value=fake_resp):
                    res = transcribe_with_indicconformer(wav_path, language="ta", hf_token="hf_mock")
                    self.assertEqual(res["text"], "மன அமைதி வேண்டும்")
                    self.assertEqual(res["engine"], "ai4bharat-indicconformer-hf-inference")

    def test_local_wellbeing_guide_and_voice_agent_zero_key(self):
        kb = ThirukkuralKnowledgeBase()
        out = build_local_wellbeing_response(kb, "மன அமைதி வேண்டும்")
        self.assertEqual(out["theme"], "calm")
        self.assertGreaterEqual(len(out["kurals"]), 1)
        self.assertIn("நடைமுறைப் பயிற்சி", out["tamil_speech"])

        res = run_wellbeing_voice_agent(text_query="கோபம் கட்டுப்படுத்த", speak=False)
        self.assertEqual(res["theme"], "anger")
        self.assertIn("305", " ".join(str(k["id"]) for k in res["kurals"]))


if __name__ == "__main__":
    unittest.main()
