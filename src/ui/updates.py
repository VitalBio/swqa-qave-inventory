"""
Over-the-air updates: find newer releases on GitHub, offer them with their release
notes, and show "What's new" the first time a new version opens.
"""

import os, re, sys

from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from app_info import APP_VERSION, REPO
from ui.common import _version_tuple
from ui.theme import MUTED

RELEASES_URL = f"https://github.com/{REPO}/releases"
SNOOZE_HOURS = 4                 # "Ask me later" waits this long before asking again


def _strip_footer(body):
    """Release bodies end with an install footer after a "---" line; the app doesn't need it."""
    return re.split(r"\n-{3,}\s*\n", (body or "").strip(), maxsplit=1)[0].strip()


def fetch_update():
    """(newest tag, release notes in Markdown for every version newer than this one).
    Runs on a worker thread. Notes are "" when only the tag could be found."""
    import requests          # bundles its own certificates, unlike urllib in the built app
    mine = _version_tuple(APP_VERSION)
    try:
        r = requests.get(f"https://api.github.com/repos/{REPO}/releases",
                         params={"per_page": 30},
                         headers={"Accept": "application/vnd.github+json"}, timeout=8)
        r.raise_for_status()
        newer = [rel for rel in r.json()
                 if not rel.get("draft") and not rel.get("prerelease")
                 and _version_tuple(rel.get("tag_name", "")) > mine]
        if not newer:
            return f"v{APP_VERSION}", ""
        newer.sort(key=lambda rel: _version_tuple(rel["tag_name"]), reverse=True)
        notes = "\n\n".join(f"## {rel['tag_name']}\n\n{_strip_footer(rel.get('body'))}" for rel in newer)
        return newer[0]["tag_name"], notes
    except Exception:
        # GitHub's API allows 60 checks an hour per network; the release page has
        # no such limit, and redirects to …/releases/tag/vX.Y.Z
        r = requests.head(f"{RELEASES_URL}/latest", allow_redirects=True, timeout=8)
        r.raise_for_status()
        tag = r.url.rstrip("/").rsplit("/", 1)[-1]
        if not _version_tuple(tag):
            raise RuntimeError("no release found")
        return tag, ""


def _changelog_path():
    roots = [getattr(sys, "_MEIPASS", ""),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")]
    for root in roots:
        path = os.path.join(root, "CHANGELOG.md")
        if root and os.path.exists(path):
            return path
    return ""


def changelog_since(seen):
    """The CHANGELOG.md sections newer than version `seen`, up to this version (bundled in the app).
    With no `seen`, just this version's section."""
    path = _changelog_path()
    if not path:
        return ""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    high = _version_tuple(APP_VERSION)
    low = _version_tuple(seen) if seen else tuple(high[:-1]) + (high[-1] - 1,)
    parts = re.split(r"(?m)^(## v[0-9][^\n]*)\n", text)
    out = []
    for i in range(1, len(parts) - 1, 2):
        v = _version_tuple(parts[i][3:].strip())
        if low < v <= high:
            out.append(f"{parts[i]}\n{parts[i + 1].strip()}")
    return "\n\n".join(out)


class UpdateDialog(QDialog):
    """Offers an update (Update now / Ask me later), or shows what's new after one."""

    def __init__(self, parent, notes, tag=None):
        super().__init__(parent)
        offering = tag is not None
        self.setWindowTitle("Update available" if offering else "What's new")
        self.resize(560, 520)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        root.setSpacing(10)

        title = QLabel(f"Qave Inventory {tag} is available" if offering
                       else f"Qave Inventory was updated to v{APP_VERSION}")
        title.setStyleSheet("font-size:17px; font-weight:600;")
        root.addWidget(title)
        sub = QLabel(f"You have v{APP_VERSION}. Updating takes about a minute: the app closes, "
                     "updates and reopens by itself. Your settings and the inventory data aren't affected."
                     if offering else "Here's what changed.")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color:{MUTED};")
        root.addWidget(sub)

        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setStyleSheet("QTextBrowser { background:#FFFFFF; border:1px solid #E7E5E0;"
                                 " border-radius:10px; padding:10px; }")
        self.notes.setMarkdown(notes or f"The release notes are on [GitHub]({RELEASES_URL}).")
        root.addWidget(self.notes, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        if offering:
            later = QPushButton("Ask me later")
            later.clicked.connect(self.reject)
            row.addWidget(later)
            ok = QPushButton("Update now")
        else:
            ok = QPushButton("OK")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        root.addLayout(row)
