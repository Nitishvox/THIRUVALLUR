"""Grounded Thirukkural knowledge base and CrewAI tools.

All lookups read directly from the validated `data/kurals.json` dataset so
CrewAI agents always cite exact Kural numbers, Tamil couplets, English drafts,
Books (Virtue / Wealth / Love), Iyals, and Chapters without hallucination.
"""

from __future__ import annotations

import json
import os
import random
import re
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


# Spoken / typed Tamil in Latin letters. Users type this often; the exact
# Tamil-script match in search missed all of it, so add Latin aliases here.
TAMIL_LATIN_ALIASES: dict[str, str] = {
    "kopam": "கோபம்", "kovam": "கோபம்", "sina": "சினம்", "sinam": "சினம்",
    "vegulam": "வெகுளாமை", "vegulamai": "வெகுளாமை",
    "mayakkam": "கலக்கம்",
    "azhutham": "அழுத்தம்", "manazhutham": "மன அழுத்தம்", "stress": "அழுத்தம்",
    "amaith": "அமைதி", "amaithi": "அமைதி", "amaidhi": "அமைதி",
    "kavalai": "கவலை", "bayam": "பயம்", "bhayam": "பயம்",
    "porumai": "பொறுமை", "santoasham": "மகிழ்ச்சி", "santhosham": "மகிழ்ச்சி",
    "magizhchi": "மகிழ்ச்சி", "nanri": "நன்றி", "nandri": "நன்றி",
    "natpu": "நட்பு", "nanban": "நண்பன்", "nanbi": "நண்பன்",
    "udambu": "உடல்", "udambunal am": "உடல் நலம்", "marundhu": "மருந்து",
    "unaavu": "உணவு", "thookam": "தூக்கம்", "kalippu": "களைப்பு",
    "thanmai": "தனிமை", "thanimi": "தனிமை", "varutham": "வருத்தம்",
    "thukkam": "துக்கம்", "erichal": "எரிச்சல்", "kudumbam": "குடும்பம்",
    "anbu": "அன்பு", "karunai": "கருணை", "kalvi": "கல்வி",
    "velai": "வேலை", "panam": "பணம்", "kaalam": "காலம்",
}


# Common spoken words that never appear in Valluvar's Tamil. Map them to the
# word the corpus actually uses, so search and theme matching can hit.
# Example: people say கோபம்; the Kurals say சினம் / வெகுளி.
TAMIL_SYNONYMS: dict[str, str] = {
    "கோபம்": "சினம் வெகுளி",
    "கோப": "சினம் வெகுளி",
    "கோபமாக": "சினம் வெகுளி",
    "கோபமாய்": "சினம் வெகுளி",
    "மன அழுத்தம்": "இடுக்கண்",
    "பதற்றம்": "இடுக்கண்",
    "கவலை": "இடுக்கண்",
    "மகிழ்ச்சி": "இன்பம்",
    "சந்தோஷம்": "இன்பம்",
    "துக்கம்": "துயர்",
    "வருத்தம்": "துயர்",
    "தனிமை": "தனிமை",
    "நண்பன்": "நட்பு",
    "உடல் நலம்": "மருந்து உணவு",
    "ஆரோக்கியம்": "மருந்து",
}


def expand_tamil_synonyms(text: str) -> str:
    """Add corpus words for common spoken words. Original text is kept."""
    if not text:
        return text
    additions = []
    for spoken, corpus in TAMIL_SYNONYMS.items():
        if spoken in text:
            for w in corpus.split():
                if w not in text and w not in additions:
                    additions.append(w)
    return (text + " " + " ".join(additions)).strip() if additions else text


