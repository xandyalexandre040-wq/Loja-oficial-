#!/usr/bin/env bash
# Inicia o Robô Trader (cria o venv na primeira execução)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "criando ambiente virtual..."
  python3 -m venv .venv
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r requirements.txt
fi
exec .venv/bin/uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"