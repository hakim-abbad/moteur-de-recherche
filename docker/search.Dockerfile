# Service de recherche : moteur CLIP (CPU) + API FastAPI
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models
WORKDIR /app

# PyTorch version CPU (≈ 200 Mo au lieu de plusieurs Go avec CUDA)
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements/search.txt requirements.txt
RUN pip install -r requirements.txt

COPY src/search_engine ./src/search_engine
COPY src/search_service ./src/search_service
COPY scripts ./scripts

RUN useradd --create-home app && mkdir -p /models && chown -R app /app /models
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=180s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "search_service.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
