#!/bin/sh
set -eu
export SAMPLER_API=http://127.0.0.1:8000
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
api_pid=$!
python -m streamlit run frontend/app.py --server.address="${SAMPLER_UI_HOST:-0.0.0.0}" \
    --server.port="${PORT:-7860}" --server.maxUploadSize=5 --server.headless=true &
ui_pid=$!
trap 'kill "$api_pid" "$ui_pid" 2>/dev/null || true' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
while kill -0 "$api_pid" 2>/dev/null && kill -0 "$ui_pid" 2>/dev/null; do
    sleep 1
done
exit 1
