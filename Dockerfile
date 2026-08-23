FROM python:3.13-slim

# System dependencies required for AcoustID fingerprinting.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libchromaprint-tools \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Install uv.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Create a non-root user matching the host owner (1000:1000).
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --home-dir /app app \
    && chown -R app:app /app

COPY --chown=app:app pyproject.toml uv.lock README.md ./
COPY --chown=app:app upbeet ./upbeet

USER app

RUN uv sync --no-dev --frozen

# Run straight from the synced venv. `uv run` would re-lock and re-sync on every
# start (the build already did that with --frozen), which is wasted work and
# fails when the container has no outbound network. It also writes to
# $HOME/.cache/uv, and compose sets HOME to the host home, a directory Docker
# creates root-owned when it mounts /home/michael/music beneath it, so uid 1000
# cannot write there. Skipping uv at startup avoids both.
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8080

CMD ["python", "-m", "upbeet.ui.main"]
