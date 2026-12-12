# Thirukkural Data Pipeline, CrewAI Agentic AI & Web App

A bilingual (Tamil + English) Thirukkural platform built from the `Devashan/thirukkural` dataset (`datasets/development/ai-reviewed-*-20261028`), providing:

1. **Offline Python Data Pipeline** (`scripts/build_data.py`) — validates all 1,330 kurals and exports clean `data/kurals.csv`, `data/kurals.json`, and `data/values_summary.json`.
2. **CrewAI Agentic AI** (`crewai_app/`) — two-agent CrewAI workflow (`Thirukkural Text & Value Scholar` + `Thirukkural Ethics & Wisdom Guide`) grounded in `data/kurals.json`.
3. **Rust + Axum Web Server** (`src/main.rs`) — loads `data/kurals.json` into memory at startup, serves `/api/*` endpoints and the static frontend under `static/`.
4. **Vanilla HTML/CSS/JS Frontend** (`static/`) — responsive mobile-first Tamil (`lang="ta"`, Noto Sans Tamil) and English reader with debounced search, chapter browser, and random kural view.
5. **Docker, Render & Vercel Deployment** (`Dockerfile`, `render.yaml`, `vercel.json`) — single-container deployment without Python in the runtime image.

---

## Dataset Values & Structure

- **Total Kurals:** 1,330 (IDs `1..1330`)
- **Total Chapters:** 133 (`1..133`, 10 kurals per chapter)
- **Books (`paal`):**
  1. **Virtue (`அறத்துப்பால்`)**: Chapters 1–38 (38 chapters, 380 kurals)
  2. **Wealth (`பொருட்பால்`)**: Chapters 39–108 (70 chapters, 700 kurals)
  3. **Love (`காமத்துப்பால்`)**: Chapters 109–133 (25 chapters, 250 kurals)
- **Divisions (`iyal`):** 10 divisions (`Preface`, `Domestic Virtue`, `Renunciation`, `Fate`, `The State`, `Ministers of State`, `Limbs of the State`, `The Residue`, `The Secret Union`, `Wedded Love`) — see `data/values_summary.json`.

See [SOURCE.md](SOURCE.md) for full provenance and attribution.

---

## 1. Regenerate & Validate the Clean Data

Requires Python 3.11+:

```bash
python scripts/build_data.py
python -m unittest discover -s tests -v
```

Outputs:
- `data/kurals.csv` (`id,book,chapter_number,chapter_name,tamil_text,english_text`)
- `data/kurals.json` (complete structured corpus used by Rust API and CrewAI)
- `data/values_summary.json` (books, iyals, counts, review summary)

---

## 2. Run the CrewAI Thirukkural Agentic AI (Groq)

Install CrewAI dependencies and configure your Groq API key:

```bash
pip install -r crewai_app/requirements.txt
cp crewai_app/.env.example crewai_app/.env
# Edit crewai_app/.env and set GROQ_API_KEY (default MODEL=groq/openai/gpt-oss-20b)
```

Run the CrewAI agents (text or voice, all using `GROQ_API_KEY`):

```bash
# Text mode
python crewai_app/main.py "How should a leader speak kindly and handle anger?"

# Text input -> spoken WAV response (Groq Orpheus TTS)
python crewai_app/main.py --voice "How should a leader handle anger?"

# Live microphone -> Groq Whisper STT -> CrewAI -> Groq Orpheus TTS
python crewai_app/main.py --mic --seconds 6

# Audio file -> Groq Whisper STT -> CrewAI -> Groq Orpheus TTS
python crewai_app/main.py --audio-in question.wav --audio-out reply.wav
```

### Free Tamil Female Voice (Piper / Indic Parler-TTS)

The live voice agent answers with a Tamil **female** voice only. No API key and no cost.

- **Piper TTS (default, fast on CPU):** voice `ta_IN-HemaLatha-medium` by Jeyaram-K (Apache-2.0), a female Tamil voice (replaces the older Rasa voice).
- **AI4Bharat Indic Parler-TTS (optional, expressive):** model `ai4bharat/indic-parler-tts`
  (Apache-2.0), Tamil female speaker **Jaya**, controlled by a text caption. No reference
  audio is needed. It is trained on 20 Indian languages plus English, so the *same* female
  voice can read a Tamil sentence that contains an English word. The server picks a
  bilingual caption automatically when the text mixes both scripts.

```bash
pip install piper-tts          # Piper engine; the Tamil female voice downloads on first use

# Optional expressive engine (heavy: PyTorch + 0.9B model)
pip install torch transformers
pip install git+https://github.com/huggingface/parler-tts.git
```

Start the preview server and open **Live Voice Agent**, then tap the orb to talk.

How the live conversation behaves:

- **One tap, then hands-free.** Tap the orb once; it listens, submits your question after a
  natural pause, answers, and starts listening again. Tap the orb while it is speaking to
  interrupt (barge-in), or while it is idle to resume.
- **Tamil female voice only.** Tamil replies always use the free Piper `ta_IN-HemaLatha-medium`
  voice from the server; the browser's own Tamil voice is only a fallback if the server
  voice is unavailable. English replies use a female browser voice. Set `TTS_ENGINE=parler`
  to prefer Parler-TTS for the server voice.
- **Tamil audio is pure Tamil.** The Tamil voice never receives English words or bare digits,
  because it has Tamil phonemes only and would garble them. Numbers are spelled in Tamil
  (for example `4` → `நான்கு`), and the English meaning is kept in a separate English track.
