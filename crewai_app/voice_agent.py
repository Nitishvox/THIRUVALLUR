"""Open-source Tamil + English Voice Agent layer for Thirukkural Well-being.

Free & Open-Source Primary Stack (AI4Bharat, MIT License):
  1. Speech-to-Text (ASR): AI4Bharat IndicConformer
     - Multilingual Transformers: `ai4bharat/indic-conformer-600m-multilingual` (lang="ta", CTC/RNNT)
     - Monolingual NeMo Tamil:    `ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large`
     - Optional Free HF Router:   Hugging Face Inference API (`HF_TOKEN`)
  2. Well-being Reasoning: Local grounded `ThirukkuralKnowledgeBase` (zero API cost)
     or optional CrewAI + Groq / Ollama LLM
  3. Text-to-Speech (TTS): AI4Bharat `indic-parler-tts` (`ai4bharat/indic-parler-tts`)
     with browser Web Speech (`ta-IN`) fallback in the web UI.

Also retains Groq Whisper (`whisper-large-v3-turbo`) and Orpheus TTS compatibility.
"""

from __future__ import annotations

import os
import re
import sys
import wave
from pathlib import Path
from typing import Any

from crewai_app.crew import build_thirukkural_crew
from crewai_app.tools import ThirukkuralKnowledgeBase, build_local_wellbeing_response

DEFAULT_INDIC_CONFORMER_MODEL = "ai4bharat/indic-conformer-600m-multilingual"
DEFAULT_INDIC_CONFORMER_NEMO_TA = "ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large"
DEFAULT_INDIC_PARLER_TTS_MODEL = "ai4bharat/indic-parler-tts"
DEFAULT_INDIC_PARLER_DESC = (
    "A warm, calm female Tamil speaker delivering clear, gentle speech at a steady, soothing pace."
)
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


def _read_wav_pcm_float(audio_path: Path) -> tuple[Any, int]:
    """Load a mono/stereo PCM WAV using stdlib wave + numpy and resample to 16 kHz mono."""
    import numpy as np

    with wave.open(str(audio_path), "rb") as wf:
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw_frames = wf.readframes(wf.getnframes())

    if sample_width == 2:
        samples = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sample_width == 1:
        samples = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sample_width} bytes")

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    if sample_rate != 16000 and len(samples) > 0:
        duration = len(samples) / float(sample_rate)
        target_len = max(1, int(round(duration * 16000)))
        old_idx = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
        new_idx = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        samples = np.interp(new_idx, old_idx, samples).astype(np.float32)
        sample_rate = 16000

    return samples, sample_rate


def transcribe_with_indicconformer(
    audio_path: Path,
    language: str = "ta",
    decoder: str = "rnnt",
    model_id: str | None = None,
    hf_token: str | None = None,
) -> dict[str, Any]:
    """Transcribe Tamil (or Indic) audio using AI4Bharat IndicConformer (MIT open-source).

    Execution priority (100% free & open-source):
      1. Local `transformers` (`ai4bharat/indic-conformer-600m-multilingual`, trust_remote_code=True)
      2. Local AI4Bharat `nemo_asr` (`ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large`)
      3. Optional Hugging Face Inference Router HTTP call (`HF_TOKEN` env var)
    """
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio input file not found: {audio_path}")

    target_model = model_id or os.environ.get("INDIC_CONFORMER_MODEL", DEFAULT_INDIC_CONFORMER_MODEL)
    decode_mode = decoder if decoder in ("ctc", "rnnt") else "rnnt"

    # 1. Try Hugging Face Transformers multilingual IndicConformer (600M, 22 Indic languages)
    try:
        import torch
        from transformers import AutoModel

        waveform_np, sr = _read_wav_pcm_float(audio_path)
        wav_tensor = torch.from_numpy(waveform_np).unsqueeze(0)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = AutoModel.from_pretrained(target_model, trust_remote_code=True).to(device)
        model.eval()
        with torch.no_grad():
            text = model(wav_tensor.to(device), language, decode_mode)
        if isinstance(text, (list, tuple)):
            text = text[0] if text else ""
        return {
            "text": str(text).strip(),
            "engine": "ai4bharat-indicconformer-transformers",
            "model": target_model,
            "decoder": decode_mode,
            "language": language,
            "sample_rate": sr,
        }
    except ImportError:
        pass

    # 2. Try AI4Bharat NeMo monolingual Tamil Conformer-Large (120M hybrid CTC-RNNT)
    try:
        import nemo.collections.asr as nemo_asr

        nemo_id = os.environ.get("INDIC_CONFORMER_NEMO_MODEL", DEFAULT_INDIC_CONFORMER_NEMO_TA)
        asr_model = nemo_asr.models.ASRModel.from_pretrained(nemo_id)
        asr_model.eval()
        transcriptions = asr_model.transcribe([str(audio_path)])
        text = transcriptions[0] if transcriptions else ""
        return {
            "text": str(text).strip(),
            "engine": "ai4bharat-indicconformer-nemo",
            "model": nemo_id,
            "decoder": decode_mode,
            "language": language,
            "sample_rate": 16000,
        }
    except ImportError:
        pass

    # 3. Try free Hugging Face Inference API if HF_TOKEN is configured
    token = hf_token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACEHUB_API_TOKEN")
    if token:
        import requests

        endpoint = os.environ.get(
            "INDIC_CONFORMER_API_URL",
            f"https://router.huggingface.co/hf-inference/models/{DEFAULT_INDIC_CONFORMER_NEMO_TA}",
        )
        resp = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "audio/wav"},
            data=audio_path.read_bytes(),
            timeout=45,
        )
        if resp.status_code == 200:
            payload = resp.json()
            text = payload.get("text", "") if isinstance(payload, dict) else str(payload)
            return {
                "text": text.strip(),
                "engine": "ai4bharat-indicconformer-hf-inference",
                "model": DEFAULT_INDIC_CONFORMER_NEMO_TA,
                "decoder": decode_mode,
                "language": language,
                "sample_rate": 16000,
            }
        raise RuntimeError(f"Hugging Face IndicConformer inference returned {resp.status_code}: {resp.text[:200]}")

    raise RuntimeError(
        "IndicConformer ASR requires either local `torch` + `transformers` "
        "(model `ai4bharat/indic-conformer-600m-multilingual`), AI4Bharat `nemo_asr` "
        "(`ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large`), or `HF_TOKEN` for Hugging Face Inference."
    )


