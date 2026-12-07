"""Grounded Thirukkural knowledge base and CrewAI tools.

All lookups read directly from the validated `data/kurals.json` dataset so
CrewAI agents always cite exact Kural numbers, Tamil couplets, English drafts,
Books (Virtue / Wealth / Love), Iyals, and Chapters without hallucination.
"""

from __future__ import annotations

import json
import os
import random
from pathlib import Path
from typing import Any, Type

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "kurals.json"


class ThirukkuralKnowledgeBase:
    """In-memory query engine over the clean `data/kurals.json` dataset."""

    def __init__(self, data_path: str | Path | None = None) -> None:
        resolved = Path(data_path or os.environ.get("THIRUKKURAL_DATA_PATH") or DEFAULT_DATA_PATH)
        if not resolved.exists():
            raise FileNotFoundError(f"Clean Thirukkural JSON not found at {resolved}")
        payload = json.loads(resolved.read_text(encoding="utf-8"))
        self.metadata: dict[str, Any] = payload["metadata"]
        self.books: list[dict[str, Any]] = payload["books"]
        self.iyals: list[dict[str, Any]] = payload["iyals"]
        self.chapters: list[dict[str, Any]] = payload["chapters"]
        self.kurals: list[dict[str, Any]] = payload["kurals"]
        self._by_id: dict[int, dict[str, Any]] = {k["id"]: k for k in self.kurals}
        self._by_chapter: dict[int, list[dict[str, Any]]] = {}
        for k in self.kurals:
            self._by_chapter.setdefault(k["chapter_number"], []).append(k)

    def get_by_id(self, kural_id: int) -> dict[str, Any] | None:
        return self._by_id.get(kural_id)

    def get_chapter(self, chapter_number: int) -> list[dict[str, Any]]:
        return list(self._by_chapter.get(chapter_number, []))

    def get_random(self) -> dict[str, Any]:
        return random.choice(self.kurals)

    def get_values_summary(self) -> dict[str, Any]:
        return {
            "metadata": self.metadata,
            "books": self.books,
            "iyals": self.iyals,
        }

    def search(self, query: str, book: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """Search English text, Tamil text, chapter names, and iyal names."""
        cleaned = query.strip()
        if not cleaned:
            return []
        capped_limit = max(1, min(limit, 50))
        q_lower = cleaned.casefold()
        book_filter = book.strip().casefold() if book and book.strip() else None

        tokens = [t for t in q_lower.split() if t]
        scored: list[tuple[int, dict[str, Any]]] = []
        for k in self.kurals:
            if book_filter and k["book"].casefold() != book_filter:
                continue
            haystack = " ".join(
                [
                    k["tamil_text"],
                    k["english_text"],
                    k["chapter_name"],
                    k["chapter_name_ta"],
                    k["iyal_name"],
                ]
            )
            hay_lower = haystack.casefold()
            if q_lower in hay_lower:
                score = 100 + hay_lower.count(q_lower)
                scored.append((score, k))
            elif len(tokens) > 1:
                matches = sum(1 for tok in tokens if tok in hay_lower)
                if matches > 0:
                    scored.append((matches, k))

        scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        return [item for _, item in scored[:capped_limit]]


def format_kural(k: dict[str, Any]) -> str:
    """Render one Kural record into concise, structured text for an LLM agent."""
    return (
        f"Kural #{k['id']} | Book: {k['book']} ({k['book_ta']}) | "
        f"Iyal: {k['iyal_name']} ({k['iyal_name_ta']}) | "
        f"Chapter {k['chapter_number']}: {k['chapter_name']} ({k['chapter_name_ta']})\n"
        f"Tamil:\n  {k['tamil_line_1']}\n  {k['tamil_line_2']}\n"
        f"English: {k['english_text']}"
    )


try:
    from crewai.tools import BaseTool as _CrewBaseTool
except ImportError:
    class _CrewBaseTool(BaseModel):  # type: ignore[no-redef]
        """Fallback base class allowing local tool inspection without CrewAI installed."""
        name: str = ""
        description: str = ""


class _ThirukkuralTool(_CrewBaseTool):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    kb: ThirukkuralKnowledgeBase = Field(default_factory=ThirukkuralKnowledgeBase, exclude=True)


class SearchKuralsInput(BaseModel):
    query: str = Field(..., description="Tamil or English keyword/phrase to search for.")
    book: str | None = Field(default=None, description="Optional book filter: Virtue, Wealth, or Love.")
    limit: int = Field(default=5, description="Maximum number of matching kurals to return (1-20).")


class GetKuralByIdInput(BaseModel):
    kural_id: int = Field(..., description="Kural number from 1 to 1330.")


class GetChapterKuralsInput(BaseModel):
    chapter_number: int = Field(..., description="Chapter number from 1 to 133.")


class EmptyInput(BaseModel):
    pass


class SearchKuralsTool(_ThirukkuralTool):
    name: str = "search_kurals"
    description: str = (
        "Search the verified 1,330-kural dataset by Tamil or English keyword/phrase, "
        "optionally filtered by book (Virtue, Wealth, Love). Always use this before citing kurals."
    )
    args_schema: Type[BaseModel] = SearchKuralsInput

    def _run(self, query: str, book: str | None = None, limit: int = 5) -> str:
        results = self.kb.search(query=query, book=book, limit=min(limit, 20))
        if not results:
            return f"No kurals matched '{query}'."
        return "\n\n---\n\n".join(format_kural(k) for k in results)


class GetKuralByIdTool(_ThirukkuralTool):
    name: str = "get_kural_by_id"
    description: str = "Retrieve an exact Thirukkural couplet by its global ID (1 to 1330)."
    args_schema: Type[BaseModel] = GetKuralByIdInput

    def _run(self, kural_id: int) -> str:
        kural = self.kb.get_by_id(kural_id)
        if not kural:
            return f"Kural ID {kural_id} not found. Valid IDs are 1 through 1330."
        return format_kural(kural)


class GetChapterKuralsTool(_ThirukkuralTool):
    name: str = "get_chapter_kurals"
    description: str = "Retrieve all 10 kurals of a specific chapter (1 to 133)."
    args_schema: Type[BaseModel] = GetChapterKuralsInput

    def _run(self, chapter_number: int) -> str:
        kurals = self.kb.get_chapter(chapter_number)
        if not kurals:
            return f"Chapter {chapter_number} not found. Valid chapters are 1 through 133."
        return "\n\n---\n\n".join(format_kural(k) for k in kurals)


class GetValuesStructureTool(_ThirukkuralTool):
    name: str = "get_thirukkural_values"
    description: str = (
        "Return the structural values of the Thirukkural dataset: the 3 Books "
        "(Virtue, Wealth, Love), 10 Iyals (divisions), chapter ranges, and counts."
    )
    args_schema: Type[BaseModel] = EmptyInput

    def _run(self) -> str:
        return json.dumps(self.kb.get_values_summary(), ensure_ascii=False, indent=2)


class RandomKuralTool(_ThirukkuralTool):
    name: str = "get_random_kural"
    description: str = "Retrieve one random kural from the 1,330-kural dataset."
    args_schema: Type[BaseModel] = EmptyInput

    def _run(self) -> str:
        return format_kural(self.kb.get_random())
