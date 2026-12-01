"""
Settings: the Google Sheet connection, your name, the low-stock alert level, item
types, and the app version.
"""

from PyQt5.QtWidgets import (
    QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt

from app_info import APP_VERSION, REPO
from data import store
from ui.common import Card, SortItem, _hint, _open_link, _reset_rows, _small_label, make_table
from ui.theme import GREEN, MUTED
from ui.widgets import PageHeader

TRACKING_SHORT = {"serial": "Serial number per unit", "count": "Count only"}


class SettingsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self._new_creds = None
        self._dirty = False                     # unsaved edits: don't overwrite them on sync

        save = QPushButton("Save changes")
        save.setObjectName("primary")
        save.setCursor(Qt.PointingHandCursor)
        save.clicked.connect(self._save)
        self.header = PageHeader("Settings", [save])

        # connection
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://docs.google.com/spreadsheets/d/…")
        self.creds = QLabel()
        self.creds.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.creds.setWordWrap(True)
        pick = QPushButton("Choose key file…")
        pick.clicked.connect(self._pick)
        creds_row = QHBoxLayout()
        creds_row.addWidget(self.creds, 1)
        creds_row.addWidget(pick)
        sync = QPushButton("↻  Sync now")
        sync.clicked.connect(win.sync_now)
        conn = Card("Google Sheet", "Where the inventory is stored and shared", [sync])
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Sheet link", self.url)
        form.addRow("Service account", creds_row)
        form.addRow("", _hint("Leave the link blank to keep data on this computer only. To use a Google "
                              "Sheet, share it with the service-account email above as an Editor."))
        conn.body.addLayout(form)

        # you + alerts
        self.user = QLineEdit()
        self.low = QSpinBox()
        self.low.setRange(0, 9999)
        self.low.setMaximumWidth(120)
        prefs = Card("Preferences")
        pf = QFormLayout()
        pf.setSpacing(10)
        pf.addRow("Your name", self.user)
        pf.addRow("", _hint("Shown next to every change you make."))
        pf.addRow("Low-stock alert at", self.low)
        pf.addRow("", _hint("The default: counted items at or below this quantity show as Low. Any item "
                            "can have its own level instead (Edit → Low-stock alert at)."))
        prefs.body.addLayout(pf)

        # types
        add_type = QPushButton("+  New type")
        add_type.clicked.connect(win.new_type)
        self.types_card = Card("Item types", "How each kind of item is tracked", [add_type])
        self.types = make_table(["Type", "Tracking", "Items"], widths={1: 220, 2: 80}, stretch=(0,),
                                row_height=38)
        self.types.setFixedHeight(260)
        self.types_card.body.addWidget(self.types)
        self.types_card.body.addWidget(_hint("To rename or delete a type, edit the Types tab in the sheet."))

        # about
        about = Card("About")
        ab = QHBoxLayout()
        ab.addWidget(QLabel(f"<b>Qave Inventory</b> v{APP_VERSION}"), 1)
        check = QPushButton("Check for updates")
        check.clicked.connect(lambda: win._check_for_update(manual=True))
        releases = QPushButton("Release notes ↗")
        releases.clicked.connect(lambda: _open_link(f"https://github.com/{REPO}/releases"))
        ab.addWidget(releases)
        ab.addWidget(check)
        about.body.addLayout(ab)
        about.body.addWidget(_small_label(f"Settings and the offline copy live in {store.DATA_DIR}", MUTED, 11))

        inner = QWidget()
        inner.setObjectName("page")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 28)
        lay.setSpacing(16)
        lay.addWidget(self.header)
        for card in (conn, prefs, self.types_card, about):
            card.setMaximumWidth(860)
            lay.addWidget(card)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.url.textEdited.connect(self._edited)
        self.user.textEdited.connect(self._edited)
        self.low.valueChanged.connect(self._edited)
        self._load()

    def _edited(self, *_):
        self._dirty = True

    def _load(self):
        cfg = self.win.cfg
        self.low.blockSignals(True)
        self.url.setText(cfg["sheet_url"])
        self.user.setText(cfg["user_name"])
        self.low.setValue(int(cfg["low_stock"]))
        self.low.blockSignals(False)
        self._dirty = False
        self._show_creds(self._new_creds or store.CREDS_FILE)

    def _show_creds(self, path):
        email = store.service_account_email(path)
        self.creds.setText(f'<span style="color:{GREEN};">✓</span> {email}' if email else "No key file yet")

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "Service account key", "", "JSON key (*.json)")
        if not path:
            return
        if not store.service_account_email(path):
            QMessageBox.warning(self, "Not a key file", "That file doesn't look like a Google service-account key.")
            return
        self._new_creds = path
        self._dirty = True
        self._show_creds(path)

    def _save(self):
        cfg = dict(self.win.cfg, sheet_url=self.url.text().strip(),
                   user_name=self.user.text().strip() or store.DEFAULTS["user_name"],
                   low_stock=self.low.value())
        creds, self._new_creds = self._new_creds, None
        self._dirty = False
        self.win.apply_settings(cfg, creds)

    def refresh(self):
        if not self._dirty:
            self._load()
        counts = {}
        for it in self.win.items:
            counts[(it.get("type") or "").lower()] = counts.get((it.get("type") or "").lower(), 0) + 1
        _reset_rows(self.types, len(self.win.types))
        for r, t in enumerate(self.win.types):
            n = counts.get(t["name"].lower(), 0)
            cells = (SortItem(t["name"]), SortItem(TRACKING_SHORT.get(t["tracking"], t["tracking"])),
                     SortItem(str(n), n))
            for c, cell in enumerate(cells):
                self.types.setItem(r, c, cell)
        self.types.setSortingEnabled(True)
