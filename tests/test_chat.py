"""Unit tests for the Thirukkural chat retrieval and Groq reply formatting."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.dev_preview import generate_chat_reply, select_relevant_kurals


class _FakeCompletions:
    def create(self, model, messages, max_tokens, temperature):
        assert model == "openai/gpt-oss-20b"
        assert max_tokens >= 512
        assert "Kural #" in messages[0]["content"]
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Guard against anger as taught in Kural #305."
                    )
                )
            ]
        )


class _FakeGroq:
    def __init__(self, api_key: str) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions())


class TestChatEndpointLogic(unittest.TestCase):
    def test_explicit_kural_id_retrieval(self):
        hits = select_relevant_kurals("Explain Kural 305 please", limit=3)
        self.assertEqual(hits[0]["id"], 305)

    def test_keyword_retrieval_and_fallback(self):
        hits = select_relevant_kurals("How to build true friendship?", limit=3)
        self.assertEqual(len(hits), 3)
        fallback = select_relevant_kurals("xyzzy nonmatching", limit=3)
        self.assertEqual([k["id"] for k in fallback], [1, 35, 391])

    def test_generate_chat_reply_uses_mocked_groq(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "GROQ_CHAT_MODEL": "openai/gpt-oss-20b"}):
            with patch("scripts.dev_preview.Groq", _FakeGroq):
                res = generate_chat_reply("How should a leader handle anger?", [])
                self.assertEqual(res["model"], "openai/gpt-oss-20b")
                self.assertIn("Kural #305", res["reply"])
                self.assertEqual(len(res["kurals"]), 3)


if __name__ == "__main__":
    unittest.main()
