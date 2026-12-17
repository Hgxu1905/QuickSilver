#!/bin/sh
set -eu

cd "$(dirname "$0")"

case "$(uname -s)" in
  Darwin)
    exec ./run_macos.sh "$@"
    ;;
  Linux)
    exec ./run_linux.sh "$@"
    ;;
  *)
    if command -v python3 >/dev/null 2>&1; then
      exec python3 "$(pwd)/test1.py" "$@"
    fi
    echo "[ERROR] python3 was not found." >&2
    exit 1
    ;;
esac
