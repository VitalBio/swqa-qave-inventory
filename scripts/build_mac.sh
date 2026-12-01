#!/usr/bin/env bash
# Build "The Armoury.app" into dist/.  Pass --install to also copy it to /Applications.
set -euo pipefail
cd "$(dirname "$0")/.."                 # the repo root

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pyinstaller

.venv/bin/pyinstaller --noconfirm --clean --log-level WARN \
    --windowed \
    --name "The Armoury" \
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
PLIST="dist/The Armoury.app/Contents/Info.plist"
for key in CFBundleShortVersionString CFBundleVersion; do
    /usr/libexec/PlistBuddy -c "Set :$key $VERSION" "$PLIST" 2>/dev/null ||
        /usr/libexec/PlistBuddy -c "Add :$key string $VERSION" "$PLIST"
done
codesign --force --deep --sign - "dist/The Armoury.app" 2>/dev/null

echo "✓ Built dist/The Armoury.app (version $VERSION)"

if [ "${1:-}" = "--install" ]; then
    pkill -f "The Armoury.app/Contents/MacOS" 2>/dev/null || true
    rm -rf "/Applications/The Armoury.app"
    cp -R "dist/The Armoury.app" /Applications/
    echo "✓ Installed to /Applications — open it from Launchpad or Spotlight"
fi
