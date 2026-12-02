# Build from the repository root:  docker build -f services/policy-service/Dockerfile -t insurance/policy-service .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY services/policy-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY shared/insurance_shared ./insurance_shared
COPY services/policy-service/policy_service ./policy_service

RUN useradd --create-home --uid 10001 app && mkdir -p /app/data && chown -R app:app /app/data
USER app

ENV SERVICE_NAME=policy-service \
    DATABASE_URL=sqlite:////app/data/policy.db

EXPOSE 8002
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health', timeout=3)"

CMD ["uvicorn", "--factory", "policy_service.main:create_app", "--host", "0.0.0.0", "--port", "8002", "--no-access-log"]
