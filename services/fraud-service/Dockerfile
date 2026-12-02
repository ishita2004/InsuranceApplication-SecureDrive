# Build from the repository root:  docker build -f services/fraud-service/Dockerfile -t insurance/fraud-service .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY services/fraud-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY shared/insurance_shared ./insurance_shared
COPY services/fraud-service/fraud_service ./fraud_service

RUN useradd --create-home --uid 10001 app && mkdir -p /app/data && chown -R app:app /app/data
USER app

ENV SERVICE_NAME=fraud-service \
    DATABASE_URL=sqlite:////app/data/fraud.db

EXPOSE 8005
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8005/health', timeout=3)"

CMD ["uvicorn", "--factory", "fraud_service.main:create_app", "--host", "0.0.0.0", "--port", "8005", "--no-access-log"]
