# ---- Gold Seller API + Telegram bot (FastAPI) ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# postgresql-client provides pg_dump for the nightly backups
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd -m app && mkdir -p /data/media /data/backups /data/voice-models && chown -R app:app /app /data
USER app
ENV MEDIA_DIR=/data/media BACKUP_DIR=/data/backups VOICE_MODELS_DIR=/data/voice-models
EXPOSE 8000
# Migrations also run on startup; one worker keeps the bot + scheduler single-instance.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
