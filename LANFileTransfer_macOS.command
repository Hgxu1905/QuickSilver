#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
RKNP_DIR="$BASE_DIR/system/RKNP"

if [ -d "$RKNP_DIR/dist/LAN File Transfer.app" ]; then
  exec open "$RKNP_DIR/dist/LAN File Transfer.app"
fi

if [ -x "$RKNP_DIR/run_macos.sh" ]; then
  exec "$RKNP_DIR/run_macos.sh" "$@"
fi

echo "[ERROR] macOS launcher not found in $RKNP_DIR" >&2
exit 1
