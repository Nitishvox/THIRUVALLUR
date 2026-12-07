"""Unit tests for the grounded CrewAI Thirukkural knowledge base and tools."""

import unittest

from crewai_app.tools import (
    GetChapterKuralsTool,
    GetKuralByIdTool,
    GetValuesStructureTool,
    RandomKuralTool,
    SearchKuralsTool,
    ThirukkuralKnowledgeBase,
)


class TestCrewAITools(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = ThirukkuralKnowledgeBase()

    def test_lookup_by_id_and_chapter(self):
        k1 = self.kb.get_by_id(1)
        self.assertIsNotNone(k1)
        self.assertEqual(k1["book"], "Virtue")
        self.assertEqual(k1["chapter_number"], 1)
        self.assertIn("அகர முதல", k1["tamil_line_1"])

        ch1 = self.kb.get_chapter(1)
        self.assertEqual(len(ch1), 10)
        self.assertIsNone(self.kb.get_by_id(9999))

    def test_search_english_and_tamil_and_book_filter(self):
        en_hits = self.kb.search("friendship", book="Wealth", limit=5)
        self.assertTrue(len(en_hits) > 0)
        self.assertTrue(all(h["book"] == "Wealth" for h in en_hits))

        ta_hits = self.kb.search("அகர", limit=5)
        self.assertTrue(any(h["id"] == 1 for h in ta_hits))

        self.assertEqual(self.kb.search("   "), [])

    def test_tool_run_outputs(self):
        self.assertIn("Kural #1", GetKuralByIdTool(kb=self.kb)._run(1))
        self.assertIn("not found", GetKuralByIdTool(kb=self.kb)._run(1331))
        self.assertIn("Kural #10", GetChapterKuralsTool(kb=self.kb)._run(1))
        self.assertIn("Virtue", GetValuesStructureTool(kb=self.kb)._run())
        self.assertIn("Kural #", RandomKuralTool(kb=self.kb)._run())
        self.assertIn("Kural #", SearchKuralsTool(kb=self.kb)._run(query="truth", limit=3))


if __name__ == "__main__":
    unittest.main()
