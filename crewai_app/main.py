#!/usr/bin/env python3
"""CLI entrypoint for the Thirukkural CrewAI text & voice agentic assistant."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from crewai_app.crew import build_thirukkural_crew
from crewai_app.tools import ThirukkuralKnowledgeBase, format_kural
from crewai_app.voice_agent import run_voice_crew, synthesize_speech, play_audio


def main() -> int:
    load_dotenv(ROOT / "crewai_app" / ".env")
    parser = argparse.ArgumentParser(description="Thirukkural CrewAI Agentic AI (Text & Groq Voice)")
    parser.add_argument(
        "question",
        nargs="?",
        default="How should a leader speak kindly and control anger?",
        help="Question for the Thirukkural CrewAI agents",
    )
    parser.add_argument("--lookup", type=str, default=None, help="Run grounded local dataset search without calling an LLM")
    parser.add_argument("--values", action="store_true", help="Print the extracted structural values from data/kurals.json")
    parser.add_argument("--book", type=str, default=None, help="Optional book filter for --lookup (Virtue, Wealth, Love)")

    # Voice agent flags (all powered by GROQ_API_KEY)
    parser.add_argument("--voice", action="store_true", help="Enable voice output (Groq Orpheus TTS) for the CrewAI response")
    parser.add_argument("--mic", action="store_true", help="Record question from microphone and transcribe via Groq Whisper")
    parser.add_argument("--seconds", type=int, default=6, help="Microphone recording duration in seconds (default: 6)")
    parser.add_argument("--audio-in", type=Path, default=None, help="Audio file (.wav/.mp3/.m4a) to transcribe as the question")
    parser.add_argument("--audio-out", type=Path, default=Path("crewai_app/output_response.wav"), help="Output WAV path for TTS")
    parser.add_argument("--lang", type=str, default=None, help="Optional Whisper language hint (e.g. en or ta)")
    parser.add_argument("--no-play", action="store_true", help="Do not auto-play synthesized WAV output")
    args = parser.parse_args()

    kb = ThirukkuralKnowledgeBase()

    if args.values:
        print(json.dumps(kb.get_values_summary(), ensure_ascii=False, indent=2))
        return 0

    if args.lookup is not None:
        matches = kb.search(args.lookup, book=args.book, limit=5)
        if not matches:
            print(f"No kurals matched '{args.lookup}'.")
            return 0
        print("\n\n---\n\n".join(format_kural(k) for k in matches))
        return 0

    if args.mic or args.audio_in is not None:
        run_voice_crew(
            audio_in=args.audio_in,
            use_mic=args.mic,
            mic_seconds=args.seconds,
            text_fallback=args.question,
            audio_out=args.audio_out,
            language=args.lang,
            speak=True,
            play=not args.no_play,
        )
        return 0

    crew = build_thirukkural_crew(args.question)
    result = str(crew.kickoff())
    print("\n=== Thirukkural CrewAI Response ===\n")
    print(result)

    if args.voice:
        synthesize_speech(result, args.audio_out)
        print(f"\n[Speech Output Saved]: {args.audio_out}")
        if not args.no_play:
            play_audio(args.audio_out)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
