# Build from the repository root:  docker build -f services/claim-service/Dockerfile -t insurance/claim-service .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY services/claim-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY shared/insurance_shared ./insurance_shared
COPY services/claim-service/claim_service ./claim_service
# Approved copilot sources; index with: python -m claim_service.rag.ingest /app/knowledge (BR-CLM-019)
COPY knowledge ./knowledge

RUN useradd --create-home --uid 10001 app && mkdir -p /app/data && chown -R app:app /app/data
USER app

ENV SERVICE_NAME=claim-service \
    DATABASE_URL=sqlite:////app/data/claim.db \
    KNOWLEDGE_DATABASE_URL=sqlite:////app/data/knowledge.db

EXPOSE 8003
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8003/health', timeout=3)"

CMD ["uvicorn", "--factory", "claim_service.main:create_app", "--host", "0.0.0.0", "--port", "8003", "--no-access-log"]
