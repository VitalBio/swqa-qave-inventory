"""
The app's name, version and where its releases live.

Bump APP_VERSION for each release, then push a matching tag (v2.0.0); the release
build checks that they match.
"""

APP_TITLE   = "Qave Inventory"
APP_VERSION = "2.0.0"         # bump this for each release, then push a matching tag (v2.0.0)
REFRESH_MS  = 60_000          # pull changes from the sheet every minute
REPO        = "shivthakar-vital/qave-inventory"
INSTALL_CMD = f"curl -fsSL https://raw.githubusercontent.com/{REPO}/main/install.sh | bash"
