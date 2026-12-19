# RentScope API. Build from the repository root:
#   docker build -f backend/Dockerfile -t rentscope-backend .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/ml-engine \
    ML_ENGINE_PATH=/app/ml-engine \
    MODEL_DIR=/app/ml-engine/models

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY ml-engine/rentscope_ml ml-engine/rentscope_ml
COPY ml-engine/models ml-engine/models
COPY backend/app backend/app

RUN useradd --system --uid 10001 app
RUN mkdir /app/fx && chown app /app/fx
USER app
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

# One worker keeps memory low on t3.micro instances.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
