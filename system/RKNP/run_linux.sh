#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ -x "dist/LANFileTransfer" ]; then
  if [ ! -f "dist/.linux_arch" ] || [ "$(cat "dist/.linux_arch")" = "$(uname -m)" ]; then
    exec "./dist/LANFileTransfer" "$@"
  fi
fi

if command -v python3 >/dev/null 2>&1; then
  exec python3 "$(pwd)/test1.py" "$@"
fi

echo "[ERROR] Neither dist/LANFileTransfer nor python3 was found." >&2
exit 1
