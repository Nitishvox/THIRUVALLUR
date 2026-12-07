#!/usr/bin/env python3
"""Offline data pipeline: extract, validate, and export clean Thirukkural data.

Reads the 2026-10-28 development snapshot batches from
`Thirukural_data/thirukkural-main/datasets/development/ai-reviewed-*-20261028`,
validates structural, textual, and range invariants, and emits:
  - data/kurals.csv
  - data/kurals.json
  - data/values_summary.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

BOOKS_SPEC: dict[int, dict[str, Any]] = {
    1: {
        "book_no": 1,
        "name_en": "Virtue",
        "name_ta": "அறத்துப்பால்",
        "chapter_start": 1,
        "chapter_end": 38,
        "expected_chapters": 38,
    },
    2: {
        "book_no": 2,
        "name_en": "Wealth",
        "name_ta": "பொருட்பால்",
        "chapter_start": 39,
        "chapter_end": 108,
        "expected_chapters": 70,
    },
    3: {
        "book_no": 3,
        "name_en": "Love",
        "name_ta": "காமத்துப்பால்",
        "chapter_start": 109,
        "chapter_end": 133,
        "expected_chapters": 25,
    },
}

EXPECTED_BATCH_DIRS = [
    "ai-reviewed-1-30-20261028",
    "ai-reviewed-31-40-20261028",
    "ai-reviewed-41-50-20261028",
    "ai-reviewed-51-60-20261028",
    "ai-reviewed-61-70-20261028",
    "ai-reviewed-71-80-20261028",
    "ai-reviewed-81-90-20261028",
    "ai-reviewed-91-100-20261028",
    "ai-reviewed-101-110-20261028",
    "ai-reviewed-111-120-20261028",
    "ai-reviewed-121-133-20261028",
]


class DataValidationError(ValueError):
    """Raised when any source record violates dataset invariants."""


def clean_text(value: Any, context: str) -> str:
    """Normalize text to NFC, collapse outer whitespace, and guard against bad chars."""
    if not isinstance(value, str):
        raise DataValidationError(f"{context}: expected string, got {type(value).__name__}")
    normalized = unicodedata.normalize("NFC", value).strip()
    if not normalized:
        raise DataValidationError(f"{context}: empty text")
    if "\ufffd" in normalized:
        raise DataValidationError(f"{context}: replacement character U+FFFD found")
    return normalized


def load_and_validate(source_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Read all 133 chapters and 1,330 kurals and validate every invariant."""
    if not source_root.exists():
        raise DataValidationError(f"Source directory not found: {source_root}")

    chapters_by_no: dict[int, dict[str, Any]] = {}
    kurals_by_id: dict[int, dict[str, Any]] = {}
    iyals_by_id: dict[int, dict[str, Any]] = {}
    review_counts: dict[str, int] = {}

    for batch_name in EXPECTED_BATCH_DIRS:
        batch_dir = source_root / batch_name
        if not batch_dir.is_dir():
            raise DataValidationError(f"Missing expected batch directory: {batch_dir}")

        chapter_files = sorted((batch_dir / "chapters").glob("chapter-*.json"))
        if not chapter_files:
            raise DataValidationError(f"No chapter files found in {batch_dir}")

        for chapter_file in chapter_files:
            doc = json.loads(chapter_file.read_text(encoding="utf-8"))
            ch = doc.get("chapter")
            if not isinstance(ch, dict):
                raise DataValidationError(f"{chapter_file}: missing chapter object")

            chapter_no = ch.get("chapter_no")
            if not isinstance(chapter_no, int) or not (1 <= chapter_no <= 133):
                raise DataValidationError(f"{chapter_file}: invalid chapter_no {chapter_no!r}")
            if chapter_no in chapters_by_no:
                raise DataValidationError(f"{chapter_file}: duplicate chapter_no {chapter_no}")

            iyal = ch.get("iyal")
            if not isinstance(iyal, dict):
                raise DataValidationError(f"{chapter_file}: missing iyal metadata")

            paal_no = iyal.get("paal_no")
            if paal_no not in BOOKS_SPEC:
                raise DataValidationError(f"{chapter_file}: invalid paal_no {paal_no!r}")
            book_spec = BOOKS_SPEC[paal_no]
            if not (book_spec["chapter_start"] <= chapter_no <= book_spec["chapter_end"]):
                raise DataValidationError(
                    f"{chapter_file}: chapter {chapter_no} outside book {book_spec['name_en']} range"
                )

            chapter_name_ta = clean_text(ch.get("name_ta"), f"chapter {chapter_no} name_ta")
            chapter_name_en = clean_text(ch.get("name_en"), f"chapter {chapter_no} name_en")
            iyal_id = iyal.get("iyal_id")
            if not isinstance(iyal_id, int) or not (1 <= iyal_id <= 10):
                raise DataValidationError(f"{chapter_file}: invalid iyal_id {iyal_id!r}")
            iyal_name_ta = clean_text(iyal.get("name_ta"), f"chapter {chapter_no} iyal.name_ta")
            iyal_name_en = clean_text(iyal.get("name_en"), f"chapter {chapter_no} iyal.name_en")
            order_in_paal = iyal.get("order_in_paal")

            if iyal_id not in iyals_by_id:
                iyals_by_id[iyal_id] = {
                    "iyal_id": iyal_id,
                    "book_no": paal_no,
                    "book_name": book_spec["name_en"],
                    "order_in_book": order_in_paal,
                    "name_ta": iyal_name_ta,
                    "name_en": iyal_name_en,
                    "chapters": [],
                }
            iyals_by_id[iyal_id]["chapters"].append(chapter_no)

            raw_kurals = doc.get("kurals")
            if not isinstance(raw_kurals, list) or len(raw_kurals) != 10:
                count = len(raw_kurals) if isinstance(raw_kurals, list) else "non-list"
                raise DataValidationError(
                    f"{chapter_file} (chapter {chapter_no}): expected 10 kurals, found {count}"
                )

            chapters_by_no[chapter_no] = {
                "chapter_number": chapter_no,
                "chapter_name": chapter_name_en,
                "chapter_name_ta": chapter_name_ta,
                "book": book_spec["name_en"],
                "book_no": paal_no,
                "book_ta": book_spec["name_ta"],
                "iyal_id": iyal_id,
                "iyal_name": iyal_name_en,
                "iyal_name_ta": iyal_name_ta,
                "count": len(raw_kurals),
            }

            seen_positions: set[int] = set()
            for idx, item in enumerate(raw_kurals, start=1):
                kural_id = item.get("kural_no")
                position = item.get("position")
                item_chapter = item.get("chapter_no")
                row_ctx = f"chapter {chapter_no} row {idx} (kural_no={kural_id!r})"

                if item_chapter != chapter_no:
                    raise DataValidationError(f"{row_ctx}: mismatched chapter_no {item_chapter!r}")
                if not isinstance(position, int) or not (1 <= position <= 10) or position in seen_positions:
                    raise DataValidationError(f"{row_ctx}: invalid or duplicate position {position!r}")
                seen_positions.add(position)

                expected_id = (chapter_no - 1) * 10 + position
                if kural_id != expected_id:
                    raise DataValidationError(f"{row_ctx}: expected id {expected_id}, got {kural_id!r}")
                if kural_id in kurals_by_id:
                    raise DataValidationError(f"{row_ctx}: duplicate kural id {kural_id}")

                tamil_obj = item.get("tamil") or {}
                line_1 = clean_text(tamil_obj.get("line_1"), f"{row_ctx} tamil.line_1")
                line_2 = clean_text(tamil_obj.get("line_2"), f"{row_ctx} tamil.line_2")
                tamil_text = f"{line_1}\n{line_2}"

                english_obj = item.get("idiomatic_translation") or {}
                english_text = clean_text(english_obj.get("text"), f"{row_ctx} english_text")

                review_status = str((item.get("review") or {}).get("status", "unknown"))
                review_counts[review_status] = review_counts.get(review_status, 0) + 1

                kurals_by_id[kural_id] = {
                    "id": kural_id,
                    "book": book_spec["name_en"],
                    "book_no": paal_no,
                    "book_ta": book_spec["name_ta"],
                    "iyal_id": iyal_id,
                    "iyal_name": iyal_name_en,
                    "iyal_name_ta": iyal_name_ta,
                    "chapter_number": chapter_no,
                    "position": position,
                    "chapter_name": chapter_name_en,
                    "chapter_name_ta": chapter_name_ta,
                    "tamil_line_1": line_1,
                    "tamil_line_2": line_2,
                    "tamil_text": tamil_text,
                    "english_text": english_text,
                    "review_status": review_status,
                }

    # Global invariants
    if len(chapters_by_no) != 133 or set(chapters_by_no) != set(range(1, 134)):
        missing = sorted(set(range(1, 134)) - set(chapters_by_no))
        raise DataValidationError(f"Expected chapters 1..133, missing: {missing}")

    if len(kurals_by_id) != 1330 or set(kurals_by_id) != set(range(1, 1331)):
        missing = sorted(set(range(1, 1331)) - set(kurals_by_id))
        raise DataValidationError(f"Expected 1,330 kurals (1..1330), missing: {missing[:10]}")

    chapters = [chapters_by_no[c] for c in range(1, 134)]
    kurals = [kurals_by_id[k] for k in range(1, 1331)]

    books: list[dict[str, Any]] = []
    for book_no in (1, 2, 3):
        spec = BOOKS_SPEC[book_no]
        book_chapters = [c for c in chapters if c["book_no"] == book_no]
        if len(book_chapters) != spec["expected_chapters"]:
            raise DataValidationError(
                f"Book {spec['name_en']}: expected {spec['expected_chapters']} chapters, got {len(book_chapters)}"
            )
        books.append(
            {
                "book_no": book_no,
                "name_en": spec["name_en"],
                "name_ta": spec["name_ta"],
                "chapter_start": spec["chapter_start"],
                "chapter_end": spec["chapter_end"],
                "chapters_count": len(book_chapters),
                "kurals_count": len(book_chapters) * 10,
            }
        )

    iyals: list[dict[str, Any]] = []
    for iyal_id in sorted(iyals_by_id):
        iy = iyals_by_id[iyal_id]
        chs = sorted(iy["chapters"])
        iyals.append(
            {
                "iyal_id": iy["iyal_id"],
                "book_no": iy["book_no"],
                "book_name": iy["book_name"],
                "order_in_book": iy["order_in_book"],
                "name_ta": iy["name_ta"],
                "name_en": iy["name_en"],
                "chapter_start": chs[0],
                "chapter_end": chs[-1],
                "chapters_count": len(chs),
                "kurals_count": len(chs) * 10,
            }
        )

    metadata = {
        "dataset_version": "2026.10.28.1",
        "source_repository": "https://github.com/Devashan/thirukkural",
        "tamil_source": "R. Srinivasan (1997), Tamil Wikisource",
        "structure_source": "V. R. Ramachandra Dikshitar (1949), Project Madurai",
        "english_status": "ai_assisted_draft (pending qualified human Tamil review)",
        "total_kurals": len(kurals),
        "total_chapters": len(chapters),
        "total_books": len(books),
        "total_iyals": len(iyals),
        "review_status_counts": review_counts,
    }
    return books, iyals, chapters, {"metadata": metadata, "books": books, "iyals": iyals, "chapters": chapters, "kurals": kurals}


