"""Unit tests for the Groq-powered Thirukkural voice agent helpers."""

import os
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from crewai_app.tools import (
    ThirukkuralKnowledgeBase,
    build_local_wellbeing_response,
    pure_tamil_speech,
    spoken_tracks,
    tamil_number_words,
)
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
        out = build_local_wellbeing_response(kb, "மன அழுத்தத்திற்கு ஒரு குறள் சொல்லுங்கள்")
        self.assertEqual(out["theme"], "calm")
        self.assertGreaterEqual(len(out["kurals"]), 1)
        # Spoken Tamil should be a natural sentence that includes the practice tip.
        self.assertIn("மூச்ச", out["tamil_speech"])
        self.assertNotIn("**", out["tamil_speech"])

        res = run_wellbeing_voice_agent(text_query="கோபத்தைக் கட்டுப்படுத்த குறள் சொல்லுங்கள்", speak=False)
        self.assertEqual(res["theme"], "anger")
        self.assertIn("305", " ".join(str(k["id"]) for k in res["kurals"]))

    def test_inflected_stress_phrasing_routes_to_calm_not_greeting(self):
        """Spoken Tamil adds case suffixes (அழுத்தமாக), which must still match the calm theme."""
        from scripts.dev_preview import detect_voice_intent, generate_voice_agent_reply

        for message in (
            "எனக்கு மன அழுத்தமாக இருக்கு",
            "மன அழுத்தம் அதிகமாக இருக்கிறது",
            "I feel stressed and cannot sleep",
        ):
            self.assertIsNone(detect_voice_intent(message), message)
            out = generate_voice_agent_reply(message, [], language="ta")
            self.assertEqual(out["theme"], "calm", message)

    def test_general_theme_speech_has_no_awkward_title_phrase(self):
        """With no theme match the spoken line must not read out the generic guide title."""
        kb = ThirukkuralKnowledgeBase()
        out = build_local_wellbeing_response(kb, "எனக்கு ஒன்றும் புரியவில்லை")
        self.assertEqual(out["theme"], "general")
        self.assertNotIn("திருக்குறள் நலவாழ்வு வழிகாட்டி பற்றி", out["tamil_speech"])
        # No Kural asked for: no Kural line, no heading dump in speech.
        self.assertNotIn("வள்ளுவர் சொல்கிறார்", out["tamil_speech"])
        self.assertEqual(out["kurals"], [])

    def test_tamil_track_never_contains_english_or_digits(self):
        """Piper Tamil has Tamil phonemes only, so the Tamil track must stay pure Tamil."""
        import re

        kb = ThirukkuralKnowledgeBase()
        messages = (
            "kural 301",
            "I feel angry and cannot focus",
            "மன அமைதி வேண்டும்",
            "நன்றி",
            "எனக்கு ஒன்றும் புரியவில்லை",
        )
        for message in messages:
            out = build_local_wellbeing_response(kb, message)
            ta = out["spoken_tracks"]["ta"]
            en = out["spoken_tracks"]["en"]
            self.assertTrue(ta, message)
            self.assertEqual(re.findall(r"[A-Za-z0-9]", ta), [], message)
            self.assertTrue(re.search(r"[\u0B80-\u0BFF]", ta), message)
            # The English version must exist and stay English.
            self.assertTrue(en.strip(), message)
            self.assertNotEqual(ta.strip(), en.strip(), message)

    def test_number_words_cover_practice_counts(self):
        self.assertEqual(tamil_number_words(4), "நான்கு")
        self.assertEqual(tamil_number_words(21), "இருபத்து ஒன்று")
        self.assertEqual(tamil_number_words(99), "தொண்ணூற்று ஒன்பது")
        self.assertEqual(
            pure_tamil_speech("Kural 301 says: 4 விநாடி மூச்சு!"),
            "நான்கு விநாடி மூச்சு!",
        )

    def test_agent_api_returns_both_spoken_tracks(self):
        from scripts.dev_preview import generate_voice_agent_reply

        ta_reply = generate_voice_agent_reply("kural 301", [], language="ta")
        self.assertEqual(ta_reply["spoken_lang"], "ta-IN")
        self.assertEqual(ta_reply["spoken_reply"], ta_reply["spoken_tracks"]["ta"])
        self.assertNotIn("Kural", ta_reply["spoken_reply"])

        en_reply = generate_voice_agent_reply("kural 301", [], language="en")
        self.assertEqual(en_reply["spoken_lang"], "en-IN")
        self.assertEqual(en_reply["spoken_reply"], en_reply["spoken_tracks"]["en"])
        self.assertIn("Kural 301", en_reply["spoken_reply"])
        # Both tracks exist on either language, so the UI can switch without a new request.
        self.assertTrue(en_reply["spoken_tracks"]["ta"])

    def test_piper_guard_strips_latin_before_synthesis(self):
        from crewai_app.tts import tamil_voice_text

        spoken = tamil_voice_text("Kural 301 says: இதன் பொருள்: Guard your anger. 4 விநாடி மூச்சு!")
        self.assertNotRegex(spoken, r"[A-Za-z0-9]")
        self.assertIn("விநாடி மூச்சு", spoken)

    def test_tamil_number_words_up_to_1330_and_bilingual_segments(self):
        from crewai_app.tts import split_bilingual_segments

        self.assertEqual(tamil_number_words(305), "முன்னூற்று ஐந்து")
        self.assertEqual(tamil_number_words(1330), "ஆயிரத்து முன்னூற்று முப்பது")

        segs = split_bilingual_segments("வணக்கம், today office stress அதிகம். குறள் 305 படியுங்கள்.")
        langs = [s["lang"] for s in segs]
        self.assertIn("ta-IN", langs)
        self.assertIn("en-IN", langs)
        en_text = " ".join(s["text"] for s in segs if s["lang"] == "en-IN")
        ta_text = " ".join(s["text"] for s in segs if s["lang"] == "ta-IN")
        self.assertIn("office stress", en_text)
        self.assertIn("முன்னூற்று ஐந்து", ta_text)


if __name__ == "__main__":
    unittest.main()
