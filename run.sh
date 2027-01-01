#!/usr/bin/env bash
# Запускает сервер (если ещё не запущен) и открывает окно плеера.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PORT="${TUNEBOX_PORT:-8765}"
URL="http://127.0.0.1:$PORT"   # именно 127.0.0.1: Spotify не принимает localhost

ping_app() { .venv/bin/python -c "import urllib.request as u; u.urlopen('$URL/api/info', timeout=1)" 2>/dev/null; }

if ! ping_app; then
  mkdir -p "${XDG_STATE_HOME:-$HOME/.local/state}"
  nohup .venv/bin/tunebox --port "$PORT" >"${XDG_STATE_HOME:-$HOME/.local/state}/tunebox.log" 2>&1 &
  for _ in $(seq 50); do ping_app && break; sleep 0.2; done
fi
ping_app || { echo "Не запустился, смотрите ${XDG_STATE_HOME:-$HOME/.local/state}/tunebox.log" >&2; exit 1; }

for browser in google-chrome-stable google-chrome chromium chromium-browser brave-browser microsoft-edge; do
  if command -v "$browser" >/dev/null; then exec "$browser" --app="$URL"; fi
done
exec xdg-open "$URL"
