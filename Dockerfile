FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY demo_api ./demo_api
COPY samples ./samples
COPY scripts ./scripts

RUN mkdir -p /app/data/specs /app/data/templates /app/data/jobs

EXPOSE 8080 9000

# Default: QC-app. Override command in compose for demo_api.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