def synthesize_with_indic_parler(
    text: str,
    output_path: Path,
    description: str = DEFAULT_INDIC_PARLER_DESC,
    model_id: str | None = None,
) -> Path:
    """Generate open-source Tamil/English WAV speech via AI4Bharat `indic-parler-tts`."""
    spoken_text = clean_text_for_tts(text, max_chars=900)
    if not spoken_text:
        raise ValueError("Cannot synthesize empty text.")

    try:
        import numpy as np
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from scipy.io import wavfile
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise RuntimeError(
            "AI4Bharat Indic Parler-TTS requires `torch`, `transformers`, `scipy`, and `parler-tts` "
            "(pip install git+https://github.com/huggingface/parler-tts.git)."
        ) from exc

    target_model = model_id or os.environ.get("INDIC_PARLER_TTS_MODEL", DEFAULT_INDIC_PARLER_TTS_MODEL)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ParlerTTSForConditionalGeneration.from_pretrained(target_model).to(device)
    tokenizer = AutoTokenizer.from_pretrained(target_model)

    input_ids = tokenizer(description, return_tensors="pt").input_ids.to(device)
    prompt_input_ids = tokenizer(spoken_text, return_tensors="pt").input_ids.to(device)

    with torch.no_grad():
        generation = model.generate(input_ids=input_ids, prompt_input_ids=prompt_input_ids)

    audio_arr = generation.cpu().numpy().squeeze()
    pcm16 = (np.clip(audio_arr, -1.0, 1.0) * 32767.0).astype(np.int16)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(output_path), model.config.sampling_rate, pcm16)
    return output_path


def run_wellbeing_voice_agent(
    audio_in: Path | None = None,
    use_mic: bool = False,
    mic_seconds: int = 6,
    text_query: str | None = None,
    theme: str | None = None,
    audio_out: Path = Path("crewai_app/wellbeing_response.wav"),
    asr_engine: str = "indicconformer",
    tts_engine: str = "indic-parler",
    speak: bool = False,
    play: bool = False,
) -> dict[str, Any]:
    """End-to-end free & open-source Tamil Well-being Voice Agent.

    Pipeline: Tamil Voice/Text -> AI4Bharat IndicConformer ASR -> Local Grounded
    Thirukkural Well-being Guide (data/kurals.json) -> AI4Bharat Indic Parler-TTS.
    """
    asr_meta: dict[str, Any] = {"engine": "text", "language": "ta"}
    if use_mic:
        mic_file = Path("crewai_app/mic_wellbeing.wav")
        record_microphone(mic_file, seconds=mic_seconds)
        audio_in = mic_file

    if audio_in is not None:
        if asr_engine == "groq":
            transcript = transcribe_audio(audio_in, language="ta")
            asr_meta = {"engine": "groq-whisper", "language": "ta"}
        else:
            asr_meta = transcribe_with_indicconformer(audio_in, language="ta")
            transcript = asr_meta["text"]
    elif text_query:
        transcript = text_query.strip()
    else:
        transcript = ""

    kb = ThirukkuralKnowledgeBase()
    guidance = build_local_wellbeing_response(kb, transcript, theme_key=theme)

    out_file_str = ""
    if speak:
        if tts_engine == "groq":
            synthesize_speech(guidance["reply"], audio_out)
        else:
            synthesize_with_indic_parler(guidance["tamil_speech"], audio_out)
        out_file_str = str(audio_out)
        if play:
            play_audio(audio_out)

    return {
        "transcript": transcript,
        "asr": asr_meta,
        "audio_out": out_file_str,
        **guidance,
    }
