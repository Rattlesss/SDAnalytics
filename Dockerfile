# Image for the bot and the migration runner.
# Pinned by digest, so the base cannot change under us: python:3.14-slim (multi-arch). Dependabot bumps it.
FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.txt .
# The lock lists every package with hashes (`make lock`); pip refuses anything not in it.
RUN pip install --no-cache-dir --require-hashes --no-deps -r requirements.txt

COPY src ./src
COPY db ./db
# The bot reads its own release notes from here (see bot/changelog.py).
COPY CHANGELOG-DISCORD.md ./CHANGELOG-DISCORD.md

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 app
USER app

CMD ["python", "-m", "feedback_pipeline.bot"]
