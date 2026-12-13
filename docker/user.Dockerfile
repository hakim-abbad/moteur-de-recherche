# Service utilisateurs : comptes, historique, retours (léger : pas de modèle d'IA)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements/user.txt requirements.txt
RUN pip install -r requirements.txt
COPY src/user_service ./src/user_service

RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health')"
CMD ["uvicorn", "user_service.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8001"]
