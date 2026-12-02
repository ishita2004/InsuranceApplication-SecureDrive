# Build from the repository root:  docker build -f services/document-service/Dockerfile -t insurance/document-service .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY services/document-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY shared/insurance_shared ./insurance_shared
COPY services/document-service/document_service ./document_service

RUN useradd --create-home --uid 10001 app && mkdir -p /app/data /app/storage && chown -R app:app /app/data /app/storage
USER app

ENV SERVICE_NAME=document-service \
    DATABASE_URL=sqlite:////app/data/document.db \
    STORAGE_ROOT=/app/storage

EXPOSE 8004
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8004/health', timeout=3)"

CMD ["uvicorn", "--factory", "document_service.main:create_app", "--host", "0.0.0.0", "--port", "8004", "--no-access-log"]
