#!/usr/bin/env bash
# Build "Qave Inventory.app" into dist/.  Pass --install to also copy it to /Applications.
set -euo pipefail
cd "$(dirname "$0")/.."                 # the repo root

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pyinstaller

.venv/bin/pyinstaller --noconfirm --clean --log-level WARN \
    --windowed \
    --name "Qave Inventory" \
    --icon "$PWD/assets/icon.icns" \
    --osx-bundle-identifier com.vitalbio.qave-inventory \
    --add-data "$PWD/assets/icon.png:assets" \
    --add-data "$PWD/CHANGELOG.md:." \
    --paths src \
    --specpath build \
    src/qave_inventory.py

# Stamp the version from src/app_info.py into the app (shown in Finder → Get Info),
# then re-sign, since editing Info.plist invalidates the signature.
VERSION="$(sed -n 's/^APP_VERSION *= *"\([^"]*\)".*/\1/p' src/app_info.py)"
PLIST="dist/Qave Inventory.app/Contents/Info.plist"
for key in CFBundleShortVersionString CFBundleVersion; do
    /usr/libexec/PlistBuddy -c "Set :$key $VERSION" "$PLIST" 2>/dev/null ||
        /usr/libexec/PlistBuddy -c "Add :$key string $VERSION" "$PLIST"
done
codesign --force --deep --sign - "dist/Qave Inventory.app" 2>/dev/null

echo "✓ Built dist/Qave Inventory.app (version $VERSION)"

if [ "${1:-}" = "--install" ]; then
    pkill -f "Qave Inventory.app/Contents/MacOS" 2>/dev/null || true
    rm -rf "/Applications/Qave Inventory.app"
    cp -R "dist/Qave Inventory.app" /Applications/
    echo "✓ Installed to /Applications — open it from Launchpad or Spotlight"
fi
