# LiveQuote API. Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
# The app resolves seed data and fixtures relative to the repository root (/srv).
COPY backend backend
COPY data data
COPY fixtures fixtures
RUN useradd --create-home --uid 10001 livequote && mkdir -p /data && chown livequote /data
USER livequote
WORKDIR /srv/backend
ENV DATABASE_URL=sqlite:////data/livequote.db UPLOAD_DIR=/data/uploads BACKUP_DIR=/data/backups
EXPOSE 8000
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