def write_outputs(out_dir: Path, payload: dict[str, Any]) -> None:
    """Write clean CSV, JSON, and values summary JSON files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    kurals = payload["kurals"]

    csv_path = out_dir / "kurals.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["id", "book", "chapter_number", "chapter_name", "tamil_text", "english_text"],
        )
        writer.writeheader()
        for k in kurals:
            writer.writerow(
                {
                    "id": k["id"],
                    "book": k["book"],
                    "chapter_number": k["chapter_number"],
                    "chapter_name": k["chapter_name"],
                    "tamil_text": k["tamil_text"],
                    "english_text": k["english_text"],
                }
            )

    json_path = out_dir / "kurals.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    values_summary = {
        "metadata": payload["metadata"],
        "books": payload["books"],
        "iyals": payload["iyals"],
    }
    values_path = out_dir / "values_summary.json"
    values_path.write_text(json.dumps(values_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and validate clean Thirukkural JSON and CSV datasets.")
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("Thirukural_data/thirukkural-main/datasets/development"),
        help="Path to the datasets/development directory",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data"),
        help="Output directory for kurals.csv, kurals.json, and values_summary.json",
    )
    args = parser.parse_args()

    try:
        books, iyals, chapters, payload = load_and_validate(args.source)
        write_outputs(args.out, payload)
    except DataValidationError as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        return 1

    meta = payload["metadata"]
    print(
        f"Validated and exported {meta['total_kurals']} kurals, "
        f"{meta['total_chapters']} chapters, {meta['total_books']} books, "
        f"{meta['total_iyals']} iyals to {args.out}/"
    )
    for b in books:
        print(f"  Book {b['book_no']}: {b['name_en']} ({b['name_ta']}) - chapters {b['chapter_start']}..{b['chapter_end']} ({b['chapters_count']} chapters, {b['kurals_count']} kurals)")
    print(f"  Review counts: {meta['review_status_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
