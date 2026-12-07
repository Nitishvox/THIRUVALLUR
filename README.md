# Thirukkural Data Pipeline, CrewAI Agentic AI & Web App

A bilingual (Tamil + English) Thirukkural platform built from the `Devashan/thirukkural` dataset (`datasets/development/ai-reviewed-*-20261028`), providing:

1. **Offline Python Data Pipeline** (`scripts/build_data.py`) — validates all 1,330 kurals and exports clean `data/kurals.csv`, `data/kurals.json`, and `data/values_summary.json`.
2. **CrewAI Agentic AI** (`crewai_app/`) — two-agent CrewAI workflow (`Thirukkural Text & Value Scholar` + `Thirukkural Ethics & Wisdom Guide`) grounded in `data/kurals.json`.
3. **Rust + Axum Web Server** (`src/main.rs`) — loads `data/kurals.json` into memory at startup, serves `/api/*` endpoints and the static frontend under `static/`.
4. **Vanilla HTML/CSS/JS Frontend** (`static/`) — responsive mobile-first Tamil (`lang="ta"`, Noto Sans Tamil) and English reader with debounced search, chapter browser, and random kural view.
5. **Docker & Render Deployment** (`Dockerfile`, `render.yaml`) — single-container deployment without Python in the runtime image.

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

## 4. Containerize & Deploy on Render

Build and run locally with Docker:

```bash
docker build -t thirukkural-explorer .
docker run -p 3000:3000 thirukkural-explorer
```

Deploy on Render:
1. Push this repository (including `data/kurals.json`, `static/`, `src/`, `Cargo.toml`, `Dockerfile`, and `render.yaml`) to GitHub.
2. Create a new **Web Service** on Render connected to the repo with runtime **Docker** (or use `render.yaml` Blueprint).
3. Set Health Check Path to `/api/health` and choose a nearby region (e.g., **Singapore**).
4. Enable auto-deploy from `main`.
