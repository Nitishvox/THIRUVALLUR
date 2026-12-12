#!/usr/bin/env python3
"""Local development preview server matching the Rust Axum API contract.

Serves `static/`, `/api/*` lookup/search endpoints, and `POST /api/chat`
(grounded Thirukkural chatbot powered by Groq) when Rust (`cargo`) is not
installed on the machine. Production and Docker builds use `src/main.rs`.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import random
import re
import tempfile
import threading
import time
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False

try:
    from groq import Groq
except ImportError:
    Groq = None  # type: ignore[assignment]

from crewai_app.tools import (
    ThirukkuralKnowledgeBase,
    WELLBEING_THEMES,
    build_local_wellbeing_response,
    expand_tamil_latin_aliases,
    expand_tamil_synonyms,
    extract_chapter_numbers,
    extract_kural_ids,
    has_tamil_script,
    pure_tamil_speech,
    spoken_tracks,
    user_wants_kural,
)
from crewai_app.voice_agent import transcribe_with_indicconformer

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / "crewai_app" / ".env")

DATA_PATH = Path(os.environ.get("DATA_PATH", ROOT / "data" / "kurals.json"))
STATIC_DIR = Path(os.environ.get("STATIC_DIR", ROOT / "static"))
MAX_SEARCH_QUERY_CHARS = 200
DEFAULT_SEARCH_LIMIT = 25
MAX_SEARCH_LIMIT = 100
MAX_CHAT_MESSAGE_CHARS = 500
DEFAULT_CHAT_MODEL = "openai/gpt-oss-120b"

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "for", "and", "or", "with", "how", "what", "why", "when",
    "where", "who", "which", "should", "can", "could", "would", "do", "does",
    "did", "about", "me", "my", "i", "we", "you", "your", "our", "they",
    "them", "their", "it", "this", "that", "these", "those", "tell", "explain",
    "give", "please", "kural", "thirukkural", "meaning", "describe", "thing",
    "things", "like", "make", "one", "some", "any", "from", "by", "as", "at",
    "hi", "hello", "hey", "vanakkam", "namaste", "thanks", "thank", "ok",
    "okay", "bye", "good", "morning", "afternoon", "evening", "night", "bro",
    "sir", "madam", "dear", "yes", "no", "fine", "great", "nice", "cool",
}

CASUAL_PHRASES = {
    "hi", "hii", "hiii", "hello", "hey", "heyy", "yo", "sup", "vanakkam",
    "வணக்கம்", "namaste", "good morning", "good afternoon", "good evening",
    "good night", "how are you", "how r u", "whats up", "what's up",
    "thanks", "thank you", "thx", "ok", "okay", "k", "cool", "nice",
    "great", "bye", "goodbye", "see you", "who are you", "what can you do",
}


def load_dataset(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    kurals = payload["kurals"]
    payload["_by_id"] = {k["id"]: k for k in kurals}
    return payload


DATASET = load_dataset(DATA_PATH)
KB = ThirukkuralKnowledgeBase(DATA_PATH)


def compute_facts_and_figures(dataset: dict[str, Any]) -> dict[str, Any]:
    """Compute verified corpus facts & figures directly from data/kurals.json."""
    kurals = dataset["kurals"]
    word_counter: Counter[str] = Counter()
    start_char_counter: Counter[str] = Counter()
    exact_4_3 = 0
    shortest: tuple[int, dict[str, Any]] | None = None
    longest: tuple[int, dict[str, Any]] | None = None

    for k in kurals:
        l1_count = len(k["tamil_line_1"].split())
        l2_count = len(k["tamil_line_2"].split())
        if l1_count == 4 and l2_count == 3:
            exact_4_3 += 1
        for w in k["tamil_text"].split():
            word_counter[w] += 1
        first_ch = k["tamil_line_1"].strip()[:1]
        if first_ch:
            start_char_counter[first_ch] += 1
        char_len = len(k["tamil_text"].replace("\n", ""))
        if shortest is None or char_len < shortest[0]:
            shortest = (char_len, k)
        if longest is None or char_len > longest[0]:
            longest = (char_len, k)

    return {
        "corpus": {
            "total_kurals": len(kurals),
            "total_chapters": len(dataset["chapters"]),
            "total_books": len(dataset["books"]),
            "total_iyals": len(dataset["iyals"]),
            "exact_4_plus_3_seer_kurals": exact_4_3,
            "total_tamil_tokens": sum(word_counter.values()),
            "unique_tamil_words": len(word_counter),
            "shortest_kural": {
                "id": shortest[1]["id"],
                "chars": shortest[0],
                "tamil_text": shortest[1]["tamil_text"],
                "english_text": shortest[1]["english_text"],
            } if shortest else None,
            "longest_kural": {
                "id": longest[1]["id"],
                "chars": longest[0],
                "tamil_text": longest[1]["tamil_text"],
                "english_text": longest[1]["english_text"],
            } if longest else None,
            "top_starting_chars": [
                {"char": ch, "count": cnt} for ch, cnt in start_char_counter.most_common(6)
            ],
            "top_tamil_words": [
                {"word": w, "count": cnt} for w, cnt in word_counter.most_common(8)
            ],
        },
        "books": dataset["books"],
        "iyals": dataset["iyals"],
        "wellbeing_themes": [
            {
                "key": key,
                "title_ta": cfg["title_ta"],
                "title_en": cfg["title_en"],
                "kural_ids": cfg["kural_ids"],
                "chapters": cfg["chapters"],
            }
            for key, cfg in WELLBEING_THEMES.items()
        ],
        "voice_stack": {
            "asr_name": "AI4Bharat IndicConformer",
            "asr_url": "https://ai4bharat.iitm.ac.in/areas/model/ASR/IndicConformer/",
            "monolingual_ta_model": "ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large",
            "monolingual_ta_params": "~120M (17 Conformer blocks, 512 dim, Hybrid CTC-RNNT)",
            "multilingual_model": "ai4bharat/indic-conformer-600m-multilingual",
            "multilingual_params": "~600M (22 scheduled Indian languages including Tamil)",
            "audio_format": "16 kHz mono PCM WAV",
            "tts_model": "Tamil female only: Indic Parler-TTS 'Jaya' (Apache-2.0) or Piper ta_IN-HemaLatha-medium (Jeyaram-K, Apache-2.0)",
            "tts_voice": "Female Tamil · Jaya (Indic Parler-TTS) / HemaLatha (Piper)",
            "license": "MIT Open Source (Zero API cost)",
        },
    }


FACTS_CACHE = compute_facts_and_figures(DATASET)


def is_casual_message(message: str) -> bool:
    """Detect greetings, small talk, or meta questions that do not need Kurals."""
    normalized = re.sub(r"[^\w\s\u0B80-\u0BFF']", " ", message.casefold())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return True
    if normalized in CASUAL_PHRASES:
        return True
    words = normalized.split()
    if len(words) <= 3 and all(w in STOPWORDS for w in words):
        return True
    return False


def _word_hit(token: str, text: str) -> bool:
    """Match whole words for ASCII tokens to avoid 'hi' hitting 'this', or substring for Tamil."""
    if any("\u0B80" <= ch <= "\u0BFF" for ch in token):
        return token in text
    return re.search(rf"\b{re.escape(token)}\b", text) is not None


def _tamil_stem_hit(token: str, text: str) -> bool:
    """Tamil words change their ending (கோபம் + அதிகம்). Match the first
    3-4 chars of a Tamil token as a substring so inflected forms still hit,
    while a random substring of a long word does not.
    """
    if not any("\u0B80" <= ch <= "\u0BFF" for ch in token):
        return False
    stem = token[:4] if len(token) >= 4 else token
    return stem in text


def select_relevant_kurals(message: str, limit: int = 3) -> list[dict[str, Any]]:
    """Find genuinely relevant Kurals; return [] for casual greetings/small talk."""
    if is_casual_message(message):
        return []
    # Latin-script Tamil ('kopam') and common spoken words (கோபம்) must become
    # corpus words (சினம் / வெகுளி) before tokenising, else they never match.
    message = expand_tamil_synonyms(expand_tamil_latin_aliases(message))

    explicit_ids = extract_kural_ids(message)
    explicit_chapters = extract_chapter_numbers(message) if not explicit_ids else []

    selected: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for kid in explicit_ids[:limit]:
        k = DATASET["_by_id"].get(kid)
        if k and kid not in seen_ids:
            selected.append(k)
            seen_ids.add(kid)

    if len(selected) >= limit:
        return selected[:limit]

    for ch_no in explicit_chapters:
        for k in KB.get_chapter(ch_no):
            if k["id"] not in seen_ids:
                selected.append(k)
                seen_ids.add(k["id"])
                if len(selected) >= limit:
                    return selected[:limit]

    low_msg = message.casefold()
    if not selected and any(p in low_msg for p in ("random kural", "any kural", "daily kural", "ஏதாவது ஒரு குறள்", "ஒரு குறள் சொல்லுங்கள்")):
        k = random.choice(DATASET["kurals"])
        selected.append(k)
        return selected[:limit]

    tokens = [
        tok for tok in re.findall(r"[\w\u0B80-\u0BFF]+", message.casefold())
        if len(tok) > 1 and tok not in STOPWORDS
    ]

    scored: list[tuple[int, dict[str, Any]]] = []
    if tokens:
        for k in DATASET["kurals"]:
            if k["id"] in seen_ids:
                continue
            ch_text = f"{k['chapter_name']} {k['chapter_name_ta']} {k['iyal_name']}".casefold()
            en_text = k["english_text"].casefold()
            ta_text = k["tamil_text"]
            score = 0
            for tok in tokens:
                if _word_hit(tok, ch_text) or _tamil_stem_hit(tok, ch_text):
                    score += 4
                if _word_hit(tok, en_text):
                    score += 3
                if _word_hit(tok, ta_text) or _tamil_stem_hit(tok, ta_text):
                    score += 5
            if score > 0:
                scored.append((score, k))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    for _, k in scored:
        selected.append(k)
        seen_ids.add(k["id"])
        if len(selected) >= limit:
            break

    if not selected:
        # Last rung: best well-being theme for this message (same themes the
        # voice agent uses). A user emotion word must always find its Kurals.
        from crewai_app.tools import _theme_score

        q = message.casefold()
        best_key, best_score = None, 0
        for key, cfg in WELLBEING_THEMES.items():
            s = _theme_score(q, cfg["keywords"])
            if s > best_score:
                best_key, best_score = key, s
        if best_key:
            for kid in WELLBEING_THEMES[best_key]["kural_ids"]:
                k = DATASET["_by_id"].get(kid)
                if k and kid not in seen_ids:
                    selected.append(k)
                    seen_ids.add(kid)
                    if len(selected) >= limit:
                        break

    return selected[:limit]


AGENT_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_kural_by_id",
            "description": "Retrieve a specific verified Thirukkural couplet by ID (1 to 1330).",
            "parameters": {
                "type": "object",
                "properties": {
                    "kural_id": {"type": "integer", "description": "Kural number from 1 to 1330."},
                },
                "required": ["kural_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_chapter_kurals",
            "description": "Retrieve Kurals from a specific Thirukkural chapter (1 to 133).",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_number": {"type": "integer", "description": "Chapter number 1 to 133."},
                    "limit": {"type": "integer", "description": "Number of kurals to return (1-5)."},
                },
                "required": ["chapter_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_kurals",
            "description": "Search the verified 1,330-kural corpus by Tamil or English keyword or theme.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Tamil or English topic or keyword."},
                    "book": {"type": "string", "enum": ["Virtue", "Wealth", "Love"], "description": "Optional book filter."},
                    "limit": {"type": "integer", "description": "Max results (1-5)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_random_kural",
            "description": "Retrieve one random verified Kural, optionally filtered by Book.",
            "parameters": {
                "type": "object",
                "properties": {
                    "book": {"type": "string", "enum": ["Virtue", "Wealth", "Love"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_thirukkural_structure",
            "description": "Get structural overview: 3 Books (Virtue, Wealth, Love), 10 Iyals, 133 Chapters, 1,330 Kurals.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _format_tool_kural(k: dict[str, Any]) -> str:
    return (
        f"Kural #{k['id']} | Book: {k['book']} ({k['book_ta']}) | "
        f"Chapter {k['chapter_number']}: {k['chapter_name']} ({k['chapter_name_ta']})\n"
        f"Tamil: {k['tamil_line_1']} / {k['tamil_line_2']}\n"
        f"English: {k['english_text']}"
    )


def _execute_agent_tool(
    name: str,
    raw_args: str | dict[str, Any],
    collected_kurals: list[dict[str, Any]],
    seen_ids: set[int],
    agent_steps: list[str],
) -> str:
    """Execute one grounded Thirukkural corpus tool and track cited Kurals."""
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
    except Exception:
        args = {}

    def _add(items: list[dict[str, Any]]) -> None:
        for item in items:
            kid = item.get("id")
            if isinstance(kid, int) and kid not in seen_ids:
                collected_kurals.append(item)
                seen_ids.add(kid)

    if name == "get_kural_by_id":
        kid = int(args.get("kural_id", 0) or 0)
        k = KB.get_by_id(kid)
        agent_steps.append(f"get_kural_by_id(#{kid})")
        if not k:
            return f"Kural #{kid} not found. Valid IDs are 1..1330."
        _add([k])
        return _format_tool_kural(k)

    if name == "get_chapter_kurals":
        ch = int(args.get("chapter_number", 0) or 0)
        lim = max(1, min(int(args.get("limit", 3) or 3), 5))
        rows = KB.get_chapter(ch)[:lim]
        agent_steps.append(f"get_chapter_kurals(Ch.{ch})")
        if not rows:
            return f"Chapter {ch} not found. Valid chapters are 1..133."
        _add(rows)
        return "\n\n".join(_format_tool_kural(k) for k in rows)

    if name == "search_kurals":
        q = str(args.get("query", "")).strip()
        book = args.get("book")
        lim = max(1, min(int(args.get("limit", 3) or 3), 5))
        expanded_q = expand_tamil_synonyms(expand_tamil_latin_aliases(q))
        hits = KB.search(expanded_q, book=book, limit=lim)
        if not hits:
            hits = select_relevant_kurals(q, limit=lim)
        agent_steps.append(f"search_kurals('{q[:24]}')")
        if not hits:
            return f"No Kurals matched '{q}'."
        _add(hits)
        return "\n\n".join(_format_tool_kural(k) for k in hits)

    if name == "get_random_kural":
        book = str(args.get("book") or "").strip().casefold()
        pool = [k for k in DATASET["kurals"] if not book or k["book"].casefold() == book]
        chosen = random.choice(pool or DATASET["kurals"])
        agent_steps.append(f"get_random_kural(#{chosen['id']})")
        _add([chosen])
        return _format_tool_kural(chosen)

    if name == "get_thirukkural_structure":
        agent_steps.append("get_thirukkural_structure")
        return json.dumps(KB.get_values_summary(), ensure_ascii=False)

    return f"Unknown tool '{name}'."


def _run_groq_agentic(
    client: Any,
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    temperature: float,
    allow_tools: bool,
    initial_kurals: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Run Groq completion with optional multi-step tool calling, safe for mocks."""
    tool_kurals: list[dict[str, Any]] = []
    tool_seen_ids: set[int] = set()
    agent_steps: list[str] = []

    def _merged_kurals() -> list[dict[str, Any]]:
        if not tool_kurals:
            return list(initial_kurals)[:3]
        out = list(tool_kurals)
        seen = set(tool_seen_ids)
        for k in initial_kurals:
            kid = k.get("id")
            if isinstance(kid, int) and kid not in seen:
                out.append(k)
                seen.add(kid)
        return out[:3]

    if allow_tools:
        working = list(messages)
        for _ in range(3):
            try:
                completion = client.chat.completions.create(
                    model=model,
                    messages=working,
                    tools=AGENT_TOOL_SCHEMAS,
                    tool_choice="auto",
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
            except TypeError:
                # Mocked Groq clients in unit tests only accept the 4 core args.
                allow_tools = False
                break

            msg = completion.choices[0].message
            tool_calls = getattr(msg, "tool_calls", None) or []
            if not tool_calls:
                text = (getattr(msg, "content", None) or "").strip()
                return text, _merged_kurals(), agent_steps

            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": getattr(msg, "content", None) or "",
                "tool_calls": [
                    {
                        "id": getattr(tc, "id", f"call_{idx}"),
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for idx, tc in enumerate(tool_calls)
                ],
            }
            working.append(assistant_entry)
            for idx, tc in enumerate(tool_calls):
                result_str = _execute_agent_tool(
                    tc.function.name,
                    tc.function.arguments or "{}",
                    tool_kurals,
                    tool_seen_ids,
                    agent_steps,
                )
                working.append(
                    {
                        "role": "tool",
                        "tool_call_id": getattr(tc, "id", f"call_{idx}"),
                        "content": result_str,
                    }
                )

    completion = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    text = (completion.choices[0].message.content or "").strip()
    return text, _merged_kurals(), agent_steps


def build_system_prompt(kurals: list[dict[str, Any]], allow_tools: bool = False) -> str:
    """Grounded prompt for the chat LLM. The model must answer the user's
    actual question first, then explain only the verified Kurals below.
    """
    if not kurals:
        tool_note = (
            "- You have tools (`get_kural_by_id`, `get_chapter_kurals`, `search_kurals`, "
            "`get_random_kural`, `get_thirukkural_structure`). Use them ONLY if the user "
            "explicitly asks for a Kural, chapter, quote, or Thirukkural structure.\n"
            if allow_tools
            else ""
        )
        return (
            "You are Thirukkural AI, a warm, concise assistant for the Thirukkural "
            "(1,330 classical Tamil couplets across Virtue, Wealth, and Love).\n\n"
            "Instructions:\n"
            "- Respond naturally, empathetically, and clearly in 1-4 sentences.\n"
            + tool_note +
            "- Do NOT quote or invent random Kural numbers or couplets unless the user asked for a Kural or you retrieved one via a tool.\n"
            "- Reply in the same language the user used (Tamil script if they wrote Tamil, "
            "English if they wrote English, or clear Tamil+English if they mixed both)."
        )

    context_blocks = [
        (
            f"Kural #{k['id']} | Book: {k['book']} ({k['book_ta']}) | "
            f"Iyal: {k['iyal_name']} | Chapter {k['chapter_number']}: {k['chapter_name']}\n"
            f"Tamil: {k['tamil_line_1']} / {k['tamil_line_2']}\n"
            f"English: {k['english_text']}"
        )
        for k in kurals
    ]

    return (
        "You are Thirukkural AI, a wise, practical assistant grounded in Thiruvalluvar's Thirukkural.\n\n"
        "Instructions:\n"
        "1. Answer the user's actual question FIRST, in 1-2 warm, direct sentences.\n"
        "2. STRICT KURAL GATE: Explain ONLY verified Kurals from the context below or retrieved via your tools, citing each as Kural #ID. "
        "Never invent Kural IDs, Tamil lines, or translations.\n"
        "3. The UI already shows full Kural cards, so do NOT repeat raw couplet blocks. "
        "Explain what each Kural means for the user's situation in one short line.\n"
        "4. End with ONE clear practical takeaway the user can do today.\n"
        "5. Keep it short: at most 5 short paragraphs or bullets, no markdown tables.\n"
        "6. Reply in the same language the user used (Tamil script if they wrote Tamil, "
        "English if they wrote English).\n\n"
        "Verified Kurals:\n" + "\n\n---\n\n".join(context_blocks)
    )


def generate_local_chat_reply(message: str, kurals: list[dict[str, Any]]) -> dict[str, Any]:
    """Offline grounded reply when GROQ_API_KEY is not configured.

    Proper behaviour per case:
    - greeting/small talk  -> friendly greeting (no Kural list)
    - topic/question       -> short answer + the matched Kurals explained
    - no match             -> honest "I could not find a Kural for that" + help, never silence
    """
    ta = has_tamil_script(message)
    if is_casual_message(message):
        return {
            "reply": (
                "Vanakkam! வணக்கம்! இன்று உங்களுக்கு எப்படி உதவலாம்? "
                "மன அழுத்தம், கோபம், உடல் நலம், நட்பு அல்லது 1 முதல் 1330 வரை எந்தக் குறளையும் கேட்கலாம்."
                if ta
                else "Vanakkam! வணக்கம்! How can I help you today?\n\n"
                "You can ask about stress, anger, health, gratitude, friendship, "
                "or any Kural number from 1 to 1330."
            ),
            "kurals": [],
            "model": "local-open-corpus",
            "agent_steps": ["greeting"],
        }
    if not kurals and not user_wants_kural(message):
        # Normal talk: listen first. No Kural, no heading, no practice framing.
        talk_ta = "நீங்கள் சொன்னதைக் கேட்டேன். அது உங்கள் மனதில் இருக்கிறது. அதைப் பற்றி இன்னும் சொல்ல முடியுமா?"
        talk_en = "I hear you. It is on your mind. Can you tell me more about that? If you want a Kural, just ask for one."
        return {
            "reply": talk_ta if ta else talk_en,
            "kurals": [],
            "model": "local-open-corpus",
            "agent_steps": ["conversational"],
        }
    if not kurals:
        return {
            "reply": (
                "அந்தக் கேள்விக்குப் பொருத்தமான குறள் கிடைக்கவில்லை.\n\n"
                "கோபம், அமைதி, நட்பு, நன்றி போன்ற சொற்களைப் பயன்படுத்தி அல்லது 1 முதல் 1330 வரை குறள் எண்ணைக் கேளுங்கள்."
                if ta
                else "I could not find a Kural that matches that question.\n\n"
                "Please try different words — for example anger, stress, health, "
                "gratitude, friendship, leadership — or ask for a specific Kural "
                "number from 1 to 1330. If you only want to talk, tell me what is on your mind — "
                "I will listen, and give a Kural only when you ask for one."
            ),
            "kurals": [],
            "model": "local-open-corpus",
            "agent_steps": ["search_kurals(no_match)"],
        }
    lead = kurals[0]
    if ta:
        lines = [
            f"குறள் #{lead['id']} ({lead['chapter_name_ta']} · {lead['chapter_name']}):",
            lead["english_text"],
        ]
        if len(kurals) > 1:
            lines.append("")
            lines.append("தொடர்புடைய குறள்கள்:")
            for k in kurals[1:]:
                lines.append(
                    f"- **குறள் #{k['id']}** (*{k['chapter_name_ta']}* · {k['chapter_name']}): {k['english_text']}"
                )
        lines.append("")
        lines.append(
            "பயிற்சி: மேலே உள்ள குறளை மெதுவாகப் படித்து, இன்று ஒரு சிறிய நல்ல செயலைத் தொடங்குங்கள். "
            "தமிழ் குரலில் கேட்க **▶** அழுத்துங்கள்."
        )
    else:
        lines = [
            f"Based on Kural #{lead['id']} ({lead['chapter_name']} · {lead['chapter_name_ta']}):",
            lead["english_text"],
        ]
        if len(kurals) > 1:
            lines.append("")
            lines.append("Related Kurals:")
            for k in kurals[1:]:
                lines.append(
                    f"- **Kural #{k['id']}** (*{k['chapter_name']}* · {k['chapter_name_ta']}): {k['english_text']}"
                )
        lines.append("")
        lines.append(
            "Takeaway: read the Kural above once slowly, then choose one small action from it today. "
            "Tap **▶** on the card to hear the Tamil recitation."
        )
    return {
        "reply": "\n".join(lines),
        "kurals": kurals,
        "model": "local-open-corpus",
        "agent_steps": [f"grounded: #{k['id']}" for k in kurals],
    }


def generate_chat_reply(message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    """Retrieve grounded Kurals (when relevant) and synthesize a reply via Agentic Groq or free local mode."""
    wants_kural = user_wants_kural(message)
    kurals = select_relevant_kurals(message, limit=3) if wants_kural else []
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key or Groq is None:
        return generate_local_chat_reply(message, kurals)

    model = os.environ.get("GROQ_CHAT_MODEL") or os.environ.get("MODEL", DEFAULT_CHAT_MODEL)
    if model.startswith("groq/"):
        model = model[len("groq/"):]

    allow_tools = wants_kural and not is_casual_message(message)
    system_prompt = build_system_prompt(kurals, allow_tools=allow_tools)

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for turn in history[-6:]:
        role = turn.get("role", "")
        content = str(turn.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:500]})
    messages.append({"role": "user", "content": message})

    try:
        client = Groq(api_key=api_key)
        reply_text, final_kurals, agent_steps = _run_groq_agentic(
            client,
            model,
            messages,
            max_tokens=1400,
            temperature=0.4,
            allow_tools=allow_tools,
            initial_kurals=kurals,
        )
    except Exception as exc:
        # Fallback ladder: Groq failed -> local grounded reply, never silence.
        print(f"Groq chat failed ({exc}); serving local reply")
        return generate_local_chat_reply(message, kurals)
    if not reply_text:
        if final_kurals:
            reply_text = (
                f"Based on Kural #{final_kurals[0]['id']} ({final_kurals[0]['chapter_name']}): "
                f"{final_kurals[0]['english_text']}"
            )
        else:
            reply_text = "Vanakkam! Ask me about any life topic or Kural number (1-1330), and I will share relevant Kurals and their meaning."

    if final_kurals and not agent_steps:
        agent_steps = [f"grounded: #{k['id']}" for k in final_kurals]

    return {
        "reply": reply_text,
        "kurals": final_kurals,
        "model": model,
        "agent_steps": agent_steps,
    }


