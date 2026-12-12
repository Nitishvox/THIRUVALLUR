# syntax=docker/dockerfile:1

FROM rust:1-slim-bookworm AS builder
WORKDIR /app

COPY Cargo.toml ./
RUN mkdir -p src && printf 'fn main() {}\n' > src/main.rs && cargo build --release && rm -rf src

COPY src ./src
RUN touch src/main.rs && cargo build --release

FROM debian:bookworm-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
RUN useradd --system --create-home --uid 10001 appuser
COPY --from=builder /app/target/release/thirukkural-web /app/thirukkural-web
COPY static /app/static
COPY data/kurals.json /app/data/kurals.json

# Optional server-side Tamil female voice fallback (Piper, native binary, no Python).
# Downloaded at build time; if the download fails, the server still starts and
# /api/health simply omits voice_tts, so the browser uses its built-in voice.
RUN mkdir -p /app/voice && \
    (curl -fsSL -o /tmp/piper.tar.gz "https://github.com/rhasspy/piper/releases/download/v1.2.0/piper_linux_x86_64.tar.gz" && \
     tar -xzf /tmp/piper.tar.gz -C /tmp && find /tmp -maxdepth 3 -name piper -type f -exec install -m 0755 {} /app/piper \; && rm -f /tmp/piper.tar.gz) || echo "Piper binary download skipped" && \
    (curl -fsSL -o /app/voice/ta_IN-HemaLatha-medium.onnx "https://huggingface.co/Jeyaram-K/piper-tamil-voices/resolve/main/ta_IN-HemaLatha-medium/ta_IN-HemaLatha-medium.onnx" && \
     curl -fsSL -o /app/voice/ta_IN-HemaLatha-medium.onnx.json "https://huggingface.co/Jeyaram-K/piper-tamil-voices/resolve/main/ta_IN-HemaLatha-medium/ta_IN-HemaLatha-medium.onnx.json") || echo "Piper voice download skipped"

ENV PORT=3000
ENV DATA_PATH=/app/data/kurals.json
ENV STATIC_DIR=/app/static
ENV PIPER_BIN=/app/piper
ENV PIPER_MODEL=/app/voice/ta_IN-HemaLatha-medium.onnx
ENV PIPER_CONFIG=/app/voice/ta_IN-HemaLatha-medium.onnx.json
ENV PIPER_TAMIL_VOICE=ta_IN-HemaLatha-medium

USER appuser
EXPOSE 3000

CMD ["./thirukkural-web"]