- **Hear any reply in English.** Each answer that has both languages shows a small
  **English / தமிழ்** pill next to the play button. Tap it to hear the same answer in the
  other language; it restarts in that language and the pill flips back.
- **Kural cards play and pause properly.** The play button on every Kural card uses the same
  good server voice and the same pause/resume behaviour as a reply. The small
  **English / தமிழ்** pill beside it reads the couplet in the other language instead.
- **Long replies are spoken in full.** Replies are split into sentence-sized chunks and
  queued, so nothing gets cut off; markdown and emoji are stripped before speaking.
- **Play or pause any reply.** Each answer carries a round play/pause button. The answer
  that is reading aloud shows a pause icon; tap it to pause where it is, tap again to
  resume, and tap after it has finished to hear it once more from the start. The button
  shows a small spinner while the Tamil voice is being generated.
- **Speech starts quickly.** The Tamil voice is synthesised sentence-group by sentence-group
  and the next group is prepared while the current one plays, so the first words arrive in
  about 3 seconds instead of waiting ~6 seconds for the whole answer.
- **Tamil voice in production and Docker.** The Rust server uses Piper when
  `PIPER_BIN`, `PIPER_MODEL`, and `PIPER_CONFIG` point to an installed Piper binary
  and Tamil voice. The Docker image bundles the Piper Linux binary and the
  `ta_IN-HemaLatha-medium` voice, so the Kural player and Tamil replies use server audio.
  Without those files, playback falls back to the browser voice. The Python preview
  server also supports Piper and optional Indic Parler-TTS.
- **Speech recognition in production.** The Rust server does not bundle IndicConformer;
  live microphone input uses the browser speech-recognition API. WAV transcription
  through the server is available only in the Python preview server.
- **Short, spoken-style answers.** Greetings, thanks, goodbyes and "how are you" get a
  conversational answer instead of a couplet. A wellbeing question gets one leading Kural,
  one short practice and one open question. Naming a Kural ("kural 621", "குறள் 1330")
  answers with that specific verse.
- **Zero-key mode still works.** Without `GROQ_API_KEY` the grounded local reply builder
  answers, so the agent never goes silent.

Environment variables:
- `TTS_ENGINE` — `auto` (default), `piper`, or `parler`
- `PIPER_VOICE_DIR` — folder for the downloaded Piper voice files
- `PIPER_TAMIL_VOICE` / `PIPER_VOICE_REPO` — override the default female voice
- `PIPER_LENGTH_SCALE` — speaking pace, default `1.05` (higher is slower)
- `PIPER_SENTENCE_SILENCE` — pause between sentences in seconds, default `0.25`
- `INDIC_PARLER_TTS_MODEL` — override the Parler-TTS model id

Voice endpoints:

- `GET /api/voice/tts/status` — Piper voice readiness
- `POST /api/voice/tts` with `{"text": "..."}` — returns WAV audio when Piper is installed
- `POST /api/voice/transcribe` — Python preview only; the Rust server returns `503`

```bash
python -m scripts.dev_preview
```

Run grounded local lookup or inspect values without calling an LLM:

```bash
python crewai_app/main.py --values
python crewai_app/main.py --lookup "anger" --book "Virtue"
```

---

## 3. Run the Rust API & Web Frontend Locally

Requires Rust (`rustup`, `cargo`):

```bash
cargo test
cargo run
```

By default the server listens on `http://0.0.0.0:3000` (configurable via `PORT`, `DATA_PATH`, `STATIC_DIR`).

### API Endpoints

- `GET /api/health` — server health and corpus counts
- `GET /api/kurals` — all 1,330 kurals, or `?chapter=1..133`
- `GET /api/kurals/:id` — single kural by ID (`1..1330`)
- `GET /api/kurals/random` — random kural
- `GET /api/search?q=<term>&limit=25` — Tamil or case-insensitive English search (`limit` capped at `100`, query capped at `200` chars)
- `GET /api/chapters` — all 133 chapters and 3 books
- `GET /api/values` — structural books, iyals, and dataset metadata
- `POST /api/chat` — ChatGPT-style Thirukkural AI endpoint grounded in verified Kurals using Groq (`openai/gpt-oss-20b`)

---

## 4. Containerize & Deploy on Render or Vercel

Build and run locally with Docker (the image downloads the Piper runtime and Tamil
voice model during the build):

```bash
docker build -t thirukkural-explorer .
docker run -p 3000:80 thirukkural-explorer
```

Verify the container and server-side voice:

```bash
curl http://localhost:3000/api/health
curl http://localhost:3000/api/voice/tts/status
```

Deploy on Render:
1. Push this repository (including `data/kurals.json`, `static/`, `src/`, `Cargo.toml`, `Dockerfile`, and `render.yaml`) to GitHub.
2. Create a new **Web Service** on Render connected to the repo with runtime **Docker** (or use `render.yaml` Blueprint).
3. Set Health Check Path to `/api/health` and choose a nearby region (e.g., **Singapore**).
4. Enable auto-deploy from `main`.

Deploy on Vercel:
1. Import this repository into Vercel. The root `vercel.json` routes all paths to the Docker container service.
2. Set `GROQ_API_KEY` in the Vercel project environment variables to enable Groq-backed chat and voice-agent replies.
3. Deploy with the **Container Runtime**. The image listens on port `80` by default; Render can still override `PORT` for its own service.

Vercel's Container Runtime and Services are currently in beta. On the Hobby plan, containers scale down after 5 minutes without traffic and function usage limits apply, so expect a cold start after idle periods.
