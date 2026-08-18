FROM python:3.14-slim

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

COPY --chown=app:app pyproject.toml uv.lock ./
COPY --chown=app:app upbeet ./upbeet

USER app

RUN uv sync --no-dev --frozen

EXPOSE 8080

CMD ["uv", "run", "--no-dev", "python", "-m", "upbeet.ui.main"]
