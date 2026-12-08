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


WELLBEING_THEMES: dict[str, dict[str, Any]] = {
    "calm": {
        "title_ta": "மன அமைதி & பொறுமை",
        "title_en": "Calm, Patience & Resilience",
        "chapters": [13, 16, 63],
        "kural_ids": [122, 151, 621],
        "keywords": [
            "stress", "stressed", "anxiety", "anxious", "calm", "peace", "patience",
            "overwhelmed", "worry", "fear", "மன அழுத்தம்", "அமைதி", "பதற்றம்", "பொறுமை", "கவலை",
        ],
        "practice_ta": "4 விநாடி மூச்சை உள்ளிழுத்து, 4 விநாடி நிறுத்தி, 4 விநாடி மெதுவாக வெளியிடுங்கள். 'இடுக்கண் வருங்கால் நகுக' (குறள் 621) என்ற வள்ளுவர் வாக்கை நினைவுகூருங்கள்.",
        "practice_en": "Take three slow 4-4-4 breaths and recall Kural #621: meet adversity with a steady smile and quiet mind.",
    },
    "anger": {
        "title_ta": "சினம் தணிப்பு",
        "title_en": "Anger Control & Emotional Balance",
        "chapters": [31, 16],
        "kural_ids": [301, 303, 305],
        "keywords": [
            "anger", "angry", "rage", "frustrated", "temper", "irritated",
            "கோபம்", "சினம்", "வெகுளாமை", "எரிச்சல்",
        ],
        "practice_ta": "பேசுவதற்கு முன் ஒரு நிமிடம் மௌனமாக மூச்சு விடுங்கள். கோபம் நம்மையே சுடும் நெருப்பு (குறள் 306) என்பதை உணர்ந்து சாந்தமாகுங்கள்.",
        "practice_en": "Pause for 60 seconds before reacting. As Ch. 31 (Not Getting Angry) teaches, guarding against anger protects your inner peace first.",
    },
    "health": {
        "title_ta": "உடல் நலம் & உணவு ஒழுக்கம்",
        "title_en": "Holistic Health & Mindful Living",
        "chapters": [95, 93],
        "kural_ids": [941, 942, 943],
        "keywords": [
            "health", "medicine", "sick", "tired", "sleep", "diet", "eat", "body", "wellbeing", "wellness",
            "உடல் நலம்", "மருந்து", "உணவு", "தூக்கம்", "ஆரோக்கியம்", "நலவாழ்வு", "களைப்பு",
        ],
        "practice_ta": "முன் உண்டது செரித்த பின்னரே அளவோடு உண்ணுங்கள் (குறள் 942). இன்று போதுமான நீரும் ஓய்வும் உடலுக்குக் கொடுங்கள்.",
        "practice_en": "Eat mindfully only when truly hungry (Kural #942), hydrate well, and give your body unhurried rest.",
    },
    "gratitude": {
        "title_ta": "நன்றி & மனமகிழ்ச்சி",
        "title_en": "Gratitude, Joy & Kind Speech",
        "chapters": [11, 10, 25],
        "kural_ids": [101, 102, 93],
        "keywords": [
            "gratitude", "grateful", "thankful", "joy", "happy", "happiness", "smile", "kind", "love",
            "நன்றி", "மகிழ்ச்சி", "சந்தோஷம்", "அன்பு", "இனிய சொல்", "கருணை",
        ],
        "practice_ta": "இன்று உங்களுக்கு உதவிய ஒருவருக்கு இனிய சொல்லால் நன்றி கூறுங்கள் (குறள் 93 & 102).",
        "practice_en": "Thank one person sincerely today with warm, kind words (Kural #93 & #102).",
    },
    "connection": {
        "title_ta": "நல்லுறவு & நட்பு",
        "title_en": "Meaningful Connection & Friendship",
        "chapters": [79, 80, 100],
        "kural_ids": [781, 783, 991],
        "keywords": [
            "lonely", "alone", "friend", "friendship", "family", "relationship", "trust", "sad",
            "தனிமை", "நட்பு", "நண்பன்", "குடும்பம்", "துக்கம்", "வருத்தம்",
        ],
        "practice_ta": "நல்ல பண்புடைய ஒரு நண்பரிடம் அல்லது குடும்பத்தினரிடம் மனம் விட்டுப் பேசுங்கள் (குறள் 783).",
        "practice_en": "Reach out to a trusted friend or loved one—like a good book, genuine friendship deepens every time you connect (Kural #783).",
    },
}


def build_local_wellbeing_response(
    kb: ThirukkuralKnowledgeBase,
    query: str,
    theme_key: str | None = None,
) -> dict[str, Any]:
    """Generate a 100% free, zero-API-key bilingual Tamil+English well-being response grounded in data/kurals.json."""
    cleaned = query.strip()
    q_lower = cleaned.casefold()

    matched_key = theme_key if theme_key in WELLBEING_THEMES else None
    if matched_key is None:
        best_score = 0
        for key, cfg in WELLBEING_THEMES.items():
            score = sum(1 for kw in cfg["keywords"] if kw in q_lower)
            if score > best_score:
                best_score = score
                matched_key = key

    kurals: list[dict[str, Any]] = []
    if matched_key:
        cfg = WELLBEING_THEMES[matched_key]
        for kid in cfg["kural_ids"]:
            k = kb.get_by_id(kid)
            if k:
                kurals.append(k)
        title_ta = cfg["title_ta"]
        title_en = cfg["title_en"]
        practice_ta = cfg["practice_ta"]
        practice_en = cfg["practice_en"]
    else:
        matched_key = "general"
        kurals = kb.search(cleaned, limit=3) if cleaned else []
        if not kurals:
            for kid in (93, 621, 942):
                k = kb.get_by_id(kid)
                if k:
                    kurals.append(k)
        title_ta = "திருக்குறள் நலவாழ்வு வழிகாட்டி"
        title_en = "Thirukkural Holistic Well-being"
        practice_ta = "நல்ல எண்ணமும் இனிய சொல்லும் அமைதியான மூச்சுமே நலவாழ்வின் அடிப்படை."
        practice_en = "Pair steady breathing with one reflection from these couplets to restore clarity today."

    bullets_ta = " ".join(
        f"குறள் {k['id']} ({k['chapter_name_ta']}): {k['tamil_line_1']} {k['tamil_line_2']}"
        for k in kurals
    )
    bullets_en = "\n".join(
        f"- **Kural #{k['id']}** (*{k['chapter_name']}* · {k['chapter_name_ta']}): {k['english_text']}"
        for k in kurals
    )

    tamil_speech = (
        f"வணக்கம். {title_ta} குறித்த திருவள்ளுவர் வழிகாட்டுதல். "
        f"{bullets_ta} "
        f"நடைமுறைப் பயிற்சி: {practice_ta}"
    )

    reply_markdown = (
        f"### {title_ta} · {title_en}\n\n"
        f"{bullets_en}\n\n"
        f"**தமிழ் பயிற்சி (Tamil Practice):** {practice_ta}\n\n"
        f"**Practical Step:** {practice_en}"
    )

    return {
        "theme": matched_key,
        "title_ta": title_ta,
        "title_en": title_en,
        "reply": reply_markdown,
        "tamil_speech": tamil_speech,
        "practice_ta": practice_ta,
        "practice_en": practice_en,
        "kurals": kurals,
    }
