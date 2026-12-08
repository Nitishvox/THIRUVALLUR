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
from crewai_app.tools import ThirukkuralKnowledgeBase, build_local_wellbeing_response, format_kural
from crewai_app.voice_agent import (
    play_audio,
    run_voice_crew,
    run_wellbeing_voice_agent,
    synthesize_speech,
)


def main() -> int:
    load_dotenv(ROOT / "crewai_app" / ".env")
    parser = argparse.ArgumentParser(description="Thirukkural CrewAI & AI4Bharat Tamil Voice Agent")
    parser.add_argument(
        "question",
        nargs="?",
        default="How should a leader speak kindly and control anger?",
        help="Question for the Thirukkural CrewAI or Well-being agents",
    )
    parser.add_argument("--lookup", type=str, default=None, help="Run grounded local dataset search without calling an LLM")
    parser.add_argument("--values", action="store_true", help="Print the extracted structural values from data/kurals.json")
    parser.add_argument("--book", type=str, default=None, help="Optional book filter for --lookup (Virtue, Wealth, Love)")

    # Free & open-source Well-being Voice Agent flags (AI4Bharat IndicConformer + local corpus)
    parser.add_argument("--wellbeing", action="store_true", help="Run zero-API-cost Tamil+English Well-being guide")
    parser.add_argument("--theme", type=str, default=None, help="Well-being theme: calm, anger, health, gratitude, connection")
    parser.add_argument("--asr-engine", choices=["indicconformer", "groq"], default="indicconformer", help="ASR backend (default: indicconformer)")
    parser.add_argument("--tts-engine", choices=["indic-parler", "groq"], default="indic-parler", help="TTS backend (default: indic-parler)")

    # Voice agent flags
    parser.add_argument("--voice", action="store_true", help="Enable voice output for the response")
    parser.add_argument("--mic", action="store_true", help="Record question from microphone and transcribe")
    parser.add_argument("--seconds", type=int, default=6, help="Microphone recording duration in seconds (default: 6)")
    parser.add_argument("--audio-in", type=Path, default=None, help="Audio file (.wav) to transcribe as the question")
    parser.add_argument("--audio-out", type=Path, default=Path("crewai_app/output_response.wav"), help="Output WAV path for TTS")
    parser.add_argument("--lang", type=str, default="ta", help="Language hint (default: ta for Tamil)")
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

    if args.wellbeing:
        res = run_wellbeing_voice_agent(
            audio_in=args.audio_in,
            use_mic=args.mic,
            mic_seconds=args.seconds,
            text_query=args.question,
            theme=args.theme,
            audio_out=args.audio_out,
            asr_engine=args.asr_engine,
            tts_engine=args.tts_engine,
            speak=args.voice,
            play=not args.no_play,
        )
        print(f"\n=== {res['title_ta']} · {res['title_en']} ===\n")
        print(res["reply"])
        print(f"\n[Tamil Voice Script]: {res['tamil_speech']}")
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
