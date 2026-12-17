#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[ERROR] $PYTHON_BIN not found." >&2
  exit 1
fi

ARCH="$(uname -m)"
echo "[1/5] Preparing Linux build (${ARCH})..."
VENV_DIR=".venv_build_linux"
if [ ! -f "$VENV_DIR/bin/python" ]; then
  rm -rf "$VENV_DIR"
  if ! "$PYTHON_BIN" -m venv "$VENV_DIR" 2>/dev/null; then
    echo "[INFO] Standard venv failed (ensurepip missing); creating --without-pip venv..."
    rm -rf "$VENV_DIR"
    "$PYTHON_BIN" -m venv --without-pip "$VENV_DIR"
    GET_PIP_TMP="$(mktemp)"
    trap 'rm -f "$GET_PIP_TMP"' EXIT
    if command -v curl >/dev/null 2>&1; then
      curl -fsSL "https://bootstrap.pypa.io/get-pip.py" -o "$GET_PIP_TMP"
    else
      "$PYTHON_BIN" -c 'import urllib.request, sys; urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", sys.argv[1])' "$GET_PIP_TMP"
    fi
    "$VENV_DIR/bin/python" "$GET_PIP_TMP"
    rm -f "$GET_PIP_TMP"
  fi
fi
source "$VENV_DIR/bin/activate"

python -m pip install --upgrade pip
python -m pip install -r requirements-build.txt

echo "[2/5] Running tests..."
python -m unittest discover -s tests -p "test_*.py" -v

echo "[3/5] Building Linux standalone binary..."
rm -rf build
mkdir -p dist
rm -f dist/LANFileTransfer dist/lan-file-transfer_*.deb dist/LANFileTransfer-*.AppImage
python -m PyInstaller --noconfirm --clean packaging/lan_file_transfer.spec

BIN_PATH="dist/LANFileTransfer"
if [ ! -f "$BIN_PATH" ]; then
  echo "[ERROR] Linux binary was not created at $BIN_PATH" >&2
  exit 1
fi
chmod +x "$BIN_PATH"
echo "$ARCH" > dist/.linux_arch

echo "[4/5] Building .deb package (if dpkg-deb is available)..."
if command -v dpkg-deb >/dev/null 2>&1; then
  DEB_ARCH="$ARCH"
  case "$ARCH" in
    x86_64) DEB_ARCH="amd64" ;;
    aarch64|arm64) DEB_ARCH="arm64" ;;
  esac
  DEB_ROOT="build/deb_pkg"
  rm -rf "$DEB_ROOT"
  mkdir -p "$DEB_ROOT/DEBIAN" "$DEB_ROOT/usr/bin" "$DEB_ROOT/usr/share/applications"
  cp "$BIN_PATH" "$DEB_ROOT/usr/bin/lan-file-transfer"
  chmod 755 "$DEB_ROOT/usr/bin/lan-file-transfer"
  cp packaging/linux/lan-file-transfer.desktop "$DEB_ROOT/usr/share/applications/lan-file-transfer.desktop"
  cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: lan-file-transfer
Version: 1.0.0
Section: net
Priority: optional
Architecture: ${DEB_ARCH}
Maintainer: LAN File Transfer
Description: Cross-platform local network file transfer GUI
EOF
  dpkg-deb --build "$DEB_ROOT" "dist/lan-file-transfer_1.0.0_${DEB_ARCH}.deb"
fi

echo "[5/5] Building AppImage (if appimagetool is available)..."
if command -v appimagetool >/dev/null 2>&1; then
  APPDIR="build/AppDir"
  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications"
  cp "$BIN_PATH" "$APPDIR/usr/bin/lan-file-transfer"
  cp packaging/linux/lan-file-transfer.desktop "$APPDIR/lan-file-transfer.desktop"
  cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/lan-file-transfer" "$@"
EOF
  chmod +x "$APPDIR/AppRun"
  # Minimal valid 1x1 PNG icon for AppImage desktop integration
  "$PYTHON_BIN" -c 'import base64; open("build/AppDir/lan-file-transfer.png","wb").write(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))'
  ARCH="$ARCH" appimagetool "$APPDIR" "dist/LANFileTransfer-${ARCH}.AppImage"
fi

echo "[SUCCESS] Linux build artifacts in dist/:"
ls -la dist/
