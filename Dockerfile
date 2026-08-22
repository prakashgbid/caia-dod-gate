FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir --upgrade pip

COPY pyproject.toml README.md ./
COPY app ./app
COPY rules ./rules

RUN pip install --no-cache-dir \
      "fastapi>=0.111" "uvicorn[standard]>=0.30" "httpx>=0.27" \
      "pydantic>=2.7" "pydantic-settings>=2.3" \
      "prometheus-client>=0.20" "structlog>=24.1" "tenacity>=8.3"

EXPOSE 9108

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:9108/healthz').status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9108"]
