# One image is used for both the "app" and the "mcp" services (only the command differs).
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Download the speech and embedding models while building, so the first run is fast.
ARG WHISPER_MODEL=small
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', compute_type='int8'); from chromadb.utils.embedding_functions import DefaultEmbeddingFunction; DefaultEmbeddingFunction()(['warm up'])" \
    || echo "Model warm-up skipped (will download on first run)"

COPY . .

EXPOSE 7860 8000
CMD ["python", "-m", "app.server"]