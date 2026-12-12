# syntax=docker/dockerfile:1

FROM rust:1-slim-bookworm AS builder
WORKDIR /app

COPY Cargo.toml Cargo.lock ./
RUN mkdir -p src && printf 'fn main() { let _: axum::Router<()> = axum::Router::new(); let _ = rand::thread_rng(); }\n' > src/main.rs && cargo build --release --locked && rm -rf src

COPY src ./src
RUN touch src/main.rs && cargo build --release --locked

FROM debian:bookworm-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libstdc++6 && rm -rf /var/lib/apt/lists/*
RUN useradd --system --create-home --uid 10001 appuser
COPY --from=builder /app/target/release/thirukkural-web /app/thirukkural-web
COPY static /app/static
COPY data/kurals.json /app/data/kurals.json

RUN mkdir -p /app/voice /opt && \
    curl -fsSL -o /tmp/piper.tar.gz "https://github.com/rhasspy/piper/releases/download/v1.2.0/piper_amd64.tar.gz" && \
    tar -xzf /tmp/piper.tar.gz -C /opt && \
    rm -f /tmp/piper.tar.gz && \
    LD_LIBRARY_PATH=/opt/piper /opt/piper/piper --help >/dev/null 2>&1 && \
    curl -fsSL -o /app/voice/ta_IN-HemaLatha-medium.onnx "https://huggingface.co/Jeyaram-K/piper-tamil-voices/resolve/47275a7cf59971754962b2894a57e8c8cf249ec4/ta_IN-HemaLatha-medium/ta_IN-HemaLatha-medium.onnx" && \
    curl -fsSL -o /app/voice/ta_IN-HemaLatha-medium.onnx.json "https://huggingface.co/Jeyaram-K/piper-tamil-voices/resolve/47275a7cf59971754962b2894a57e8c8cf249ec4/ta_IN-HemaLatha-medium/ta_IN-HemaLatha-medium.onnx.json" && \
    test -s /app/voice/ta_IN-HemaLatha-medium.onnx && \
    test -s /app/voice/ta_IN-HemaLatha-medium.onnx.json

ENV PORT=80
ENV DATA_PATH=/app/data/kurals.json
ENV STATIC_DIR=/app/static
ENV LD_LIBRARY_PATH=/opt/piper
ENV PIPER_BIN=/opt/piper/piper
ENV PIPER_MODEL=/app/voice/ta_IN-HemaLatha-medium.onnx
ENV PIPER_CONFIG=/app/voice/ta_IN-HemaLatha-medium.onnx.json
ENV PIPER_TAMIL_VOICE=ta_IN-HemaLatha-medium

USER appuser
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null || exit 1

CMD ["./thirukkural-web"]
