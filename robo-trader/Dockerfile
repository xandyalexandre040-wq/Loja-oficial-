FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static

ENV HOST=0.0.0.0 \
    PORT=8000 \
    DATA_MODE=demo \
    TRADING_MODE=paper \
    PYTHONUNBUFFERED=1

EXPOSE 8000

# Usa a porta que a nuvem injeta ($PORT: Render/Fly/Railway) ou 8000 por padrão
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]