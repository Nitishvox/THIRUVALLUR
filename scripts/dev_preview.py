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

from crewai_app.tools import ThirukkuralKnowledgeBase, WELLBEING_THEMES, build_local_wellbeing_response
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
DEFAULT_CHAT_MODEL = "openai/gpt-oss-20b"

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
            "tts_model": "ai4bharat/indic-parler-tts + Browser ta-IN SpeechSynthesis",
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


def select_relevant_kurals(message: str, limit: int = 3) -> list[dict[str, Any]]:
    """Find genuinely relevant Kurals; return [] for casual greetings/small talk."""
    if is_casual_message(message):
        return []

    explicit_ids: list[int] = []
    for match in re.finditer(r"(?:\bkural\s*#?|\bnumber\s+|#)(\d{1,4})\b", message, re.IGNORECASE):
        kid = int(match.group(1))
        if 1 <= kid <= 1330 and kid not in explicit_ids:
            explicit_ids.append(kid)
    if not explicit_ids and message.strip().isdigit():
        kid = int(message.strip())
        if 1 <= kid <= 1330:
            explicit_ids.append(kid)

    selected: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for kid in explicit_ids[:limit]:
        k = DATASET["_by_id"].get(kid)
        if k and kid not in seen_ids:
            selected.append(k)
            seen_ids.add(kid)

    if len(selected) >= limit:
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
                if _word_hit(tok, ch_text):
                    score += 4
                if _word_hit(tok, en_text):
                    score += 3
                if _word_hit(tok, ta_text):
                    score += 5
            if score > 0:
                scored.append((score, k))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    for _, k in scored:
        selected.append(k)
        seen_ids.add(k["id"])
        if len(selected) >= limit:
            break

    return selected[:limit]


def build_system_prompt(kurals: list[dict[str, Any]]) -> str:
    """Optimized, concise system prompt tailored to whether Kurals were matched."""
    if not kurals:
        return (
            "You are Thirukkural AI, a warm, concise assistant for the Thirukkural "
            "(1,330 classical Tamil couplets across Virtue, Wealth, and Love).\n\n"
            "Instructions:\n"
            "- The user sent a greeting, acknowledgement, or general chat message, so respond "
            "naturally and briefly in 1-3 friendly sentences.\n"
            "- Do NOT quote or invent random Kural numbers or couplets for a simple greeting.\n"
            "- Invite them to ask about a topic (e.g., anger, leadership, friendship, gratitude) "
            "or a specific Kural number (1-1330)."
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
        "1. Rely ONLY on the verified Kurals provided below—never invent Kural IDs or Tamil text.\n"
        "2. The UI already renders the full Kural cards right above your answer, so do NOT repeat "
        "raw couplet blocks; instead provide:\n"
        "   - A direct, empathetic 1-2 sentence answer.\n"
        "   - Concise bullet points explaining how each cited Kural (#ID) applies.\n"
        "   - One clear practical takeaway.\n"
        "3. Keep formatting clean (short paragraphs and simple bullets, no markdown tables).\n\n"
        "Verified Kurals:\n" + "\n\n---\n\n".join(context_blocks)
    )


def generate_local_chat_reply(message: str, kurals: list[dict[str, Any]]) -> dict[str, Any]:
    """Zero-cost, offline grounded reply when GROQ_API_KEY is not configured."""
    if not kurals:
        return {
            "reply": (
                "Vanakkam! வணக்கம்! I am running in **100% Free Local Open-Source Mode** (no API key needed). "
                "Ask me about stress, anger, health, gratitude, friendship, or any Kural number (1–1330)."
            ),
            "kurals": [],
            "model": "local-open-corpus",
        }
    bullets = "\n".join(
        f"- **Kural #{k['id']}** (*{k['chapter_name']}* · {k['chapter_name_ta']}): {k['english_text']}"
        for k in kurals
    )
    return {
        "reply": (
            f"Here is verified Thirukkural wisdom matching your query:\n\n{bullets}\n\n"
            "Click **▶** on any artifact card above to hear the Tamil recitation."
        ),
        "kurals": kurals,
        "model": "local-open-corpus",
    }


def generate_chat_reply(message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    """Retrieve grounded Kurals (when relevant) and synthesize a reply via Groq or free local mode."""
    kurals = select_relevant_kurals(message, limit=3)
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key or Groq is None:
        return generate_local_chat_reply(message, kurals)

    model = os.environ.get("GROQ_CHAT_MODEL") or os.environ.get("MODEL", DEFAULT_CHAT_MODEL)
    if model.startswith("groq/"):
        model = model[len("groq/"):]

    system_prompt = build_system_prompt(kurals)

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for turn in history[-6:]:
        role = turn.get("role", "")
        content = str(turn.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:500]})
    messages.append({"role": "user", "content": message})

    client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=1400,
        temperature=0.4,
    )
    reply_text = (completion.choices[0].message.content or "").strip()
    if not reply_text:
        if kurals:
            reply_text = (
                f"Based on Kural #{kurals[0]['id']} ({kurals[0]['chapter_name']}): "
                f"{kurals[0]['english_text']}"
            )
        else:
            reply_text = "Vanakkam! Ask me about any life topic or Kural number (1-1330), and I will share relevant Kurals and their meaning."

    return {
        "reply": reply_text,
        "kurals": kurals,
        "model": model,
    }


