#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[ERROR] $PYTHON_BIN not found." >&2
  exit 1
fi

ARCH="$(uname -m)"
echo "[1/4] Building for macOS (${ARCH}) using ${PYTHON_BIN}..."

"$PYTHON_BIN" -m venv .venv_build
source .venv_build/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements-build.txt

echo "[2/4] Running tests..."
python -m unittest discover -s tests -p "test_*.py" -v

echo "[3/4] Building .app bundle..."
rm -rf build dist
python -m PyInstaller --noconfirm --clean packaging/lan_file_transfer.spec

APP_PATH="dist/LAN File Transfer.app"
if [ ! -d "$APP_PATH" ]; then
  echo "[ERROR] App bundle was not created at $APP_PATH" >&2
  exit 1
fi

echo "[4/4] Creating .dmg image..."
DMG_PATH="dist/LANFileTransfer-macOS-${ARCH}.dmg"
rm -f "$DMG_PATH"
STAGING="build/dmg_staging"
rm -rf "$STAGING"
mkdir -p "$STAGING"
cp -R "$APP_PATH" "$STAGING/"
ln -s /Applications "$STAGING/Applications"
hdiutil create -volname "LAN File Transfer" -srcfolder "$STAGING" -ov -format UDZO "$DMG_PATH"

echo "[SUCCESS] Created:"
echo "  $APP_PATH"
echo "  $DMG_PATH"
