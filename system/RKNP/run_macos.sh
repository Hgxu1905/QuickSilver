#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ -d "dist/LAN File Transfer.app" ]; then
  open "dist/LAN File Transfer.app"
  exit 0
fi

for PY in "/opt/homebrew/bin/python3" "/usr/local/bin/python3" "$(command -v python3 || true)"; do
  if [ -n "$PY" ] && [ -x "$PY" ]; then
    exec "$PY" "$(pwd)/test1.py"
  fi
done

echo "[ERROR] Python 3 not found. Install Python 3 from python.org or Homebrew." >&2
exit 1
