"""Free, open-source Tamil **female** text-to-speech for the voice agent.

Voice policy: Tamil female only. Two free engines are supported.

1. Piper TTS (fast, CPU-only, no PyTorch):
   Voice `ta_IN-HemaLatha-medium` by Jeyaram-K (Apache-2.0), a female Tamil
   voice, 22.05 kHz. This replaced the earlier Rasa voice
   (`ta_IN-rasa_female-medium`, tinisoft, CC BY 4.0); the old files stay in
   `crewai_app/models/piper/` and can be re-selected with
   `PIPER_TAMIL_VOICE=ta_IN-rasa_female-medium` (with its repo in
   `PIPER_VOICE_REPO`). Install the engine with `pip install piper-tts`.
   The voice files download automatically on first use to
   `crewai_app/models/piper/` (about 60 MB).

2. AI4Bharat Indic Parler-TTS (expressive, Apache-2.0, needs PyTorch):
   Model `ai4bharat/indic-parler-tts`. Tamil female speaker is **Jaya**.
   Speaker identity, emotion, and pace are controlled by a text caption, so
   no reference audio is needed. Install with:
     pip install torch transformers parler-tts @ git+https://github.com/huggingface/parler-tts.git

Engine order comes from the `TTS_ENGINE` env var: `auto` (default: Piper,
then Parler), `piper`, or `parler`. If no engine is available the web UI
falls back to the browser's own female Tamil voice.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import threading
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any

DEFAULT_INDIC_PARLER_TTS_MODEL = os.environ.get(
    "INDIC_PARLER_TTS_MODEL", "ai4bharat/indic-parler-tts"
)
TAMIL_FEMALE_SPEAKER = "Jaya"
TAMIL_FEMALE_CAPTION = (
    "Jaya speaks in a warm, calm, and clear Tamil voice at a steady, gentle pace. "
    "Her tone is kind and reassuring. The recording is very high quality with no "
    "background noise."
)
# Parler is trained on Indian languages plus English, so one caption covers both
# scripts. Using this when the text contains English keeps a single, consistent
# voice instead of switching to a second engine mid-reply.
TAMIL_FEMALE_BILINGUAL_CAPTION = (
    "Jaya speaks in a warm, calm, and clear voice at a steady, gentle pace. "
    "She reads Tamil and English naturally in the same tone, switching smoothly "
    "between the two languages inside a sentence. Her tone is kind and reassuring. "
    "The recording is very high quality with no background noise."
)

PIPER_TAMIL_FEMALE_VOICE = os.environ.get(
    "PIPER_TAMIL_VOICE", "ta_IN-HemaLatha-medium"
)
# HemaLatha lives in a subfolder of its repo; Rasa files sit at the repo root.
# PIPER_VOICE_PATH defaults from the voice name, so switching voices works.
PIPER_VOICE_REPO = os.environ.get(
    "PIPER_VOICE_REPO", "Jeyaram-K/piper-tamil-voices"
)
PIPER_VOICE_PATH = os.environ.get(
    "PIPER_VOICE_PATH", f"{PIPER_TAMIL_FEMALE_VOICE}/{PIPER_TAMIL_FEMALE_VOICE}"
)
_MODELS_DIR = Path(__file__).resolve().parent / "models" / "piper"
PIPER_VOICE_DIR = Path(os.environ.get("PIPER_VOICE_DIR", _MODELS_DIR))

_PIPER_VOICE_CACHE: Any = None
_PIPER_LOCK = threading.Lock()
_PARLER_CACHE: dict[str, tuple[Any, Any, Any, str]] = {}
_PARLER_LOCK = threading.Lock()


def clean_text_for_tts(text: str, max_chars: int = 900) -> str:
    """Normalize text into natural spoken sentences (no markdown or emoji)."""
    cleaned = re.sub(r"```[\s\S]*?```", " ", str(text or ""))
    cleaned = re.sub(r"[#*_`>|]", " ", cleaned)
    cleaned = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", " ", cleaned)
    cleaned = cleaned.replace("—", ", ").replace("–", ", ").replace("&", " ")
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"([.!?])\1+", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:") + "."
    return cleaned


def tamil_voice_text(text: str) -> str:
    """Prepare text for the Tamil-only Piper voice.

    Piper's Tamil model has Tamil phonemes only, so any Latin word or bare digit
    is read as noise. Numbers 0-9999 are spelled out in Tamil and stray Latin
    letters are stripped so English words never garble the Tamil voice.
    """
    from crewai_app.tools import tamil_number_words

    cleaned = clean_text_for_tts(text)
    if not re.search(r"[\u0B80-\u0BFF]", cleaned):
        return cleaned

    cleaned = re.sub(r"[A-Za-z]+\.?\s*#?\d*", " ", cleaned)

    def _spell(match: re.Match[str]) -> str:
        words = tamil_number_words(int(match.group(0)))
        return f" {words} " if words else " "

    cleaned = re.sub(r"\d+", _spell, cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", cleaned)
    return re.sub(r"^[\s,.;:!?]+", "", re.sub(r"\s+", " ", cleaned)).strip(" ,;:")


def split_bilingual_segments(text: str, primary_lang: str = "ta-IN") -> list[dict[str, str]]:
    """Split mixed Tamil + English text into clean per-language speech segments.

    Each segment gets `{"lang": "ta-IN" | "en-IN", "text": "..."}` so Tamil
    TTS never struggles to pronounce English words, and English TTS never
    garbles Tamil couplets.
    """
    from crewai_app.tools import tamil_number_words

    cleaned = clean_text_for_tts(text, max_chars=1800)
    if not cleaned:
        return []

    has_ta = bool(re.search(r"[\u0B80-\u0BFF]", cleaned))
    has_en = bool(re.search(r"[A-Za-z]", cleaned))
    if has_ta and not has_en:
        def _spell_all(m: re.Match[str]) -> str:
            w = tamil_number_words(int(m.group(0)))
            return w or m.group(0)
        ta_only = re.sub(r"\d+", _spell_all, cleaned)
        return [{"lang": "ta-IN", "text": re.sub(r"\s+", " ", ta_only).strip()}]
    if has_en and not has_ta:
        return [{"lang": "en-IN", "text": cleaned}]

    # Tokenize into runs of Tamil script, English/Latin words, digits, or punctuation/spaces
    token_re = re.compile(r"[\u0B80-\u0BFF][\u0B80-\u0BFF\u200C\u200D]*|[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\w\s]+|\s+")
    segments: list[dict[str, str]] = []
    default_lang = "en-IN" if str(primary_lang).lower().startswith("en") else "ta-IN"

    cur_lang: str | None = None
    cur_parts: list[str] = []

    def _flush() -> None:
        nonlocal cur_lang, cur_parts
        if cur_lang and cur_parts:
            txt = "".join(cur_parts).strip()
            txt = re.sub(r"\s+", " ", txt)
            txt = re.sub(r"^[,;:\-–—\s]+", "", txt).strip()
            if txt and re.search(r"[\u0B80-\u0BFFA-Za-z0-9]", txt):
                if cur_lang == "ta-IN":
                    txt = re.sub(
                        r"\d+",
                        lambda m: tamil_number_words(int(m.group(0))) or m.group(0),
                        txt,
                    )
                segments.append({"lang": cur_lang, "text": txt})
        cur_lang = None
        cur_parts = []

    for tok in token_re.findall(cleaned):
        if re.match(r"^[\u0B80-\u0BFF]", tok):
            tok_lang = "ta-IN"
        elif re.match(r"^[A-Za-z]", tok):
            tok_lang = "en-IN"
        elif tok.isdigit():
            tok_lang = cur_lang or default_lang
        else:
            # Punctuation / whitespace attaches to the active segment
            if cur_parts:
                cur_parts.append(tok)
            continue

        if cur_lang is None:
            cur_lang = tok_lang
            cur_parts.append(tok)
        elif tok_lang == cur_lang:
            cur_parts.append(tok)
        else:
            _flush()
            cur_lang = tok_lang
            cur_parts.append(tok)

    _flush()
    return segments


def _piper_synthesis_config() -> Any:
    """Gentle pacing and a short pause between sentences for a calmer voice."""
    try:
        try:
            from piper import SynthesisConfig  # piper-tts >= 1.9
        except ImportError:
            from piper_tts import SynthesisConfig
        return SynthesisConfig(
            length_scale=float(os.environ.get("PIPER_LENGTH_SCALE", "1.05")),
            noise_scale=0.667,
            noise_w_scale=0.8,
            normalize_audio=True,
            sentence_silence=float(os.environ.get("PIPER_SENTENCE_SILENCE", "0.25")),
        )
    except Exception:
        return None


def _module_available(*names: str) -> bool:
    return any(importlib.util.find_spec(name) is not None for name in names)


def piper_voice_paths() -> tuple[Path, Path]:
    """Return (onnx model, onnx config) paths for the Tamil female voice."""
    base = PIPER_VOICE_DIR / PIPER_TAMIL_FEMALE_VOICE
    return base.with_suffix(".onnx"), Path(str(base) + ".onnx.json")


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "thirukkural-tts/1.0"})
    with urllib.request.urlopen(request, timeout=180) as response, open(tmp, "wb") as fh:
        shutil.copyfileobj(response, fh)
    tmp.replace(dest)


def ensure_piper_voice(download: bool = True) -> Path:
    """Return the Piper Tamil female ONNX path, downloading it once if needed."""
    onnx_path, config_path = piper_voice_paths()
    if onnx_path.is_file() and config_path.is_file():
        return onnx_path

    if not download:
        raise RuntimeError(
            f"Piper Tamil female voice is not downloaded yet. Expected: {onnx_path}"
        )

    base_url = f"https://huggingface.co/{PIPER_VOICE_REPO}/resolve/main/{PIPER_VOICE_PATH}"
    _download(base_url + ".onnx", onnx_path)
    _download(base_url + ".onnx.json", config_path)
    return onnx_path


def _load_piper_voice() -> Any:
    global _PIPER_VOICE_CACHE
    if _PIPER_VOICE_CACHE is not None:
        return _PIPER_VOICE_CACHE

    with _PIPER_LOCK:
        if _PIPER_VOICE_CACHE is not None:
            return _PIPER_VOICE_CACHE

        try:
            from piper_tts import PiperVoice  # piper-tts >= 1.9 package name
        except ImportError:
            try:
                from piper import PiperVoice  # older piper-tts layout
            except ImportError as exc:
                raise RuntimeError(
                    "Piper TTS is not installed. Run `pip install piper-tts`."
                ) from exc

        onnx_path = ensure_piper_voice()
        _PIPER_VOICE_CACHE = PiperVoice.load(str(onnx_path))
        return _PIPER_VOICE_CACHE


def synthesize_with_piper(text: str, output_path: Path) -> dict[str, Any]:
    """Synthesize Tamil speech with the Piper female voice (HemaLatha corpus)."""
    spoken = tamil_voice_text(text)
    if not spoken:
        raise ValueError("Cannot synthesize empty text.")

    voice = _load_piper_voice()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    syn_config = _piper_synthesis_config()
    with wave.open(str(output_path), "wb") as wav_file:
        if hasattr(voice, "synthesize_wav"):
            if syn_config is not None:
                voice.synthesize_wav(spoken, wav_file, syn_config=syn_config)
            else:
                voice.synthesize_wav(spoken, wav_file)
        else:  # piper-tts 1.2 API
            voice.synthesize(spoken, wav_file)

    return {
        "engine": f"piper:{PIPER_TAMIL_FEMALE_VOICE}",
        "voice": f"Tamil female · {PIPER_TAMIL_FEMALE_VOICE}",
        "speaker": "female",
        "language": "ta",
        "path": str(output_path),
    }


def _load_indic_parler(model_id: str) -> tuple[Any, Any, Any, str]:
    if model_id in _PARLER_CACHE:
        return _PARLER_CACHE[model_id]

    try:
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise RuntimeError(
            "Indic Parler-TTS is not installed. Run `pip install torch transformers "
            "parler-tts @ git+https://github.com/huggingface/parler-tts.git`."
        ) from exc

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ParlerTTSForConditionalGeneration.from_pretrained(model_id).to(device)
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    description_tokenizer = AutoTokenizer.from_pretrained(
        model.config.text_encoder._name_or_path
    )
    _PARLER_CACHE[model_id] = (model, tokenizer, description_tokenizer, device)
    return _PARLER_CACHE[model_id]


def synthesize_with_indic_parler(
    text: str,
    output_path: Path,
    description: str | None = None,
    model_id: str | None = None,
) -> dict[str, Any]:
    """Synthesize expressive Tamil speech with AI4Bharat Indic Parler-TTS (Jaya)."""
    spoken = clean_text_for_tts(text)
    if not spoken:
        raise ValueError("Cannot synthesize empty text.")

    import numpy as np
    import torch

    target_model = model_id or DEFAULT_INDIC_PARLER_TTS_MODEL
    # Parler handles code-switching, so pick the caption that matches the script mix.
    mixed = bool(re.search(r"[A-Za-z]", spoken)) and bool(
        re.search(r"[\u0B80-\u0BFF]", spoken)
    )
    caption = description or (
        TAMIL_FEMALE_BILINGUAL_CAPTION if mixed else TAMIL_FEMALE_CAPTION
    )
    model, tokenizer, description_tokenizer, device = _load_indic_parler(target_model)

    description_ids = description_tokenizer(caption, return_tensors="pt").input_ids.to(device)
    prompt_ids = tokenizer(spoken, return_tensors="pt").input_ids.to(device)

    with torch.no_grad():
        generation = model.generate(
            input_ids=description_ids, prompt_input_ids=prompt_ids
        )

    audio = generation.cpu().numpy().squeeze().astype(np.float32)
    pcm16 = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)
    sample_rate = int(getattr(model.config, "sampling_rate", 24000))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm16.tobytes())

    return {
        "engine": f"indic-parler:{target_model}",
        "voice": f"Tamil female · {TAMIL_FEMALE_SPEAKER}",
        "speaker": "female",
        "language": "ta",
        "path": str(output_path),
        "sample_rate": sample_rate,
    }


def _engine_order(engine: str | None) -> list[str]:
    choice = (engine or os.environ.get("TTS_ENGINE") or "auto").strip().lower()
    if choice in ("piper", "parler", "indic-parler", "indic_parler"):
        return ["parler" if choice.startswith("indic") or choice == "parler" else "piper"]
    return ["piper", "parler"]


def synthesize_tamil_female(
    text: str,
    output_path: Path,
    engine: str | None = None,
) -> dict[str, Any]:
    """Synthesize Tamil speech with a female voice. Piper first, then Parler."""
    errors: list[str] = []
    for name in _engine_order(engine):
        try:
            if name == "piper":
                return synthesize_with_piper(text, output_path)
            return synthesize_with_indic_parler(text, output_path)
        except Exception as exc:  # try the next free engine
            errors.append(f"{name}: {exc}")

    raise RuntimeError(
        "No Tamil female TTS engine is available. Install one with "
        "`pip install piper-tts` (fast, CPU) or `pip install torch transformers` plus "
        "`pip install git+https://github.com/huggingface/parler-tts.git`. Details: "
        + " | ".join(errors)
    )


def warm_voice() -> dict[str, Any]:
    """Load the fastest available female Tamil voice so the first reply is not delayed."""
    started = time.time()
    errors: list[str] = []
    for name in _engine_order(None):
        try:
            if name == "piper":
                _load_piper_voice()
            else:
                _load_indic_parler(DEFAULT_INDIC_PARLER_TTS_MODEL)
            return {"engine": name, "seconds": round(time.time() - started, 1)}
        except Exception as exc:  # try the next engine, report if all fail
            errors.append(f"{name}: {exc}")
    return {"engine": None, "errors": errors}


def tts_engine_status() -> dict[str, Any]:
    """Report which free Tamil female voices are ready, without loading models."""
    onnx_path, config_path = piper_voice_paths()
    piper_installed = _module_available("piper", "piper_tts")
    parler_installed = _module_available("parler_tts") and _module_available("torch")
    return {
        "female_only": True,
        "language": "ta",
        "engine_order": _engine_order(None),
        "piper": {
            "installed": piper_installed,
            "voice": PIPER_TAMIL_FEMALE_VOICE,
            "source": "Jeyaram-K/piper-tamil-voices (Apache-2.0)" if "HemaLatha" in PIPER_TAMIL_FEMALE_VOICE else "Custom voice (PIPER_VOICE_REPO)",
            "model_downloaded": onnx_path.is_file() and config_path.is_file(),
        },
        "indic_parler": {
            "installed": parler_installed,
            "model": DEFAULT_INDIC_PARLER_TTS_MODEL,
            "voice": TAMIL_FEMALE_SPEAKER,
            "license": "Apache-2.0",
            "bilingual": True,
            "caption": "One female voice reads Tamil and English together",
        },
        "browser_fallback": "Female ta-IN browser voice",
    }
