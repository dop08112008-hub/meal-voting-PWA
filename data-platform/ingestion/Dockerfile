FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app/ingestion

ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "ingestion.redis_to_kafka"]
