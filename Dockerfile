# syntax=docker/dockerfile:1

FROM rust:1.83-slim-bookworm AS builder
WORKDIR /app

COPY Cargo.toml ./
RUN mkdir -p src && printf 'fn main() {}\n' > src/main.rs && cargo build --release && rm -rf src

COPY src ./src
RUN touch src/main.rs && cargo build --release

FROM debian:bookworm-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd --system --create-home --uid 10001 appuser
COPY --from=builder /app/target/release/thirukkural-web /app/thirukkural-web
COPY static /app/static
COPY data/kurals.json /app/data/kurals.json

ENV PORT=3000
ENV DATA_PATH=/app/data/kurals.json
ENV STATIC_DIR=/app/static

USER appuser
EXPOSE 3000

CMD ["./thirukkural-web"]
