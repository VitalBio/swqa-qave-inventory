#!/bin/bash
# Installs or updates The Armoury on this Mac. Run in Terminal:
#   curl -fsSL https://raw.githubusercontent.com/VitalBio/swqa-qave-inventory/main/install.sh | bash
set -euo pipefail

LATEST="https://github.com/VitalBio/swqa-qave-inventory/releases/latest/download"
URL="${QAVE_ZIP_URL:-$LATEST/The-Armoury-mac.zip}"
OLD_APPS=("Qave Inventory.app")           # earlier names of the app, removed when updating
DEST="${QAVE_INSTALL_DIR:-/Applications}"

if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" != "1" ]; then
    echo "Sorry, The Armoury needs a Mac with Apple Silicon (M1 or newer)."
    exit 1
fi
if [ ! -w "$DEST" ]; then                 # not an admin: install just for this user
    DEST="$HOME/Applications"
    mkdir -p "$DEST"
fi

echo "Downloading The Armoury…"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if ! curl -fL --progress-bar "$URL" -o "$TMP/app.zip"; then
    # releases before the rename were published as Qave-Inventory-mac.zip
    curl -fL --progress-bar "$LATEST/Qave-Inventory-mac.zip" -o "$TMP/app.zip"
fi
ditto -x -k "$TMP/app.zip" "$TMP/unzipped"
APP="$(cd "$TMP/unzipped" && ls -d *.app | head -n 1)"
mv "$TMP/unzipped/$APP" "$TMP/"

for old in "$APP" "${OLD_APPS[@]}"; do                 # close it if it's running (update)
    pkill -f "$old/Contents/MacOS" 2>/dev/null || true
done
for old in "${OLD_APPS[@]}"; do
    [ "$old" = "$APP" ] && continue
    rm -rf "/Applications/$old" "$HOME/Applications/$old" 2>/dev/null || true
done
rm -rf "${DEST:?}/$APP"
mv "$TMP/$APP" "$DEST/"
xattr -dr com.apple.quarantine "$DEST/$APP" 2>/dev/null || true

echo "✓ Installed ${APP%.app} in $DEST. Opening it now…"
open "$DEST/$APP"