def _strip_markdown_for_speech(text: str, max_chars: int = 700) -> str:
    cleaned = re.sub(r"```[\s\S]*?```", " ", str(text or ""))
    cleaned = re.sub(r"[#*_`>|]", " ", cleaned)
    cleaned = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", " ", cleaned)
    cleaned = cleaned.replace("—", ", ").replace("–", ", ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:") + "."
    return cleaned


def detect_voice_intent(message: str) -> str | None:
    """Route spoken small talk so the agent does not answer a 'thank you' with a canned greeting."""
    text = re.sub(r"[^\w\s\u0B80-\u0BFF']", " ", message.casefold())
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "greeting"
    words = set(text.split())
    if words & {"thanks", "thank", "thankyou", "thx", "நன்றி", "நன்றிகள்"}:
        return "thanks"
    if words & {"bye", "goodbye", "goodnight", "farewell", "பை", "விடை"}:
        return "bye"
    if "how are you" in text or "how r u" in text or "எப்படி இருக்க" in text:
        return "how_are_you"
    if "who are you" in text or "what can you do" in text or "நீ யார்" in text:
        return "identity"
    if is_casual_message(message):
        return "greeting"
    return None


def _history_topics_ta(history: list[dict[str, str]]) -> list[str]:
    """Last user topics from history, Tamil-first, for follow-up answers."""
    topics: list[str] = []
    for turn in reversed(history or []):
        if turn.get("role") == "user":
            txt = str(turn.get("content", "")).strip()
            if txt:
                topics.append(txt)
    return topics