def expand_tamil_latin_aliases(text: str) -> str:
    """Append the true Tamil word for known Latin-script Tamil words.

    Only known aliases are expanded, so English text is never polluted:
    'kopam' becomes 'kopam கோபம்' and the Tamil search can then hit.
    """
    if not text:
        return text
    lowered = text.casefold()
    additions = []
    for latin, tamil in TAMIL_LATIN_ALIASES.items():
        # word-ish boundary so 'stress' inside another word does not fire
        if re.search(r"(?<![a-z])" + re.escape(latin) + r"(?![a-z])", lowered):
            if tamil not in text:
                additions.append(tamil)
    return (text + " " + " ".join(additions)).strip() if additions else text


def _theme_score(query_lower: str, keywords: list[str]) -> int:
    """Score a theme against a query. Long keywords must match in full;
    short Tamil stems (3-4 chars) match as stem-in-word, so 'அதிகம்' after
    'கோபம்' still counts while 'அன்பு' inside 'அன்புள்ள' is not needed.
    """
    score = 0
    for kw in keywords:
        k = kw.casefold()
        if len(k) <= 4 and any("\u0B80" <= ch <= "\u0BFF" for ch in k):
            if k in query_lower:
                score += 1
        elif k in query_lower:
            score += 1
    return score


WELLBEING_THEMES: dict[str, dict[str, Any]] = {
    "calm": {
        "title_ta": "மன அமைதி & பொறுமை",
        "title_en": "Calm, Patience & Resilience",
        "chapters": [13, 16, 63],
        "kural_ids": [122, 151, 621],
        "keywords": [
            "stress", "stressed", "anxiety", "anxious", "calm", "peace", "patience",
            "overwhelmed", "worry", "fear", "மன அழுத்தம்", "மன அழுத்த", "அழுத்தமாக", "அழுத்தம்",
            "அமைதி", "அமைத", "பதற்றம்", "பதற",
            "பொறுமை", "கவலை", "கவல", "மனஅழுத்த", "ஸ்ட்ரெஸ்", "stress", "stressed",
        ],
        "practice_ta": "நான்கு விநாடி மூச்சை உள்ளிழுத்து, நான்கு விநாடி நிறுத்தி, நான்கு விநாடி மெதுவாக வெளியிடுங்கள். இடுக்கண் வருங்கால் நகுக என்ற வள்ளுவர் வாக்கை நினைவுகூருங்கள்.",
        "practice_en": "Take three slow 4-4-4 breaths and recall Kural #621: meet adversity with a steady smile and quiet mind.",
    },
    "anger": {
        "title_ta": "சினம் தணிப்பு",
        "title_en": "Anger Control & Emotional Balance",
        "chapters": [31, 16],
        "kural_ids": [301, 303, 305],
        "keywords": [
            "anger", "angry", "rage", "frustrated", "temper", "irritated",
            "கோபம்", "கோப", "சினம்", "சின", "வெகுளாமை", "எரிச்சல்", "எரிச்ச",
        ],
        "practice_ta": "பேசுவதற்கு முன் ஒரு நிமிடம் மௌனமாக மூச்சு விடுங்கள். கோபம் நம்மையே சுடும் நெருப்பு என்பதை உணர்ந்து சாந்தமாகுங்கள்.",
        "practice_en": "Pause for 60 seconds before reacting. As Ch. 31 (Not Getting Angry) teaches, guarding against anger protects your inner peace first.",
    },
    "health": {
        "title_ta": "உடல் நலம் & உணவு ஒழுக்கம்",
        "title_en": "Holistic Health & Mindful Living",
        "chapters": [95, 93],
        "kural_ids": [941, 942, 943],
        "keywords": [
            "health", "medicine", "sick", "tired", "sleep", "diet", "eat", "body", "wellbeing", "wellness",
            "உடல் நலம்", "உடல", "உடல்", "மருந்து", "உணவு", "உணவ", "தூக்கம்", "தூக்க",
            "ஆரோக்கியம்", "ஆரோக்கிய", "நலவாழ்வு", "களைப்பு", "களைப்ப",
        ],
        "practice_ta": "முன் உண்டது செரித்த பின்னரே அளவோடு உண்ணுங்கள். இன்று போதுமான நீரும் ஓய்வும் உடலுக்குக் கொடுங்கள்.",
        "practice_en": "Eat mindfully only when truly hungry (Kural #942), hydrate well, and give your body unhurried rest.",
    },
    "gratitude": {
        "title_ta": "நன்றி & மனமகிழ்ச்சி",
        "title_en": "Gratitude, Joy & Kind Speech",
        "chapters": [11, 10, 25],
        "kural_ids": [101, 102, 93],
        "keywords": [
            "gratitude", "grateful", "thankful", "joy", "happy", "happiness", "smile", "kind", "love",
            "நன்றி", "மகிழ்ச்சி", "மகிழ்ச்ச", "சந்தோஷம்", "சந்தோஷ", "அன்பு", "அன்ப",
            "இனிய சொல்", "கருணை",
        ],
        "practice_ta": "இன்று உங்களுக்கு உதவிய ஒருவருக்கு இனிய சொல்லால் நன்றி கூறுங்கள்.",
        "practice_en": "Thank one person sincerely today with warm, kind words (Kural #93 & #102).",
    },
    "connection": {
        "title_ta": "நல்லுறவு & நட்பு",
        "title_en": "Meaningful Connection & Friendship",
        "chapters": [79, 80, 100],
        "kural_ids": [781, 783, 991],
        "keywords": [
            "lonely", "alone", "friend", "friendship", "family", "relationship", "trust", "sad",
            "தனிமை", "தனி", "நட்பு", "நட்ப", "நண்பன்", "நண்ப", "குடும்பம்", "குடும்ப",
            "துக்கம்", "துக்க", "வருத்தம்", "வருத்த",
        ],
        "practice_ta": "நல்ல பண்புடைய ஒரு நண்பரிடம் அல்லது குடும்பத்தினரிடம் மனம் விட்டுப் பேசுங்கள்.",
        "practice_en": "Reach out to a trusted friend or loved one—like a good book, genuine friendship deepens every time you connect (Kural #783).",
    },
}