def _strip_markdown_for_speech(text: str) -> str:
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"[#*_`>|]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def generate_voice_agent_reply(
    message: str,
    history: list[dict[str, str]],
    language: str = "ta",
    mode: str = "wellbeing",
) -> dict[str, Any]:
    """Live conversational Voice Agent using Groq (`openai/gpt-oss-20b`), Ollama, or free local corpus."""
    cleaned = message.strip()
    casual = is_casual_message(cleaned)

    if casual:
        kurals: list[dict[str, Any]] = []
        theme_key = "greeting"
        local_spoken = (
            "வணக்கம்! நான் திருக்குறள் நலவாழ்வு குரல் துணை. உங்கள் மனநிலை அல்லது வாழ்க்கை கேள்வியைச் சொல்லுங்கள்."
            if language == "ta"
            else "Vanakkam! I am your Thirukkural Well-being Voice Agent. Share how you are feeling or ask about any Kural."
        )
        local_reply = local_spoken
    else:
        wb = build_local_wellbeing_response(KB, cleaned)
        kurals = wb["kurals"][:2]
        theme_key = wb["theme"]
        if language == "en":
            k0 = kurals[0]
            local_spoken = (
                f"For {wb['title_en']}, Kural {k0['id']} teaches: {k0['english_text']} "
                f"{wb['practice_en']}"
            )
        else:
            local_spoken = wb["tamil_speech"]
        local_reply = wb["reply"]

    api_key = os.environ.get("GROQ_API_KEY")
    ollama_model = os.environ.get("OLLAMA_MODEL", "").strip()

    if (api_key and Groq is not None) or ollama_model:
        lang_instruction = (
            "Respond in natural, warm, spoken Tamil (தமிழ்) only, quoting one verified Tamil couplet smoothly."
            if language == "ta"
            else (
                "Respond in warm, natural spoken English (with brief Tamil Kural citation)."
                if language == "en"
                else "Respond warmly in Tamil followed by a brief English summary."
            )
        )
        context_blocks = "\n".join(
            f"Kural #{k['id']} ({k['chapter_name_ta']} / {k['chapter_name']}): "
            f"{k['tamil_line_1']} {k['tamil_line_2']} — {k['english_text']}"
            for k in kurals
        )
        system_prompt = (
            "You are Thiruvalluvar Voice Agent, a compassionate, live conversational well-being guide "
            "grounded strictly in the Thirukkural.\n"
            f"- {lang_instruction}\n"
            "- Keep your answer concise and conversational (2 to 4 short sentences) so it sounds natural when spoken aloud.\n"
            "- Do NOT use markdown bullets, asterisks, headings, or tables.\n"
            "- Never invent Kural numbers or lines outside the Verified Kurals below.\n"
            + (f"\nVerified Kurals:\n{context_blocks}" if context_blocks else "\nNo Kural needed for a greeting.")
        )
        msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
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
                completion = client.chat.completions.create(
                    model=model,
                    messages=msgs,
                    max_tokens=600,
                    temperature=0.45,
                )
                llm_text = (completion.choices[0].message.content or "").strip()
                if llm_text:
                    spoken = _strip_markdown_for_speech(llm_text)
                    return {
                        "reply": llm_text,
                        "spoken_reply": spoken,
                        "spoken_lang": "en-IN" if language == "en" else "ta-IN",
                        "kurals": kurals,
                        "theme": theme_key,
                        "model": model,
                    }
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
                        return {
                            "reply": llm_text,
                            "spoken_reply": _strip_markdown_for_speech(llm_text),
                            "spoken_lang": "en-IN" if language == "en" else "ta-IN",
                            "kurals": kurals,
                            "theme": theme_key,
                            "model": f"ollama/{ollama_model}",
                        }
            except Exception:
                pass

    return {
        "reply": local_reply,
        "spoken_reply": _strip_markdown_for_speech(local_spoken),
        "spoken_lang": "en-IN" if language == "en" else "ta-IN",
        "kurals": kurals,
        "theme": theme_key,
        "model": "local-open-corpus",
    }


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
            ctype = (self.headers.get("Content-Type") or "").lower()
            language = "ta"
            decoder = "rnnt"
            wav_bytes: bytes | None = None
            if "application/json" in ctype:
                try:
                    payload = json.loads(raw_body.decode("utf-8"))
                    b64 = str(payload.get("audio_base64", "")).strip()
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    wav_bytes = base64.b64decode(b64)
                    language = str(payload.get("language", "ta")).strip() or "ta"
                    decoder = str(payload.get("decoder", "rnnt")).strip() or "rnnt"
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


def main() -> None:
    port = int(os.environ.get("PORT", "3000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), ThirukkuralPreviewHandler)
    print(f"Loaded {len(DATASET['kurals'])} kurals from {DATA_PATH}")
    print(f"Thirukkural preview server listening on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