def _history_followup_short(message: str, history: list[dict[str, str]]) -> bool:
    """Short replies like 'yes', 'continue', 'சொல்லுங்க' continue the last topic."""
    m = re.sub(r"[^\w\s\u0B80-\u0BFF']", " ", str(message or "").casefold())
    m = re.sub(r"\s+", " ", m).strip()
    if not m or not history:
        return False
    continue_words = {
        "yes", "yeah", "ok", "okay", "continue", "go on", "tell me more", "more",
        "சரி", "சொல்லுங்கள்", "சொல்லு", "தொடருங்கள்", "மேலும்", "ஆம்",
    }
    words = set(m.split())
    return bool(words & continue_words) and len(m.split()) <= 5


def generate_voice_agent_reply(
    message: str,
    history: list[dict[str, str]],
    language: str = "ta",
    mode: str = "wellbeing",
) -> dict[str, Any]:
    """Live conversational Voice Agent using Agentic Groq (`openai/gpt-oss-120b`), Ollama, or free local corpus."""
    cleaned = message.strip()
    intent = detect_voice_intent(cleaned)
    api_key = os.environ.get("GROQ_API_KEY")
    ollama_model = os.environ.get("OLLAMA_MODEL", "").strip()
    has_llm = bool((api_key and Groq is not None) or ollama_model)

    raw_lang = str(language or "ta").strip().lower()
    if raw_lang.startswith("bi") or raw_lang == "auto":
        requested = "ta" if has_tamil_script(cleaned) else ("en" if re.search(r"[A-Za-z]", cleaned) else "ta")
        is_bilingual_mode = True
    elif raw_lang.startswith("en"):
        requested = "en"
        is_bilingual_mode = False
    else:
        requested = "ta"
        is_bilingual_mode = False

    user_topics = _history_topics_ta(history)
    last_user_topic = user_topics[0] if user_topics else ""

    # Follow-up without an LLM: "yes / continue / சொல்லுங்கள்" continues the last user topic.
    if _history_followup_short(cleaned, history) and not has_llm:
        wb = build_local_wellbeing_response(
            KB, last_user_topic or cleaned,
            history_topics_ta=user_topics,
        )
        tracks = dict(wb["spoken_tracks"])
        if not has_tamil_script(tracks.get("ta", "")):
            tracks["ta"] = "முன்பு பேசியதைத் தொடர்ந்து சொல்லுங்கள். நான் கேட்கிறேன்."
        return {
            "reply": wb["reply"],
            "spoken_reply": tracks[requested],
            "spoken_bilingual": tracks[requested],
            "spoken_lang": "en-IN" if requested == "en" else "ta-IN",
            "spoken_tracks": tracks,
            "kurals": wb["kurals"][:2] if user_wants_kural(last_user_topic or cleaned) else [],
            "theme": wb["theme"],
            "model": "local-open-corpus",
            "agent_steps": ["followup_context"],
        }

    casual = is_casual_message(cleaned) or intent in {"thanks", "bye", "how_are_you", "identity"}
    wants_kural = user_wants_kural(cleaned)

    if casual:
        kurals: list[dict[str, Any]] = []
        theme_key = intent or "greeting"
        casual_lines = {
            "thanks": (
                "மிக்க நன்றி. சொல்லுங்கள், இன்று உங்கள் மனம் எப்படி இருக்கிறது?",
                "Thank you. Tell me, how is your mind today?",
            ),
            "bye": (
                "சரி, நன்றி. உங்கள் நாள் அமைதியாக அமையட்டும். மீண்டும் பேச விரும்பினால் வாங்க.",
                "Take care, and may your day stay calm. Come back whenever you want to talk again.",
            ),
            "how_are_you": (
                "நான் நன்றாக இருக்கிறேன். நீங்கள் எப்படி இருக்கிறீர்கள்?",
                "I am well. How are you?",
            ),
            "identity": (
                "நான் உங்கள் திருக்குறள் குரல் துணை. நீங்கள் சொல்வதைக் கேட்டு, குறளோடு பேசுவேன். இன்று என்ன பேசலாம்?",
                "I am your Thirukkural voice companion. I listen to you and talk with a Kural. What shall we talk about today?",
            ),
            "greeting": (
                "வணக்கம்! நான் கேட்கிறேன். இன்று எப்படி உணர்கிறீர்கள்?",
                "Vanakkam! I am listening. How do you feel today?",
            ),
        }
        ta_line, en_line = casual_lines.get(theme_key, casual_lines["greeting"])
        tracks = spoken_tracks(ta_line, en_line)
        local_reply = ta_line if requested == "ta" else en_line
    else:
        wb = build_local_wellbeing_response(
            KB, cleaned, history_topics_ta=user_topics
        )
        kurals = wb["kurals"][:2] if wants_kural else []
        theme_key = wb["theme"]
        tracks = dict(wb["spoken_tracks"])
        local_reply = wb["reply"] if (requested == "ta" or kurals) else tracks["en"]

    # Guard the pure-Tamil track: nothing Latin or numeric may reach the pure-Tamil track.
    tracks = {
        "ta": pure_tamil_speech(tracks.get("ta", "")),
        "en": re.sub(r"\s+", " ", str(tracks.get("en", ""))).strip(),
    }

    def voice_payload(
        reply_text: str,
        model_name: str,
        spoken_override: dict[str, str] | None = None,
        used_kurals: list[dict[str, Any]] | None = None,
        steps: list[str] | None = None,
    ) -> dict[str, Any]:
        """Reply text plus pure tracks and bilingual speech for natural multi-voice playback."""
        final_kurals = used_kurals if used_kurals is not None else kurals
        model_spoken = _strip_markdown_for_speech(reply_text)
        if spoken_override is not None:
            spoken_map = dict(spoken_override)
            bilingual_spoken = spoken_map[requested]
        else:
            bilingual_spoken = model_spoken or tracks[requested]
            if requested == "en":
                spoken_map = {"ta": tracks["ta"], "en": model_spoken or tracks["en"]}
            else:
                tamil_only = pure_tamil_speech(model_spoken)
                spoken_map = {
                    "ta": tamil_only if has_tamil_script(tamil_only) else tracks["ta"],
                    "en": tracks["en"],
                }
        spoken_map = {
            "ta": pure_tamil_speech(spoken_map.get("ta", "")),
            "en": re.sub(r"\s+", " ", str(spoken_map.get("en", ""))).strip(),
        }
        _ta_sents = re.split(r"(?<=[.!?])\s+", spoken_map["ta"])
        if len(_ta_sents) > 5:
            spoken_map["ta"] = " ".join(_ta_sents[:2] + _ta_sents[-2:]).strip()
        if len(spoken_map["ta"]) > 650:
            _cut = spoken_map["ta"][:650].rsplit(" ", 1)[0].rstrip(" ,;")
            spoken_map["ta"] = _cut + "."

        chosen_reply = spoken_map[requested]
        if is_bilingual_mode and bilingual_spoken:
            chosen_reply = bilingual_spoken

        return {
            "reply": reply_text,
            "spoken_reply": chosen_reply,
            "spoken_bilingual": bilingual_spoken or chosen_reply,
            "spoken_lang": "en-IN" if requested == "en" else "ta-IN",
            "spoken_tracks": spoken_map,
            "kurals": final_kurals,
            "theme": theme_key,
            "model": model_name,
            "agent_steps": steps or ([f"grounded: #{k['id']}" for k in final_kurals] if final_kurals else ["conversational"]),
        }

    if casual or not has_llm:
        return voice_payload(local_reply, "local-open-corpus", spoken_override=tracks)

    lang_instruction = (
        "Speak in natural, everyday spoken Tamil (தமிழ்). Use clear Tamil words where natural; if a modern English word is needed, keep it brief."
        if requested == "ta" and not is_bilingual_mode
        else (
            "Speak in warm, natural English, keeping any Tamil Kural in its English meaning."
            if requested == "en" and not is_bilingual_mode
            else "Respond in the same language (Tamil, English, or natural bilingual Tamil+English) that the user used."
        )
    )
    context_blocks = "\n".join(
        f"Kural #{k['id']} ({k['chapter_name_ta']} / {k['chapter_name']}): "
        f"{k['tamil_line_1']} {k['tamil_line_2']} — {k['english_text']}"
        for k in kurals
    )
    allow_tools = wants_kural
    tool_instruction = (
        "- You have corpus tools (`get_kural_by_id`, `get_chapter_kurals`, `search_kurals`, `get_random_kural`). "
        "Use them ONLY when the user asks for a Kural, chapter, or quote.\n"
        if allow_tools
        else ""
    )
    system_prompt = (
        "You are Thiruvalluvar Voice Agent, a warm, unhurried well-being companion "
        "grounded strictly in the Thirukkural.\n"
        f"- {lang_instruction}\n"
        + tool_instruction +
        "- Talk like a real person in a short conversation, not a lecture.\n"
        "- First acknowledge the user's own topic in your own words so they feel heard.\n"
        "- Reply in 2 to 4 SHORT spoken sentences only (about 35-65 words). "
        "One idea per sentence.\n"
        "- STRICT KURAL GATE: share a Kural ONLY if the user explicitly asks for one (says kural/Kural number/chapter/Tamil word for Kural). "
        "Otherwise give NO Kural at all — no number, no couplet, no meaning, no 'Valluvar says'. Talk warmly like a supportive friend.\n"
        "- Remember the conversation history: if the user says yes/continue, "
        "continue the SAME topic. Never restart with a greeting.\n"
        "- End with ONE short, easy question.\n"
        "- Write for the ear: no markdown, bullets, headings, emojis, brackets, or hash signs.\n"
        "- Do not present any breathing or practice step as if it comes from a Kural "
        "unless a Verified Kural below says so.\n"
        "- If the user sounds distressed, lead with empathy, encourage them to talk to "
        "someone they trust, and never present yourself as a doctor or emergency service.\n"
        "- Never invent Kural numbers or lines outside the Verified Kurals below.\n"
        + (f"\nVerified Kurals:\n{context_blocks}" if context_blocks else "\nNo Kural needed unless the user asks for one.")
    )
    msgs: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for turn in history[-6:]:
        role = turn.get("role", "")
        content = str(turn.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            msgs.append({"role": role, "content": content[:400]})
    msgs.append({"role": "user", "content": cleaned})

    if api_key and Groq is not None:
        model = os.environ.get("GROQ_CHAT_MODEL") or os.environ.get("MODEL", DEFAULT_CHAT_MODEL)
        if model.startswith("groq/"):
            model = model[len("groq/"):]
        try:
            client = Groq(api_key=api_key)
            llm_text, final_kurals, steps = _run_groq_agentic(
                client,
                model,
                msgs,
                max_tokens=512,
                temperature=0.55,
                allow_tools=allow_tools,
                initial_kurals=kurals,
            )
            if llm_text:
                if requested == "ta" and not is_bilingual_mode and has_tamil_script(cleaned) and not has_tamil_script(llm_text):
                    return voice_payload(local_reply, "local-open-corpus", spoken_override=tracks)
                return voice_payload(
                    llm_text,
                    model,
                    used_kurals=final_kurals[:2] if wants_kural else [],
                    steps=steps,
                )
        except Exception:
            pass
    elif ollama_model:
        try:
            import requests

            ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/chat")
            r = requests.post(
                ollama_url,
                json={"model": ollama_model, "messages": msgs, "stream": False},
                timeout=30,
            )
            if r.status_code == 200:
                llm_text = str(r.json().get("message", {}).get("content", "")).strip()
                if llm_text:
                    return voice_payload(llm_text, f"ollama/{ollama_model}")
        except Exception:
            pass

    return voice_payload(local_reply, "local-open-corpus", spoken_override=tracks)


class ThirukkuralPreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}")

    def _send_json(self, status: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_wav(self, wav_path: Path, engine: str) -> None:
        raw = wav_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-TTS-Engine", engine[:120])
        self.send_header("X-TTS-Voice", "female")
        self.end_headers()
        self.wfile.write(raw)

    def _send_static(self, rel_path: str) -> None:
        clean_rel = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
        candidate = (STATIC_DIR / clean_rel).resolve()
        if not str(candidate).startswith(str(STATIC_DIR.resolve())) or not candidate.is_file():
            candidate = (STATIC_DIR / "index.html").resolve()
        content_type, _ = mimetypes.guess_type(str(candidate))
        if not content_type:
            content_type = "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type = f"{content_type}; charset=utf-8"
        raw = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self, max_bytes: int = 32768) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
            return None
        if length <= 0 or length > max_bytes:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request body is empty or too large."})
            return None
        return self.rfile.read(length)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/voice/transcribe":
            raw_body = self._read_body(max_bytes=6 * 1024 * 1024)
            if raw_body is None:
                return
            qs_post = parse_qs(parsed.query)
            ctype = (self.headers.get("Content-Type") or "").lower()
            language = str((qs_post.get("language") or ["ta"])[0]).strip() or "ta"
            if language.startswith("bi") or language == "auto":
                language = "ta"
            decoder = str((qs_post.get("decoder") or ["rnnt"])[0]).strip() or "rnnt"
            wav_bytes: bytes | None = None
            if "application/json" in ctype:
                try:
                    payload = json.loads(raw_body.decode("utf-8"))
                    b64 = str(payload.get("audio_base64", "")).strip()
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    wav_bytes = base64.b64decode(b64)
                    language = str(payload.get("language", language)).strip() or language
                    decoder = str(payload.get("decoder", decoder)).strip() or decoder
                except Exception:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid audio_base64 JSON payload."})
                    return
            else:
                wav_bytes = raw_body

            if not wav_bytes or len(wav_bytes) < 44:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please provide a valid 16kHz mono WAV recording."})
                return

            tmp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                    tf.write(wav_bytes)
                    tmp_path = Path(tf.name)
                res = transcribe_with_indicconformer(tmp_path, language=language, decoder=decoder)
                self._send_json(HTTPStatus.OK, res)
            except RuntimeError as exc:
                self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Audio transcription failed: {exc}"})
            finally:
                if tmp_path is not None and tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
            return

        if parsed.path == "/api/voice/tts":
            raw_body = self._read_body(max_bytes=32768)
            if raw_body is None:
                return
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return
            text = str(payload.get("text", "")).strip()
            if not text:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Provide text to speak."})
                return
            if len(text) > 1200:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Text exceeds 1200 characters."})
                return
            engine = str(payload.get("engine", "")).strip() or None

            from crewai_app import tts as female_tts

            tmp_path: Path | None = None
            try:
                fd, tmp_name = tempfile.mkstemp(suffix=".wav")
                os.close(fd)
                tmp_path = Path(tmp_name)
                meta = female_tts.synthesize_tamil_female(text, tmp_path, engine=engine)
                self._send_wav(tmp_path, str(meta.get("engine", "tamil-female")))
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except RuntimeError as exc:
                self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Tamil female TTS failed: {exc}"},
                )
            finally:
                if tmp_path is not None and tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
            return

        if parsed.path == "/api/wellbeing":
            raw_body = self._read_body(max_bytes=32768)
            if raw_body is None:
                return
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return
            query = str(payload.get("query", "")).strip()
            theme = payload.get("theme")
            if theme is not None:
                theme = str(theme).strip() or None
            if not query and not theme:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Provide a Tamil/English well-being query or theme."})
                return
            if len(query) > MAX_CHAT_MESSAGE_CHARS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Query exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."},
                )
                return
            result = build_local_wellbeing_response(KB, query, theme_key=theme)
            result["mode"] = "local-open-corpus"
            self._send_json(HTTPStatus.OK, result)
            return

        if parsed.path == "/api/voice/agent":
            raw_body = self._read_body(max_bytes=32768)
            if raw_body is None:
                return
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return
            message = str(payload.get("message", "")).strip()
            if not message:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please speak or type a message."})
                return
            if len(message) > MAX_CHAT_MESSAGE_CHARS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."},
                )
                return
            history = payload.get("history") if isinstance(payload.get("history"), list) else []
            language = str(payload.get("language", "ta")).strip() or "ta"
            mode = str(payload.get("mode", "wellbeing")).strip() or "wellbeing"
            result = generate_voice_agent_reply(message, history, language=language, mode=mode)
            self._send_json(HTTPStatus.OK, result)
            return

        if parsed.path == "/api/chat/stream":
            raw_body = self._read_body(max_bytes=32768)
            if raw_body is None:
                return
            try:
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return

            message = str(payload.get("message", "")).strip()
            if not message:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please enter a question."})
                return
            if len(message) > MAX_CHAT_MESSAGE_CHARS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."},
                )
                return

            history = payload.get("history") if isinstance(payload.get("history"), list) else []
            kurals = select_relevant_kurals(message, limit=3) if user_wants_kural(message) else []

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.close_connection = True

            def send_event(obj: Any) -> None:
                try:
                    self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            api_key = os.environ.get("GROQ_API_KEY")
            try:
                if not api_key or Groq is None:
                    result = generate_local_chat_reply(message, kurals)
                    reply_text = result["reply"]
                    for token in reply_text.split(" "):
                        send_event({"delta": token + " "})
                        time.sleep(0.012)
                    send_event({
                        "done": True,
                        "reply": reply_text,
                        "kurals": kurals,
                        "model": result.get("model", "local-open-corpus"),
                        "agent_steps": result.get("agent_steps", []),
                    })
                    return

                model = os.environ.get("GROQ_CHAT_MODEL") or os.environ.get("MODEL", DEFAULT_CHAT_MODEL)
                if model.startswith("groq/"):
                    model = model[len("groq/"):]

                wants_kural = user_wants_kural(message)
                # When Kural/chapter tools can help, run the agentic loop and stream out the final grounded answer.
                if wants_kural and not is_casual_message(message):
                    result = generate_chat_reply(message, history)
                    reply_text = result["reply"]
                    for token in reply_text.split(" "):
                        send_event({"delta": token + " "})
                        time.sleep(0.01)
                    send_event({
                        "done": True,
                        "reply": reply_text,
                        "kurals": result.get("kurals", kurals),
                        "model": result.get("model", model),
                        "agent_steps": result.get("agent_steps", []),
                    })
                    return

                system_prompt = build_system_prompt(kurals)
                msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
                for turn in history[-6:]:
                    role = turn.get("role", "")
                    content = str(turn.get("content", "")).strip()
                    if role in ("user", "assistant") and content:
                        msgs.append({"role": role, "content": content[:500]})
                msgs.append({"role": "user", "content": message})

                client = Groq(api_key=api_key)
                completion = client.chat.completions.create(
                    model=model,
                    messages=msgs,
                    max_tokens=1400,
                    temperature=0.4,
                    stream=True,
                )
                full_text = ""
                for chunk in completion:
                    try:
                        delta = chunk.choices[0].delta.content
                    except Exception:
                        delta = None
                    if delta:
                        full_text += delta
                        send_event({"delta": delta})
                if not full_text.strip():
                    if kurals:
                        full_text = (
                            f"Based on Kural #{kurals[0]['id']} ({kurals[0]['chapter_name']}): "
                            f"{kurals[0]['english_text']}"
                        )
                    else:
                        full_text = "Vanakkam! Ask me about any life topic or Kural number (1-1330), and I will share relevant Kurals and their meaning."
                    send_event({"delta": full_text})
                send_event({
                    "done": True,
                    "reply": full_text.strip(),
                    "kurals": kurals,
                    "model": model,
                    "agent_steps": ["conversational"],
                })
            except Exception:
                # Never leave the chat stuck in error if Groq fails mid-stream; serve local grounded reply.
                result = generate_local_chat_reply(message, kurals)
                reply_text = result["reply"]
                send_event({"delta": reply_text})
                send_event({
                    "done": True,
                    "reply": reply_text,
                    "kurals": kurals,
                    "model": result.get("model", "local-open-corpus"),
                    "agent_steps": result.get("agent_steps", []),
                })
            return

        if parsed.path != "/api/chat":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        raw_body = self._read_body(max_bytes=32768)
        if raw_body is None:
            return

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
            return

        message = str(payload.get("message", "")).strip()
        if not message:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please enter a question."})
            return
        if len(message) > MAX_CHAT_MESSAGE_CHARS:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": f"Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."},
            )
            return

        history = payload.get("history") if isinstance(payload.get("history"), list) else []
        try:
            result = generate_chat_reply(message, history)
            self._send_json(HTTPStatus.OK, result)
        except RuntimeError as exc:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
        except Exception:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": "Unable to reach Groq chat service right now."})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/voice/tts/status":
            from crewai_app import tts as female_tts

            self._send_json(HTTPStatus.OK, female_tts.tts_engine_status())
            return

        if path == "/api/facts":
            self._send_json(HTTPStatus.OK, FACTS_CACHE)
            return

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "kurals_count": len(DATASET["kurals"]),
                    "chapters_count": len(DATASET["chapters"]),
                    "books_count": len(DATASET["books"]),
                    "iyals_count": len(DATASET["iyals"]),
                    # Parity with the Rust production server: the browser
                    # capability check reads this list before showing buttons.
                    "features": [
                        "health", "kurals", "search", "chapters", "values",
                        "facts", "wellbeing", "chat", "chat_stream",
                        "voice_agent", "voice_tts", "voice_transcribe",
                        "local_chat",
                    ]
                    + (["groq_chat"] if os.environ.get("GROQ_API_KEY") else []),
                    "groq_configured": bool(os.environ.get("GROQ_API_KEY")),
                    "server_tts_available": True,
                },
            )
            return

        if path == "/api/chapters":
            self._send_json(
                HTTPStatus.OK,
                {
                    "count": len(DATASET["chapters"]),
                    "books": DATASET["books"],
                    "chapters": DATASET["chapters"],
                },
            )
            return

        if path == "/api/values":
            self._send_json(
                HTTPStatus.OK,
                {
                    "metadata": DATASET["metadata"],
                    "books": DATASET["books"],
                    "iyals": DATASET["iyals"],
                },
            )
            return

        if path == "/api/kurals/random":
            self._send_json(HTTPStatus.OK, random.choice(DATASET["kurals"]))
            return

        if path == "/api/kurals":
            raw_ch = (qs.get("chapter") or [""])[0].strip()
            if raw_ch:
                try:
                    ch_no = int(raw_ch)
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Parameter 'chapter' must be an integer between 1 and 133."})
                    return
                if not (1 <= ch_no <= 133):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Parameter 'chapter' must be between 1 and 133."})
                    return
                filtered = [k for k in DATASET["kurals"] if k["chapter_number"] == ch_no]
                self._send_json(HTTPStatus.OK, {"count": len(filtered), "chapter": ch_no, "kurals": filtered})
                return
            self._send_json(HTTPStatus.OK, {"count": len(DATASET["kurals"]), "chapter": None, "kurals": DATASET["kurals"]})
            return

        m = re.fullmatch(r"/api/kurals/([^/]+)", path)
        if m:
            raw_id = m.group(1).strip()
            try:
                kural_id = int(raw_id)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Kural ID must be a positive integer."})
                return
            kural = DATASET["_by_id"].get(kural_id)
            if not kural:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Kural {kural_id} was not found."})
                return
            self._send_json(HTTPStatus.OK, kural)
            return

        if path == "/api/search":
            trimmed = (qs.get("q") or [""])[0].strip()
            if len(trimmed) > MAX_SEARCH_QUERY_CHARS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Search query exceeds maximum length of {MAX_SEARCH_QUERY_CHARS} characters."},
                )
                return
            if not trimmed:
                self._send_json(HTTPStatus.OK, {"query": "", "count": 0, "results": []})
                return
            try:
                raw_limit = int((qs.get("limit") or [str(DEFAULT_SEARCH_LIMIT)])[0])
            except ValueError:
                raw_limit = DEFAULT_SEARCH_LIMIT
            limit = max(1, min(raw_limit, MAX_SEARCH_LIMIT))
            q_lower = trimmed.lower()

            results = []
            for k in DATASET["kurals"]:
                if (
                    q_lower in k["english_text"].lower()
                    or q_lower in k["chapter_name"].lower()
                    or q_lower in k["iyal_name"].lower()
                    or trimmed in k["tamil_text"]
                    or trimmed in k["chapter_name_ta"]
                ):
                    results.append(k)
                    if len(results) >= limit:
                        break
            self._send_json(HTTPStatus.OK, {"query": trimmed, "count": len(results), "results": results})
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
            return

        self._send_static(path)


def warm_tts_voice() -> None:
    """Load the Piper Tamil female voice in the background so the first reply is not delayed."""
    try:
        from crewai_app import tts as female_tts

        onnx_path, config_path = female_tts.piper_voice_paths()
        if not (onnx_path.is_file() and config_path.is_file()):
            return
        info = female_tts.warm_voice()
        if info.get("engine"):
            print(f"Tamil female voice ready ({info['engine']}) in {info['seconds']}s")
        else:
            print(f"Tamil voice warm-up skipped: {info.get('errors')}")
    except Exception as exc:  # never block the preview server on optional TTS
        print(f"Tamil voice warm-up skipped: {exc}")


def main() -> None:
    port = int(os.environ.get("PORT", "3000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), ThirukkuralPreviewHandler)
    print(f"Loaded {len(DATASET['kurals'])} kurals from {DATA_PATH}")
    print(f"Thirukkural preview server listening on http://localhost:{port}")
    threading.Thread(target=warm_tts_voice, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
