# Build from the repository root:  docker build -f services/customer-service/Dockerfile -t insurance/customer-service .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY services/customer-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY shared/insurance_shared ./insurance_shared
COPY services/customer-service/customer_service ./customer_service

RUN useradd --create-home --uid 10001 app && mkdir -p /app/data && chown -R app:app /app/data
USER app

ENV SERVICE_NAME=customer-service \
    DATABASE_URL=sqlite:////app/data/customer.db

EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=3)"

CMD ["uvicorn", "--factory", "customer_service.main:create_app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
