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

# compose sets HOME to the host home so beets' ~ paths resolve, but that
# directory is root-owned in the container and uid 1000 cannot write there.
# uv creates its cache under $HOME by default, so pin it inside /app, which
# the app user owns. The build warms this same cache.
ENV UV_CACHE_DIR=/app/.cache/uv

# Create a non-root user matching the host owner (1000:1000).
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --home-dir /app app \
    && chown -R app:app /app

COPY --chown=app:app pyproject.toml uv.lock ./
COPY --chown=app:app upbeet ./upbeet

USER app

RUN uv sync --no-dev --frozen

EXPOSE 8080

CMD ["uv", "run", "--no-dev", "python", "-m", "upbeet.ui.main"]
