FROM python:3.13-slim

LABEL org.opencontainers.image.title="Upbeet" \
      org.opencontainers.image.description="A thin browser front-end for beets" \
      org.opencontainers.image.source="https://github.com/MichaelVerdegaal/upbeet"

# System dependencies: libchromaprint-tools for AcoustID fingerprinting, and
# ffmpeg and mp3gain for the two replaygain backends a beets config can pick.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libchromaprint-tools \
        ffmpeg \
        mp3gain \
    && rm -rf /var/lib/apt/lists/*

# Install uv.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY upbeet ./upbeet

# Built as root and left world-readable but not world-writable, so the image
# runs under whatever uid `docker run --user` supplies. --compile-bytecode
# writes the .pyc files now, because a uid that does not own /app cannot write
# __pycache__ later and would retry on every import.
RUN uv sync --no-dev --frozen --compile-bytecode \
    && chmod -R a+rX /app

# Run straight from the synced venv. `uv run` would re-lock and re-sync on every
# start (the build already did that with --frozen), which is wasted work and
# fails when the container has no outbound network. HOME is set here so it has a
# value even under a uid that has no /etc/passwd entry; nothing writes to it.
ENV PATH="/app/.venv/bin:$PATH" \
    HOME="/app"

# 1000:1000 is the common single-user Linux host uid, so the image is usable
# without --user. Pass --user "$(id -u):$(id -g)" for any other host user.
USER 1000:1000

EXPOSE 8080

CMD ["python", "-m", "upbeet.ui.main"]
