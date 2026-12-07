"""Tests for the clean Thirukkural CSV, JSON, and values summary outputs."""

import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


class TestCleanData(unittest.TestCase):
    def test_csv_matches_contract(self):
        csv_path = DATA_DIR / "kurals.csv"
        self.assertTrue(csv_path.exists(), "data/kurals.csv missing")
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            self.assertEqual(
                reader.fieldnames,
                ["id", "book", "chapter_number", "chapter_name", "tamil_text", "english_text"],
            )
            rows = list(reader)

        self.assertEqual(len(rows), 1330)
        ids = [int(r["id"]) for r in rows]
        self.assertEqual(ids, list(range(1, 1331)))
        for r in rows:
            self.assertIn(r["book"], {"Virtue", "Wealth", "Love"})
            ch = int(r["chapter_number"])
            self.assertTrue(1 <= ch <= 133)
            self.assertTrue(r["chapter_name"].strip())
            self.assertTrue(r["tamil_text"].strip())
            self.assertEqual(len(r["tamil_text"].splitlines()), 2)
            self.assertTrue(r["english_text"].strip())

    def test_json_and_values_summary(self):
        json_path = DATA_DIR / "kurals.json"
        values_path = DATA_DIR / "values_summary.json"
        self.assertTrue(json_path.exists())
        self.assertTrue(values_path.exists())

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        values = json.loads(values_path.read_text(encoding="utf-8"))

        self.assertEqual(payload["metadata"]["total_kurals"], 1330)
        self.assertEqual(payload["metadata"]["total_chapters"], 133)
        self.assertEqual(payload["metadata"]["total_books"], 3)
        self.assertEqual(payload["metadata"]["total_iyals"], 10)
        self.assertEqual(len(payload["kurals"]), 1330)
        self.assertEqual(len(payload["chapters"]), 133)
        self.assertEqual(len(payload["books"]), 3)
        self.assertEqual(len(payload["iyals"]), 10)

        self.assertEqual([b["chapters_count"] for b in values["books"]], [38, 70, 25])
        self.assertEqual([b["kurals_count"] for b in values["books"]], [380, 700, 250])
        self.assertEqual(sum(iy["chapters_count"] for iy in values["iyals"]), 133)
        self.assertEqual(sum(iy["kurals_count"] for iy in values["iyals"]), 1330)

        for ch in payload["chapters"]:
            self.assertEqual(ch["count"], 10)


if __name__ == "__main__":
    unittest.main()
