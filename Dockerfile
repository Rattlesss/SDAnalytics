# Image for the bot and the migration runner.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY db ./db
# The bot reads its own release notes from here (see bot/changelog.py).
COPY CHANGELOG-DISCORD.md ./CHANGELOG-DISCORD.md

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 app
USER app

CMD ["python", "-m", "feedback_pipeline.bot"]
