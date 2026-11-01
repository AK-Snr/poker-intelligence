#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
command -v uv >/dev/null 2>&1 || { echo 'Install uv from https://docs.astral.sh/uv/getting-started/installation/ then rerun.'; exit 1; }
command -v node >/dev/null 2>&1 || { echo 'Install Node.js 22 or later from https://nodejs.org then rerun.'; exit 1; }
uv sync --frozen
if [ ! -d frontend/node_modules ]; then
    npm --prefix frontend ci
fi
npm --prefix frontend run build
printf '\nOpen http://127.0.0.1:8000 to use the Copilot. Press Control-C to stop.\n\n'
exec uv run --frozen uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
