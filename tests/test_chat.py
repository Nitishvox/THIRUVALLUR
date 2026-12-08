"""Unit tests for the Thirukkural chat retrieval, greeting detection, and Groq formatting."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.dev_preview import (
    FACTS_CACHE,
    generate_chat_reply,
    generate_voice_agent_reply,
    is_casual_message,
    select_relevant_kurals,
)


class _FakeCompletions:
    def create(self, model, messages, max_tokens, temperature):
        assert model == "openai/gpt-oss-20b"
        assert max_tokens >= 512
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
    def test_casual_greetings_return_no_kurals(self):
        for msg in ("hi", "Hi!", "hello", "vanakkam", "thanks bro", "how are you?"):
            self.assertTrue(is_casual_message(msg), msg)
            self.assertEqual(select_relevant_kurals(msg, limit=3), [], msg)

    def test_explicit_kural_id_retrieval(self):
        hits = select_relevant_kurals("Explain Kural 305 please", limit=3)
        self.assertEqual(hits[0]["id"], 305)

    def test_keyword_retrieval_and_non_matching_returns_empty(self):
        hits = select_relevant_kurals("How to build true friendship?", limit=3)
        self.assertEqual(len(hits), 3)
        self.assertEqual(select_relevant_kurals("xyzzy nonmatching", limit=3), [])

    def test_generate_chat_reply_for_greeting_and_question(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "GROQ_CHAT_MODEL": "openai/gpt-oss-20b"}):
            with patch("scripts.dev_preview.Groq", _FakeGroq):
                greeting_res = generate_chat_reply("hi", [])
                self.assertEqual(greeting_res["kurals"], [])

                question_res = generate_chat_reply("How should a leader handle anger?", [])
                self.assertEqual(question_res["model"], "openai/gpt-oss-20b")
                self.assertEqual(len(question_res["kurals"]), 3)

    def test_local_free_chat_fallback_and_facts_cache(self):
        with patch.dict(os.environ, {}, clear=True):
            res = generate_chat_reply("How to handle anger?", [])
            self.assertEqual(res["model"], "local-open-corpus")
            self.assertEqual(len(res["kurals"]), 3)

        self.assertEqual(FACTS_CACHE["corpus"]["total_kurals"], 1330)
        self.assertEqual(FACTS_CACHE["corpus"]["exact_4_plus_3_seer_kurals"], 1326)
        self.assertEqual(FACTS_CACHE["corpus"]["shortest_kural"]["id"], 1304)
        self.assertEqual(FACTS_CACHE["corpus"]["longest_kural"]["id"], 924)

    def test_live_voice_agent_with_llm_and_local_fallback(self):
        with patch.dict(os.environ, {}, clear=True):
            local_ta = generate_voice_agent_reply("மன அழுத்தம் அமைதி வேண்டும்", [], language="ta")
            self.assertEqual(local_ta["model"], "local-open-corpus")
            self.assertEqual(local_ta["spoken_lang"], "ta-IN")
            self.assertGreaterEqual(len(local_ta["kurals"]), 1)

            local_en = generate_voice_agent_reply("I feel stressed", [], language="en")
            self.assertEqual(local_en["spoken_lang"], "en-IN")

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "GROQ_CHAT_MODEL": "openai/gpt-oss-20b"}):
            with patch("scripts.dev_preview.Groq", _FakeGroq):
                llm_res = generate_voice_agent_reply("How should I handle anger?", [], language="en")
                self.assertEqual(llm_res["model"], "openai/gpt-oss-20b")
                self.assertIn("Kural 305", llm_res["spoken_reply"])


if __name__ == "__main__":
    unittest.main()
