#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.1.0}"
ARCH="${2:-$(dpkg --print-architecture 2>/dev/null || echo amd64)}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
BIN_PATH="$CLI_DIR/dist/dubant"
OUT_DIR="$CLI_DIR/dist"
PKG_NAME="dubant_${VERSION}_${ARCH}"
STAGING="$CLI_DIR/build/deb_${PKG_NAME}"

if [[ ! -x "$BIN_PATH" ]]; then
  echo "Error: Standalone binary not found at $BIN_PATH. Run python3 scripts/build_binary.py first." >&2
  exit 1
fi

rm -rf "$STAGING"
mkdir -p "$STAGING/DEBIAN" "$STAGING/usr/local/bin"
cp "$BIN_PATH" "$STAGING/usr/local/bin/dubant"
chmod 0755 "$STAGING/usr/local/bin/dubant"

cat > "$STAGING/DEBIAN/control" <<EOF
Package: dubant
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: dkworks108 <dkworks108@gmail.com>
Homepage: https://github.com/dkworks108/DU-UI
Description: Zero-config localhost & terminal controller for ESP32 robots (Non-Commercial)
 DU UI (dubant) discovers ESP32 robots running DU_UI firmware over Wi-Fi
 via mDNS or subnet scan and renders a localhost web dashboard or Textual TUI.
 Licensed under PolyForm Noncommercial License 1.0.0.
EOF

dpkg-deb --build --root-owner-group "$STAGING" "$OUT_DIR/${PKG_NAME}.deb"
echo "Built: $OUT_DIR/${PKG_NAME}.deb"

