"""Groq-powered Voice Agent layer for the Thirukkural CrewAI assistant.

Uses a single GROQ_API_KEY for:
  1. Speech-to-Text (STT): `whisper-large-v3-turbo`
  2. Agentic reasoning: CrewAI + `groq/llama-3.3-70b-versatile`
  3. Text-to-Speech (TTS): `canopylabs/orpheus-v1-english`
"""

from __future__ import annotations

import os
import re
import sys
import wave
from pathlib import Path
from typing import Any

from crewai_app.crew import build_thirukkural_crew

DEFAULT_STT_MODEL = "whisper-large-v3-turbo"
DEFAULT_TTS_MODEL = "canopylabs/orpheus-v1-english"
DEFAULT_TTS_VOICE = "troy"


def _get_groq_client(client: Any | None = None) -> Any:
    if client is not None:
        return client
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Add GROQ_API_KEY=your_key to crewai_app/.env or export it."
        )
    try:
        from groq import Groq
    except ImportError as exc:
        raise RuntimeError(
            "The `groq` package is not installed. Run `pip install -r crewai_app/requirements.txt`."
        ) from exc
    return Groq(api_key=api_key)


def clean_text_for_tts(text: str, max_chars: int = 1800) -> str:
    """Strip markdown syntax so TTS reads the answer naturally."""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"[#*_`>|]", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0] + "."
    return cleaned


def record_microphone(output_path: Path, seconds: int = 6, sample_rate: int = 16000) -> Path:
    """Record mono 16-bit PCM audio from the default microphone."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "Microphone recording requires `sounddevice`. Install via `pip install -r crewai_app/requirements.txt` or pass --audio-in <file>."
        ) from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Recording from microphone for {seconds} seconds... Speak now.")
    frames = sd.rec(int(seconds * sample_rate), samplerate=sample_rate, channels=1, dtype="int16")
    sd.wait()
    print("Recording complete.")

    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frames.tobytes())
    return output_path


def transcribe_audio(
    audio_path: Path,
    model: str | None = None,
    language: str | None = None,
    client: Any | None = None,
) -> str:
    """Transcribe an audio file using Groq Whisper (`whisper-large-v3-turbo`)."""
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio input file not found: {audio_path}")

    groq_client = _get_groq_client(client)
    stt_model = model or os.environ.get("GROQ_STT_MODEL", DEFAULT_STT_MODEL)

    kwargs: dict[str, Any] = {"model": stt_model}
    if language:
        kwargs["language"] = language

    with audio_path.open("rb") as audio_file:
        transcription = groq_client.audio.transcriptions.create(
            file=(audio_path.name, audio_file.read()),
            **kwargs,
        )

    text = getattr(transcription, "text", None) or str(transcription)
    return text.strip()


def synthesize_speech(
    text: str,
    output_path: Path,
    model: str | None = None,
    voice: str | None = None,
    client: Any | None = None,
) -> Path:
    """Generate a WAV speech response using Groq Orpheus TTS."""
    spoken_text = clean_text_for_tts(text)
    if not spoken_text:
        raise ValueError("Cannot synthesize empty text.")

    groq_client = _get_groq_client(client)
    tts_model = model or os.environ.get("GROQ_TTS_MODEL", DEFAULT_TTS_MODEL)
    tts_voice = voice or os.environ.get("GROQ_TTS_VOICE", DEFAULT_TTS_VOICE)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    response = groq_client.audio.speech.create(
        model=tts_model,
        voice=tts_voice,
        input=spoken_text,
        response_format="wav",
    )
    response.write_to_file(str(output_path))
    return output_path


def play_audio(audio_path: Path) -> None:
    """Play a WAV file on Windows using the built-in winsound module."""
    if sys.platform == "win32":
        import winsound

        winsound.PlaySound(str(audio_path), winsound.SND_FILENAME)
    else:
        print(f"Audio saved to {audio_path} (automatic playback is built-in on Windows only).")


def run_voice_crew(
    audio_in: Path | None = None,
    use_mic: bool = False,
    mic_seconds: int = 6,
    text_fallback: str | None = None,
    audio_out: Path = Path("crewai_app/output_response.wav"),
    language: str | None = None,
    speak: bool = True,
    play: bool = True,
) -> dict[str, str]:
    """Run the end-to-end voice pipeline: Audio/Mic -> Groq STT -> CrewAI -> Groq TTS."""
    if use_mic:
        mic_file = Path("crewai_app/mic_input.wav")
        record_microphone(mic_file, seconds=mic_seconds)
        transcript = transcribe_audio(mic_file, language=language)
    elif audio_in is not None:
        transcript = transcribe_audio(audio_in, language=language)
    elif text_fallback:
        transcript = text_fallback.strip()
    else:
        raise ValueError("Provide --mic, --audio-in <file>, or a text question.")

    print(f"\n[Voice Transcript]: {transcript}\n")

    crew = build_thirukkural_crew(transcript)
    answer_text = str(crew.kickoff())

    print("\n=== Thirukkural Voice Agent Response ===\n")
    print(answer_text)

    out_file_str = ""
    if speak:
        synthesize_speech(answer_text, audio_out)
        out_file_str = str(audio_out)
        print(f"\n[Speech Output Saved]: {audio_out}")
        if play:
            play_audio(audio_out)

    return {
        "transcript": transcript,
        "response": answer_text,
        "audio_out": out_file_str,
    }