def short_practice_line(text: str, max_chars: int = 110) -> str:
    """First clear sentence of a practice tip, without parenthetical citations."""
    cleaned = re.sub(r"\([^)]*\)", "", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""
    first = re.split(r"(?<=[.!?])\s+", cleaned)[0].strip()
    if len(first) > max_chars:
        first = first[:max_chars].rsplit(" ", 1)[0]
    return first.rstrip(" .;:,)").strip()


# ---------------------------------------------------------------------------
# Tamil-only speech
#
# The Piper Tamil voice has Tamil phonemes only, so any Latin word or bare digit
# inside it is read as garbage. Everything sent to the Tamil voice therefore has
# to be pure Tamil, and English has to live in its own spoken track.
# ---------------------------------------------------------------------------

_TAMIL_ONES = (
    "பூஜ்யம் ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது "
    "பத்து பதினொன்று பன்னிரண்டு பதின்மூன்று பதினான்கு பதினைந்து "
    "பதினாறு பதினேழு பதினெட்டு பத்தொன்பது"
).split()

_TAMIL_TENS: dict[int, tuple[str, str]] = {
    2: ("இருபது", "இருபத்து"),
    3: ("முப்பது", "முப்பத்து"),
    4: ("நாற்பது", "நாற்பத்து"),
    5: ("ஐம்பது", "ஐம்பத்து"),
    6: ("அறுபது", "அறுபத்து"),
    7: ("எழுபது", "எழுபத்து"),
    8: ("எண்பது", "எண்பத்து"),
    9: ("தொண்ணூறு", "தொண்ணூற்று"),
}


_TAMIL_HUNDREDS: dict[int, tuple[str, str]] = {
    1: ("நூறு", "நூற்று"),
    2: ("இருநூறு", "இருநூற்று"),
    3: ("முன்னூறு", "முன்னூற்று"),
    4: ("நானூறு", "நானூற்று"),
    5: ("ஐந்நூறு", "ஐந்நூற்று"),
    6: ("அறுநூறு", "அறுநூற்று"),
    7: ("எழுநூறு", "எழுநூற்று"),
    8: ("எண்ணூறு", "எண்ணூற்று"),
    9: ("தொள்ளாயிரம்", "தொள்ளாயிரத்து"),
}

_TAMIL_THOUSANDS_JOIN: dict[int, tuple[str, str]] = {
    1: ("ஆயிரம்", "ஆயிரத்து"),
    2: ("இரண்டாயிரம்", "இரண்டாயிரத்து"),
    3: ("மூவாயிரம்", "மூவாயிரத்து"),
    4: ("நான்காயிரம்", "நான்காயிரத்து"),
    5: ("ஐந்தாயிரம்", "ஐந்தாயிரத்து"),
    6: ("ஆறாயிரம்", "ஆறாயிரத்து"),
    7: ("ஏழாயிரம்", "ஏழாயிரத்து"),
    8: ("எட்டாயிரம்", "எட்டாயிரத்து"),
    9: ("ஒன்பதாயிரம்", "ஒன்பதாயிரத்து"),
}


def tamil_number_words(value: int) -> str:
    """Spell 0-9999 in natural Tamil so the voice reads Kural numbers cleanly."""
    if value < 0 or value > 9999:
        return ""
    if value < 20:
        return _TAMIL_ONES[value]
    if value < 100:
        tens, rest = divmod(value, 10)
        base, combine = _TAMIL_TENS[tens]
        return base if rest == 0 else f"{combine} {_TAMIL_ONES[rest]}"
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        base, combine = _TAMIL_HUNDREDS[hundreds]
        return base if rest == 0 else f"{combine} {tamil_number_words(rest)}"
    thousands, rest = divmod(value, 1000)
    base, combine = _TAMIL_THOUSANDS_JOIN[thousands]
    return base if rest == 0 else f"{combine} {tamil_number_words(rest)}"


def has_tamil_script(text: str) -> bool:
    return any("\u0B80" <= ch <= "\u0BFF" for ch in str(text or ""))


def pure_tamil_speech(text: str) -> str:
    """Strip Latin words (and digits bound to Latin labels) so pure-Tamil TTS only reads Tamil.

    English content belongs in the English track; dropping English labels like
    "Kural 301 says:" while spelling Tamil-context numbers ("குறள் 305", "4 விநாடி")
    keeps the Tamil track sounding completely natural.
    """
    cleaned = str(text or "")

    # Drop Latin phrases and any digits directly attached to a Latin label (e.g. "Kural 301", "Ch. 31")
    cleaned = re.sub(r"[A-Za-z]+\.?\s*#?\d*", " ", cleaned)
    cleaned = re.sub(r"[\u00C0-\u024F]", " ", cleaned)

    def spell(match: re.Match[str]) -> str:
        words = tamil_number_words(int(match.group(0)))
        return f" {words} " if words else " "

    cleaned = re.sub(r"\d+", spell, cleaned)
    cleaned = re.sub(r"\(\s*\)", " ", cleaned)
    cleaned = re.sub(r"[\[\]]", " ", cleaned)
    cleaned = re.sub(r"&", " ", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", cleaned)
    cleaned = re.sub(r"^[\s,.;:!?]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def spoken_tracks(tamil_speech: str, english_speech: str) -> dict[str, str]:
    """The two audio versions of one reply: Tamil-only and English-only."""
    ta = pure_tamil_speech(tamil_speech)
    en = re.sub(r"\s+", " ", str(english_speech or "")).strip()
    return {"ta": ta, "en": en}


def extract_kural_ids(text: str) -> list[int]:
    """Find explicitly requested Kural numbers in Tamil or English phrasing."""
    ids: list[int] = []
    for match in re.finditer(
        r"(?:\bkural\s*#?|\bகுறள்\s*#?|\bnumber\s*#?|#)(\d{1,4})\b", text or "", re.IGNORECASE
    ):
        kid = int(match.group(1))
        if 1 <= kid <= 1330 and kid not in ids:
            ids.append(kid)
    stripped = (text or "").strip()
    if not ids and stripped.isdigit():
        kid = int(stripped)
        if 1 <= kid <= 1330:
            ids.append(kid)
    return ids


def extract_chapter_numbers(text: str) -> list[int]:
    """Find explicitly requested chapter numbers (1-133) in Tamil or English phrasing."""
    chapters: list[int] = []
    for match in re.finditer(
        r"(?:\bchapter\s*#?|\bch\.?\s*#?|\bஅதிகாரம்\s*#?)(\d{1,3})\b",
        text or "",
        re.IGNORECASE,
    ):
        ch = int(match.group(1))
        if 1 <= ch <= 133 and ch not in chapters:
            chapters.append(ch)
    return chapters



# ---------------------------------------------------------------------------
# Proper spoken Tamil conversation (local, no API key)
# The old builder spoke one fixed line for every general message:
#   "நான் கேட்கிறேன். வள்ளுவர் சொல்கிறார்: <random kural>. நல்ல எண்ணமும்..."
# That is not a conversation. The helpers below make the reply answer the
# user's own words, in short spoken Tamil, and end with one question.
# ---------------------------------------------------------------------------

KURAL_REQUEST_WORDS = (
    "kural", "kurals", "thirukkural", "couplet", "valluvar says", "what does valluvar",
    "குறள்", "குறள்கள்", "திருக்குறள்", "வள்ளுவர் சொல்", "வள்ளுவர் கூற",
)


def requested_specific_flag(message: str) -> bool:
    """Same gate as user_wants_kural; named for the builder's call site."""
    return user_wants_kural(message)


def user_wants_kural(message: str) -> bool:
    """True ONLY when the user explicitly asks for a Kural ("kural 305",
    "give me a kural on anger", "குறள் வேண்டும்"). Feelings, stress, anger,
    greetings and normal talk do NOT want a Kural: never push one unsolicited.
    """
    low = (message or "").casefold()
    return (
        bool(extract_kural_ids(message))
        or bool(extract_chapter_numbers(message))
        or any(w in low for w in KURAL_REQUEST_WORDS)
    )


def _clean_spoken_query(text: str) -> str:
    """One short, clean clause from the user, safe to echo in speech."""
    s = re.sub(r"\s+", " ", str(text or "")).strip(" .!?…")
    # first sentence only, max ~60 chars
    s = re.split(r"[.!?\n]", s)[0].strip()
    if len(s) > 60:
        s = s[:60].rsplit(" ", 1)[0] if " " in s[:60] else s[:60]
    return s


def user_core_phrase(query: str) -> str:
    """The user's topic in their own words, for echoing back.

    'என் முதலாளி இன்று என்னை திட்டினார்' -> 'உங்கள் முதலாளி உங்களை திட்டியது'
    Falls back to the cleaned query itself. Tamil only.
    """
    q = _clean_spoken_query(query)
    if not q:
        return ""
    # light person-fix so the echo sounds like listening, not copying
    q = q.replace("எனக்கு", "உங்களுக்கு").replace("என் ", "உங்கள் ").replace("என்னை", "உங்களை")
    q = q.replace("நான் ", "நீங்கள் ").replace("எனது", "உங்கள்")
    return q


def _spoken_first_sentence(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    s = re.sub(r"\([^)]*\)", "", s).strip()
    parts = re.split(r"(?<=[.!?])\s+", s)
    return parts[0].strip().rstrip(".") if parts else s


THEME_TALK: dict[str, dict[str, str]] = {
    "calm": {
        "hear_ta": "மன அழுத்தம் இருந்தால் உடம்பும் மனமும் சோர்வாகும். மெதுவாக ஒரு மூச்சு எடுங்கள்.",
        "hear_en": "When stress builds up, body and mind both feel tired. Take one slow breath.",
        "ask_ta": "இந்த அழுத்தம் எதனால் வந்தது?",
        "ask_en": "What brought this pressure on?",
    },
    "anger": {
        "hear_ta": "கோபம் வந்தால் மனம் சூடாகும். அந்த நேரத்தில் பேசுவது கடினம்.",
        "hear_en": "When anger rises the mind feels hot, and speaking becomes hard.",
        "ask_ta": "அப்போது என்ன நடந்தது?",
        "ask_en": "What happened then?",
    },
    "health": {
        "hear_ta": "உடம்பு சரியில்லை என்றால் மனமும் பாதிக்கும்.",
        "hear_en": "When the body is unwell the mind suffers too.",
        "ask_ta": "இப்போது எது கஷ்டமாக இருக்கிறது?",
        "ask_en": "What feels difficult now?",
    },
    "gratitude": {
        "hear_ta": "நன்றியும் மகிழ்ச்சியும் மனதை இலேசாக்கும்.",
        "hear_en": "Gratitude and joy make the mind feel light.",
        "ask_ta": "இந்த மகிழ்ச்சிக்குக் காரணம் என்ன?",
        "ask_en": "What caused this happiness?",
    },
    "connection": {
        "hear_ta": "தனிமையும் வருத்தமும் மனதை கனமாக்கும். நான் இங்கே கேட்கிறேன்.",
        "hear_en": "Loneliness and sorrow make the mind heavy. I am here listening.",
        "ask_ta": "யாரிடமாவது மனம் விட்டுப் பேச முடியுமா?",
        "ask_en": "Is there someone you can speak openly with?",
    },
    "general": {
        "hear_ta": "நீங்கள் சொன்னதைக் கேட்டேன். அது உங்கள் மனதில் இருக்கிறது.",
        "hear_en": "I heard you. It is on your mind.",
        "ask_ta": "அதைப் பற்றி இன்னும் சொல்ல முடியுமா?",
        "ask_en": "Can you tell me more about that?",
    },
}


def _followup_lines(topic_ta: str) -> tuple[str, str]:
    """Second-turn lines that continue the SAME topic (history aware)."""
    if topic_ta:
        core = user_core_phrase(topic_ta)
        return (
            f"அதே விஷயம். {core} என்று சொன்னீர்கள். அது இன்னும் மனதில் இருக்கிறது.",
            "Still on the same matter. " + core,
        )
    return (
        "முன்பு பேசியதை நினைவில் வைத்தேன். தொடர்ந்து சொல்லுங்கள்.",
        "I remember what we spoke about before. Please go on.",
    )


def conversational_speech(
    query: str,
    theme_key: str,
    lead: dict[str, Any] | None,
    history_topics_ta: list[str] | None = None,
    requested_specific: bool = False,
    wants_kural: bool = False,
) -> tuple[str, str]:
    """Build (tamil_speech, english_speech) like a real short talk.

    Shape: hear -> one Kural (only if relevant/requested) -> one small step
    -> one question. No fixed generic line. No Kural dump for small talk.
    """
    talk = THEME_TALK.get(theme_key, THEME_TALK["general"])
    core = user_core_phrase(query)
    is_followup = bool(history_topics_ta)
    if is_followup:
        hear_ta, _ = _followup_lines(history_topics_ta[0] if history_topics_ta else "")
    elif core and len(core) <= 50:
        # echo once, then one short empathy sentence. Total hear = 2 sentences max.
        hear_ta = f"{core} என்று சொன்னீர்கள். " + talk["hear_ta"]
    else:
        hear_ta = talk["hear_ta"]

    hear_en = talk["hear_en"]
    ask_ta = talk["ask_ta"]
    ask_en = talk["ask_en"]

    if requested_specific and lead:
        # User asked for a Kural: give full couplet + one simple Tamil meaning line.
        meaning = _simple_tamil_meaning(lead)
        tamil = (
            f"குறள் {lead['id']}. "
            f"{lead['tamil_line_1']} {lead['tamil_line_2'].rstrip('.')}. "
        )
        if meaning:
            tamil += f"இதன் பொருள்: {meaning}. "
        tamil += "இப்போது இதை ஒரு முறை மெதுவாகப் படியுங்கள். வேறு குறள் வேண்டுமா?"
        english = (
            f"Kural {lead['id']}. {lead['english_text'].rstrip(' .?!')}. "
            "Would you like another Kural?"
        )
        return tamil, english

    if wants_kural and lead:
        tamil = (
            f"{hear_ta} "
            f"குறள் {lead['id']}: {lead['tamil_line_1']} {lead['tamil_line_2'].rstrip('.')}. "
            f"{ask_ta}"
        )
        english = (
            f"{hear_en} "
            f"Kural {lead['id']}: {lead['english_text'].rstrip(' .?!')}. "
            f"{ask_en}"
        )
        return tamil, english

    # Kurals are given ONLY when the user asked for one (requested_specific / wants_kural
    # above). Normal talk never gets an unsolicited Kural line.

    return f"{hear_ta} {ask_ta}", f"{hear_en} {ask_en}"


def _simple_tamil_meaning(kural: dict[str, Any]) -> str:
    """One-line simple Tamil gloss from chapter + English meaning.

    Kept honest: if we have no Tamil gloss, return '' and speech just reads
    the couplet. Never invent a translation.
    """
    # chapter-based generic glosses for the most asked chapters
    glosses = {
        1: "கடவுளின் பெயரை முதலில் நினைப்பது வாழ்க்கையின் தொடக்கம்",
        8: "அன்புடைய வாழ்வே உயிரின் உண்மையான பயன்",
        10: "இனிய சொற்கள் பேசுவதே சிறந்த அறம்",
        11: "நன்றி மறவாமை உயர்ந்த பண்பாகும்",
        13: "அடக்கம் தான் மனிதனுக்குப் பெரிய செல்வம்",
        16: "பொறுமை காப்பதே பெருமைக்கு வழி",
        31: "கோபத்தை அடக்குவதே மன அமைதிக்கு வழி",
        40: "கல்வி கற்பதே அழியாத செல்வம்",
        63: "கஷ்டம் வந்தாலும் சிரித்து நிற்பது வலிமை",
        79: "நல்ல நட்பு வாழ்க்கைக்கு உறுதுணை",
        95: "அளவான உணவும் ஒழுக்கமும் உடல் நலம் தரும்",
    }
    try:
        return glosses.get(int(kural.get("chapter_number", 0)), "")
    except Exception:
        return ""


def build_local_wellbeing_response(
    kb: ThirukkuralKnowledgeBase,
    query: str,
    theme_key: str | None = None,
    history_topics_ta: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a 100% free, zero-API-key bilingual Tamil+English well-being response grounded in data/kurals.json."""
    cleaned = query.strip()

    requested = extract_kural_ids(cleaned)
    requested_chapters = extract_chapter_numbers(cleaned) if not requested else []
    wants_kural = bool(requested) or bool(requested_chapters) or requested_specific_flag(cleaned)
    matched_key = theme_key if theme_key in WELLBEING_THEMES else None
    expanded = expand_tamil_synonyms(expand_tamil_latin_aliases(cleaned))
    if matched_key is None and not requested and not requested_chapters:
        best_score = 0
        q_for_theme = expanded.casefold()
        for key, cfg in WELLBEING_THEMES.items():
            score = _theme_score(q_for_theme, cfg["keywords"])
            if score > best_score:
                best_score = score
                matched_key = key

    kurals: list[dict[str, Any]] = []
    if requested:
        matched_key = "specific"
        for kid in requested[:3]:
            k = kb.get_by_id(kid)
            if k:
                kurals.append(k)
        title_ta = "குறிப்பிட்ட குறள் விளக்கம்"
        title_en = "The Kural You Asked About"
        practice_ta = "இந்தக் குறளின் கருத்தை இன்று ஒரு சிறிய செயலாக மாற்றிப் பாருங்கள்."
        practice_en = "Turn one line of this couplet into a small action today."
    elif requested_chapters:
        matched_key = "specific"
        kurals = kb.get_chapter(requested_chapters[0])[:3]
        ch_name_ta = kurals[0]["chapter_name_ta"] if kurals else f"அதிகாரம் {requested_chapters[0]}"
        ch_name_en = kurals[0]["chapter_name"] if kurals else f"Chapter {requested_chapters[0]}"
        title_ta = f"அதிகாரம் {requested_chapters[0]} · {ch_name_ta}"
        title_en = f"Chapter {requested_chapters[0]} · {ch_name_en}"
        practice_ta = "இந்த அதிகாரத்தின் முதல் குறளை இன்று சிந்தித்துப் பாருங்கள்."
        practice_en = "Reflect on the opening Kural of this chapter today."
    elif matched_key:
        cfg = WELLBEING_THEMES[matched_key]
        # Theme Kurals are shown ONLY on explicit request. A feeling
        # ("my boss scolded me") must never receive Kurals unsolicited.
        if wants_kural:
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
        # Search hits count as "the user wants Kurals" ONLY on explicit ask.
        kurals = kb.search(expand_tamil_synonyms(expand_tamil_latin_aliases(cleaned)), limit=3) if (cleaned and wants_kural) else []
        title_ta = "திருக்குறள் நலவாழ்வு வழிகாட்டி"
        title_en = "Thirukkural Holistic Well-being"
        practice_ta = "உங்கள் மனதில் உள்ளதை மெதுவாகச் சொல்லுங்கள். நான் கேட்கிறேன்."
        practice_en = "Say what is on your mind slowly. I am listening. Ask for a Kural only if you want one."

    bullets_en = "\n".join(
        f"- **Kural #{k['id']}** (*{k['chapter_name']}* · {k['chapter_name_ta']}): {k['english_text']}"
        for k in kurals
    )

    lead = kurals[0] if kurals else None
    _is_specific = matched_key == "specific"
    tamil_speech, english_speech = conversational_speech(
        cleaned,
        matched_key if matched_key not in ("specific",) else "general",
        lead,
        history_topics_ta=history_topics_ta,
        requested_specific=_is_specific,
        wants_kural=wants_kural,
    )
    if _is_specific and lead:
        # keep the displayed practice honest and short
        practice_ta = "இந்தக் குறளை இன்று ஒரு முறை மெதுவாகப் படியுங்கள்."
        practice_en = "Read this Kural once slowly today."

    tracks = spoken_tracks(tamil_speech, english_speech)

    if kurals:
        reply_markdown = (
            f"### {title_ta} · {title_en}\n\n"
            f"{bullets_en}\n\n"
            f"**தமிழ் பயிற்சி (Tamil Practice):** {practice_ta}\n\n"
            f"**Practical Step:** {practice_en}"
        )
    else:
        # No Kural requested: plain human talk. No heading, no bullets,
        # no "Tamil Practice" / "Practical Step" Kural framing.
        reply_markdown = tamil_speech

    return {
        "theme": matched_key,
        "title_ta": title_ta,
        "title_en": title_en,
        "reply": reply_markdown,
        "tamil_speech": tracks["ta"],
        "english_speech": tracks["en"],
        "spoken_tracks": tracks,
        "practice_ta": practice_ta,
        "practice_en": practice_en,
        "kurals": kurals,
    }
