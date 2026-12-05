FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 \
    DELIVERY_STATE_PATH=/app/state/deliveries.sqlite3

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && install -d -o 10001 -g 10001 -m 0700 /app/state
COPY src/ ./src/

USER 10001:10001
CMD ["python", "-m", "src.main", "--watch"]
