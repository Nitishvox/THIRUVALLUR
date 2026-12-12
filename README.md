
<p align="center">
  <img src="assets/banner.png" alt="Thirukkural Explorer banner" width="100%">
</p>

<h1 align="center">Thirukkural Explorer</h1>

<p align="center">
  A bilingual (Tamil and English) platform for the <em>Thirukkural</em>, combining a validated data pipeline, a CrewAI agentic assistant, a Rust web API, and a responsive reader with voice support.
</p>

<p align="center">
  <img alt="Rust" src="https://img.shields.io/badge/Rust-Axum-orange">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-blue">
  <img alt="CrewAI" src="https://img.shields.io/badge/Agents-CrewAI-purple">
  <img alt="Groq" src="https://img.shields.io/badge/LLM-Groq-f55036">
  <img alt="Docker" src="https://img.shields.io/badge/Deploy-Docker-2496ED">
</p>

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Dataset](#dataset)
- [Agentic AI with CrewAI](#agentic-ai-with-crewai)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Voice Capabilities](#voice-capabilities)
- [API Reference](#api-reference)
- [Deployment](#deployment)
- [Known Limitations](#known-limitations)
- [Attribution](#attribution)
- [License](#license)

---

## Overview

The *Thirukkural* is a classical Tamil text of 1,330 couplets (*kurals*) arranged in three books: **Virtue**, **Wealth**, and **Love**. This project makes the text accessible through:

- a reproducible, validated data pipeline;
- a CrewAI-based assistant whose answers are grounded in the verified corpus;
- a Rust and Axum API that loads the corpus into memory at startup;
- a mobile-first bilingual reader with search, chapter browsing, and voice playback.

Responses from the AI components are grounded in the validated corpus, so answers reference specific kurals rather than relying on unconstrained generation.

## Key Features

| Area | Capability |
|---|---|
| **Data** | All 1,330 kurals validated and exported to CSV and JSON |
| **Agentic AI** | Two-agent CrewAI workflow with a text-and-value scholar and an ethics guide |
| **Voice** | Speech input and spoken replies, with a Tamil female voice (Piper) and an optional expressive engine (Indic Parler-TTS) |
| **Reader** | Bilingual Tamil and English interface with debounced search, chapter browser, and random kural view |
| **API** | Low-latency Rust service with grounded chat and voice endpoints |
| **Deployment** | Single Docker image without a Python runtime, ready for Render or Vercel |

---

## System Architecture

```mermaid
flowchart LR
    subgraph Data
        D1[Devashan/thirukkural dataset] --> P[scripts/build_data.py]
        P --> K[(data/kurals.json)]
    end

    subgraph Agents[CrewAI - crewai_app/]
        A1[Text & Value Scholar]
        A2[Ethics & Wisdom Guide]
    end

    subgraph Server[Rust + Axum - src/main.rs]
        API[/api/* endpoints/]
        TTS[Piper TTS]
    end

    UI[Web reader - static/] --> API
    API --> K
    API --> TTS
    K --> A1
    K --> A2
    A1 --> A2
    Mic[Voice input] --> STT[Speech-to-text]
    STT --> A1
    A2 --> Out[Answer]
    Out --> TTS
```

| Component | Location | Responsibility |
|---|---|---|
| Data pipeline | `scripts/build_data.py` | Validates kurals and produces the CSV, JSON, and summary outputs |
| Agentic AI | `crewai_app/` | Two-agent CrewAI workflow grounded in `data/kurals.json` |
| Web server | `src/main.rs` | Rust and Axum server exposing `/api/*` and serving the frontend |
| Frontend | `static/` | Vanilla HTML, CSS, and JavaScript reader with voice controls |
| Deployment | `Dockerfile`, `render.yaml`, `vercel.json` | Container build and platform configuration |

## Project Structure

```text
.
├── data/
│   ├── kurals.csv              # Validated corpus (tabular)
│   ├── kurals.json             # Validated corpus (used by API and agents)
│   └── values_summary.json     # Books, divisions, and review summary
├── scripts/
│   ├── build_data.py           # Data validation and export
│   └── dev_preview.py          # Local preview server (Python)
├── crewai_app/                 # CrewAI agents and CLI
├── src/main.rs                 # Rust and Axum web server
├── static/                     # Frontend assets
├── tests/                      # Unit tests
├── Dockerfile
├── render.yaml
├── vercel.json
└── SOURCE.md                   # Provenance and attribution
```

---

## Dataset

| Property | Value |
|---|---|
| Kurals | 1,330 (IDs `1`–`1330`) |
| Chapters | 133 (10 kurals each) |
| Virtue (அறத்துப்பால்) | Chapters 1–38 · 380 kurals |
| Wealth (பொருட்பால்) | Chapters 39–108 · 700 kurals |
| Love (காமத்துப்பால்) | Chapters 109–133 · 250 kurals |
| Divisions (*iyal*) | 10, listed in `data/values_summary.json` |

The corpus is derived from the `Devashan/thirukkural` dataset. See [SOURCE.md](SOURCE.md) for full provenance.

---

## Agentic AI with CrewAI

The assistant in `crewai_app/` is a two-agent CrewAI workflow. Both agents draw only on the validated corpus in `data/kurals.json`, which keeps responses anchored to specific verses.

| Agent | Role | Purpose |
|---|---|---|
| **Thirukkural Text & Value Scholar** | Retrieval and interpretation | Identifies the kurals relevant to a question and explains the values they express |
| **Thirukkural Ethics & Wisdom Guide** | Application | Turns the retrieved verses into practical, ethical guidance for the user's situation |

### Execution flow

1. The user's question arrives as text, microphone audio, or a WAV file.
2. Audio is transcribed with Groq Whisper speech-to-text.
3. The Text & Value Scholar retrieves relevant kurals from the corpus.
4. The Ethics & Wisdom Guide produces grounded guidance from those verses.
5. The answer is returned as text, or synthesised to speech with Groq Orpheus TTS.

### Command-line modes

| Mode | Command | Input | Output |
|---|---|---|---|
| Text | `python crewai_app/main.py "<question>"` | Text | Text |
| Spoken reply | `python crewai_app/main.py --voice "<question>"` | Text | WAV audio |
| Live microphone | `python crewai_app/main.py --mic --seconds 6` | Microphone | WAV audio |
| Audio file | `python crewai_app/main.py --audio-in question.wav --audio-out reply.wav` | WAV | WAV |
| Corpus overview | `python crewai_app/main.py --values` | None | Summary (no LLM call) |
| Grounded lookup | `python crewai_app/main.py --lookup "anger" --book "Virtue"` | Search term | Matching kurals (no LLM call) |

### Setup and configuration

```bash
pip install -r crewai_app/requirements.txt
cp crewai_app/.env.example crewai_app/.env
```

Edit `crewai_app/.env` and set the following:

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | — | Groq API key for language model, speech-to-text, and TTS calls |
| `MODEL` | `groq/openai/gpt-oss-120b` | Language model used by the agents |

### Zero-key mode

Without `GROQ_API_KEY`, the grounded local reply builder responds using the corpus alone. The agent remains available for development and offline demonstration, though responses are template-based rather than generated.

---

## Getting Started

### Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | Data pipeline, CrewAI agents, and preview server |
| Rust toolchain | Stable | `rustup` and `cargo` |
| Docker | Recent | Optional, for containerised runs |
| Groq API key | — | Optional; zero-key mode works without it |

### 1. Build and validate the data

```bash
python scripts/build_data.py
python -m unittest discover -s tests -v
```

This regenerates `data/kurals.csv`, `data/kurals.json`, and `data/values_summary.json`, and runs the test suite.

### 2. Run the agentic assistant

Follow the [setup steps](#setup-and-configuration) above, then:

```bash
python crewai_app/main.py "How should a leader speak kindly and handle anger?"
```

### 3. Run the preview server (with Live Voice Agent)

```bash
pip install piper-tts
python -m scripts.dev_preview
```

Open the **Live Voice Agent** in the browser and tap the orb to begin speaking.

### 4. Run the Rust server and web frontend

```bash
cargo test
cargo run
```

The server listens on `http://0.0.0.0:3000` by default.

### 5. Run with Docker

```bash
docker build -t thirukkural-explorer .
docker run -p 3000:80 thirukkural-explorer
```

Verify the container:

```bash
curl http://localhost:3000/api/health
curl http://localhost:3000/api/voice/tts/status
```

---

## Configuration

### Voice engine

| Variable | Default | Purpose |
|---|---|---|
| `TTS_ENGINE` | `auto` | Server voice engine: `auto`, `piper`, or `parler` |
| `PIPER_VOICE_DIR` | — | Folder for downloaded Piper voice files |
| `PIPER_TAMIL_VOICE` / `PIPER_VOICE_REPO` | `ta_IN-HemaLatha-medium` | Override the default Tamil voice |
| `PIPER_LENGTH_SCALE` | `1.05` | Speaking pace (higher is slower) |
| `PIPER_SENTENCE_SILENCE` | `0.25` | Pause between sentences, in seconds |
| `INDIC_PARLER_TTS_MODEL` | — | Override the Parler-TTS model identifier |

### Server

| Variable | Purpose |
|---|---|
| `PORT` | Listening port (default `3000` locally, `80` in the container) |
| `DATA_PATH` | Path to `kurals.json` |
| `STATIC_DIR` | Path to the frontend assets |
| `GROQ_API_KEY` | Enables Groq-backed chat and voice replies |

---

## Voice Capabilities

- **Hands-free conversation.** Tap once to start. The assistant listens, submits the question after a natural pause, responds, and resumes listening. Tap during playback to interrupt.
- **Bilingual replies.** Each answer offers an **English / தமிழ்** toggle. Tamil audio contains only Tamil; numbers are spelled out in Tamil, and the English meaning is kept on a separate track.
- **Responsive playback.** Replies are synthesised in sentence groups, with the next group prepared during playback. The first words typically arrive within about three seconds.
- **Playback control.** Each reply has a play and pause control. Playback can be resumed or restarted.
- **Kural playback.** Every kural card offers the same voice and bilingual controls as a reply.
- **Spoken-style answers.** Greetings and thanks receive conversational responses. A wellbeing question receives one leading kural, one short practice, and one open question. Naming a kural (for example, "kural 621" or "குறள் 1330") returns that specific verse.

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Server status and corpus counts |
| `GET` | `/api/kurals` | All kurals, or filter with `?chapter=1..133` |
| `GET` | `/api/kurals/:id` | A single kural by ID (`1`–`1330`) |
| `GET` | `/api/kurals/random` | A random kural |
| `GET` | `/api/search?q=<term>&limit=25` | Tamil or case-insensitive English search (`limit` ≤ 100; query ≤ 200 characters) |
| `GET` | `/api/chapters` | All 133 chapters and the three books |
| `GET` | `/api/values` | Books, divisions, and dataset metadata |
| `POST` | `/api/chat` | Grounded assistant (Groq, `openai/gpt-oss-120b`) |
| `GET` | `/api/voice/tts/status` | Piper voice readiness |
| `POST` | `/api/voice/tts` | Synthesises speech from `{"text": "..."}`; returns WAV when Piper is installed |
| `POST` | `/api/voice/transcribe` | WAV transcription (Python preview server only; returns `503` on the Rust server) |

---

## Deployment

### Render

1. Push the repository to GitHub, including `data/kurals.json`, `static/`, `src/`, `Cargo.toml`, `Dockerfile`, and `render.yaml`.
2. Create a **Web Service** connected to the repository, with runtime set to **Docker**, or deploy via the `render.yaml` Blueprint.
3. Set the health check path to `/api/health` and choose a nearby region, such as Singapore.
4. Enable auto-deploy from `main`.

### Vercel

1. Import the repository into Vercel. The root `vercel.json` routes all paths to the container service.
2. Add `GROQ_API_KEY` to the project environment variables to enable chat and voice replies.
3. Deploy using the **Container Runtime**. The image listens on port `80` by default.

> **Note:** Vercel's Container Runtime and Services are in beta. On the Hobby plan, containers scale down after five minutes without traffic, so expect a cold start after idle periods.

---

## Known Limitations

- **Speech recognition in production.** The Rust server does not bundle IndicConformer. Live microphone input uses the browser's speech-recognition API.
- **WAV transcription.** Server-side transcription (`/api/voice/transcribe`) is available only in the Python preview server.
- **Voice fallback.** If the server voice is unavailable, playback falls back to the browser voice.
- **Cold starts.** Vercel Hobby deployments scale down when idle, which adds latency on the first request.

---

## Attribution

- **Corpus:** derived from the `Devashan/thirukkural` dataset. See [SOURCE.md](SOURCE.md).
- **Tamil voice:** `ta_IN-HemaLatha-medium` by Jeyaram-K, distributed through the Piper project (Apache-2.0).
- **Expressive voice (optional):** [AI4Bharat Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) (Apache-2.0).

---

## License

Original project code is licensed under the [MIT License](LICENSE). Third-party datasets, text, voice models, and other assets are not relicensed by this notice and remain subject to their own terms; see [SOURCE.md](SOURCE.md) and the attributions above.
