#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || { ${PYTHON:-python3.14} -m venv .venv && .venv/bin/pip install -r requirements.txt; }
[ -f .env ] || cp .env.example .env
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port ${PORT:-8100}
