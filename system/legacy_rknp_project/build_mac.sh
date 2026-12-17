#!/usr/bin/env bash
set -euo pipefail

# Скрипт сборки приложения 1mac.app для macOS (запускается на Mac).
# На macOS Finder запускает по двойному клику только .app-бандлы, а не файлы .exe.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_PY="$SCRIPT_DIR/test1.py"
if [ ! -f "$SRC_PY" ]; then
  echo "Ошибка: не найден $SRC_PY" >&2
  exit 1
fi

if [ "$(basename "$SCRIPT_DIR")" = "rknp project" ] && [ "$(basename "$(dirname "$SCRIPT_DIR")")" = "quicksilver" ]; then
  OUT_DIR="$(dirname "$(dirname "$SCRIPT_DIR")")/quicksilver1/1"
else
  OUT_DIR="$SCRIPT_DIR/quicksilver1/1"
fi

# Выбираем Python с рабочим Tcl/Tk (приоритет у Homebrew Python).
PY_BIN="$(command -v python3)"
for cand in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if [ -x "$cand" ] && "$cand" -c "import tkinter as t; r=t.Tk(); r.withdraw(); r.destroy()" 2>/dev/null; then
    PY_BIN="$cand"
    break
  fi
done

if ! "$PY_BIN" -c "import tkinter as t; r=t.Tk(); r.withdraw(); r.destroy()" 2>/dev/null; then
  if command -v brew >/dev/null 2>&1; then
    brew install python-tk || true
    for cand in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
      if [ -x "$cand" ] && "$cand" -c "import tkinter as t; r=t.Tk(); r.withdraw(); r.destroy()" 2>/dev/null; then
        PY_BIN="$cand"
        break
      fi
    done
  fi
fi

"$PY_BIN" -m pip install --upgrade pyinstaller

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

mkdir -p "$OUT_DIR"
rm -rf "$OUT_DIR/1mac.app" "$OUT_DIR/1mac" "$OUT_DIR/1mac.exe"

# --onedir --windowed на macOS создаёт полноценный .app-бандл с мгновенным запуском.
"$PY_BIN" -m PyInstaller \
  --onedir \
  --windowed \
  --noconfirm \
  --clean \
  --name 1mac \
  --distpath "$OUT_DIR" \
  --workpath "$WORK_DIR/build" \
  --specpath "$WORK_DIR/spec" \
  --hidden-import tkinter \
  --hidden-import tkinter.ttk \
  --hidden-import tkinter.filedialog \
  --hidden-import tkinter.messagebox \
  "$SRC_PY"

# Удаляем дубликат папки без .app, если PyInstaller его оставил рядом с 1mac.app.
if [ -d "$OUT_DIR/1mac.app" ] && [ -d "$OUT_DIR/1mac" ]; then
  rm -rf "$OUT_DIR/1mac"
fi

# На Apple Silicon (M1/M2/M3/M4) локальная ad-hoc подпись обязательна, иначе macOS молча убивает бинарник.
xattr -cr "$OUT_DIR/1mac.app" || true
codesign --force --deep --sign - "$OUT_DIR/1mac.app" || true

echo "Готово! Двойным кликом запускайте: $OUT_DIR/1mac.app"
