FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEMO_DB_PATH=/app/data/demo.sqlite

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN mkdir -p /app/data

EXPOSE 8000

CMD ["sh", "-c", "python -m app.cli seed && uvicorn app.web:criar_app --factory --host 0.0.0.0 --port 8000"]
