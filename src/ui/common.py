"""
Small building blocks shared by every page and dialog: background tasks, sortable
table cells, status pills, cards, links, and time formatting.
"""

import re
from collections import Counter
from datetime import datetime

from PyQt5.QtWidgets import (
    QComboBox, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt, QObject, QRunnable, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices

from data import store
from ui.theme import ACCENT, INK, MUTED, PILLS

NO_PLACE = "(no note)"
STATUS_RANK = {s: i for i, s in enumerate(store.STATUSES)}


# ── text ──────────────────────────────────────────────────────────────────────

def _small_label(text, color=MUTED, size=11):
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:{color}; font-size:{size}px;")
    return lbl

def _title(text, size=15):
    lbl = QLabel(text)
    lbl.setStyleSheet(f"font-size:{size}px; font-weight:600; color:{INK};")
    return lbl

def _ago(ts):
    try:
        t = datetime.strptime(ts, store.TIME_FMT)
    except (TypeError, ValueError):
        return ts or ""
    mins = int((datetime.now() - t).total_seconds() // 60)
    if mins < 1:        return "just now"
    if mins < 60:       return f"{mins}m ago"
    if mins < 60 * 24:  return f"{mins // 60}h ago"
    if mins < 60 * 24 * 7: return f"{mins // (60 * 24)}d ago"
    return t.strftime("%b %d")

def _days_since(ts):
    try:
        return (datetime.now() - datetime.strptime(ts, store.TIME_FMT)).days
    except (TypeError, ValueError):
        return 0

def _unit_summary(units):
    """e.g. "2 working · 1 in repairs" (known statuses first)."""
    counts = Counter(u["status"] for u in units)
    order = store.STATUSES + sorted(set(counts) - set(store.STATUSES))
    return " · ".join(f"{counts[s]} {s}" for s in order if counts[s])

def _natural(text):
    """Sort key that orders numbers numerically: HT-2 before HT-10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", (text or "").lower())]

def _version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])

def _initials(name):
    parts = [p for p in re.split(r"[\s._-]+", name or "") if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


# ── background work ───────────────────────────────────────────────────────────
# Google Sheets calls take a moment, so they run off the UI thread.

class _TaskSignals(QObject):
    done   = pyqtSignal(object)
    failed = pyqtSignal(object)

class _Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.setAutoDelete(False)
        self.fn = fn
        self.signals = _TaskSignals()

    def run(self):
        try:
            result = self.fn()
        except Exception as exc:
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(result)


# ── tables ────────────────────────────────────────────────────────────────────

class SortItem(QTableWidgetItem):
    """A table cell that sorts by `key` (numbers, timestamps, urgency) rather than its text."""

    def __init__(self, text="", key=None):
        super().__init__(text)
        self.key = _natural(text) if key is None else key

    def __lt__(self, other):
        other_key = getattr(other, "key", _natural(other.text()))
        try:
            return self.key < other_key
        except TypeError:
            return str(self.key) < str(other_key)

def make_table(headers, widths=None, stretch=(0,), sort_col=0, sort_order=Qt.AscendingOrder,
               row_height=44):
    """A sortable, read-only, single-selection table in the app's style.
    widths: {column: px} for fixed columns; stretch: columns that take the spare room."""
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels([h.upper() for h in headers])
    hdr = t.horizontalHeader()
    hdr.setHighlightSections(False)
    hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for col in range(len(headers)):
        hdr.setSectionResizeMode(col, QHeaderView.ResizeToContents)
    for col in stretch:
        hdr.setSectionResizeMode(col, QHeaderView.Stretch)
    for col, width in (widths or {}).items():
        hdr.setSectionResizeMode(col, QHeaderView.Fixed)
        t.setColumnWidth(col, width)
    hdr.setMinimumSectionSize(50)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(row_height)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setSelectionMode(QTableWidget.SingleSelection)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.setFocusPolicy(Qt.NoFocus)
    t.setFrameShape(QFrame.NoFrame)
    t.setSortingEnabled(True)
    t.sortByColumn(sort_col, sort_order)
    return t

def _selected_row_id(table):
    row = table.currentRow()
    cell = table.item(row, 0) if row >= 0 else None
    return cell.data(Qt.UserRole) if cell else None

def _reset_rows(table, n):
    """Empty the table (hiding old dropdowns/links at once) and size it for n new rows."""
    table.setSortingEnabled(False)          # fill first, then sort by the chosen column
    for r in range(table.rowCount()):
        for c in range(table.columnCount()):
            w = table.cellWidget(r, c)
            if w is not None:
                w.hide()
                table.removeCellWidget(r, c)
    table.setRowCount(0)
    table.setRowCount(n)

def _reselect(table, row_id):
    for r in range(table.rowCount()):
        cell = table.item(r, 0)
        if cell and cell.data(Qt.UserRole) == row_id:
            table.selectRow(r)
            return True
    return False

def _search_box(placeholder, on_change):
    box = QLineEdit()
    box.setPlaceholderText(placeholder)
    box.setClearButtonEnabled(True)
    box.textChanged.connect(on_change)
    return box

def _filter_combo(options, on_change):
    """options: [(label, value), …]"""
    combo = QComboBox()
    for label, value in options:
        combo.addItem(label, value)
    combo.currentIndexChanged.connect(on_change)
    return combo


# ── pills, cards, links ───────────────────────────────────────────────────────

def pill(text, kind="neutral", size=11):
    """A rounded status label, e.g. ● Healthy."""
    bg, fg = PILLS.get(kind, PILLS["neutral"])
    lbl = QLabel(text)
    lbl.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:10px; padding:3px 9px; "
                      f"font-size:{size}px; font-weight:600;")
    lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return lbl

def pill_cell(text, kind="neutral", align=Qt.AlignLeft):
    """A pill sized for a table cell."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(8, 0, 8, 0)
    lay.setAlignment(Qt.AlignVCenter)
    p = pill(text, kind)
    if align == Qt.AlignLeft:
        lay.addWidget(p)
        lay.addStretch(1)
    else:
        lay.addStretch(1)
        lay.addWidget(p)
        lay.addStretch(1)
    return box

def item_cell(name, sub=""):
    """A table cell with the name in bold and a muted line under it (like "Ceramic dripper / FD-DRP-WHT")."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(10, 4, 8, 4)
    lay.setSpacing(0)
    lay.setAlignment(Qt.AlignVCenter)
    top = QLabel(name)
    top.setStyleSheet(f"font-weight:600; color:{INK}; font-size:13px;")
    top.setToolTip(name)
    lay.addWidget(top)
    if sub:
        lay.addWidget(_small_label(sub, MUTED, 11))
    return box

class Card(QFrame):
    """A white rounded panel with an optional title row: title, subtitle, and widgets on the right."""

    def __init__(self, title=None, subtitle=None, right=(), margins=(18, 16, 18, 16)):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(10)
        if title:
            head = QHBoxLayout()
            text = QVBoxLayout()
            text.setSpacing(2)
            self.title = _title(title)
            text.addWidget(self.title)
            if subtitle is not None:
                self.subtitle = _small_label(subtitle, MUTED, 12)
                text.addWidget(self.subtitle)
            head.addLayout(text, 1)
            for w in right:
                head.addWidget(w, 0, Qt.AlignTop)
            self.body.addLayout(head)

def hline():
    line = QFrame()
    line.setObjectName("hline")
    return line

def _open_link(url):
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    if url:
        QDesktopServices.openUrl(QUrl(url))

def _link_label(url, padding=10):
    """A clickable, shortened link for a table cell or panel."""
    lbl = QLabel()
    if (url or "").strip():
        full = url if "://" in url else "https://" + url
        short = QUrl(full).host().removeprefix("www.") or url
        lbl.setText(f'<a href="{full}" style="color:{ACCENT}; text-decoration:none;">{short} ↗</a>')
        lbl.setToolTip(url)
        lbl.setOpenExternalLinks(True)
    lbl.setStyleSheet(f"padding-left:{padding}px;")
    return lbl


# ── dialogs ───────────────────────────────────────────────────────────────────

def _form_dialog(dlg, rows, ok_text="OK", danger=False):
    """Lay out a simple dialog: form rows, then OK / Cancel."""
    form = QFormLayout()
    form.setSpacing(10)
    for label, widget in rows:
        form.addRow(label, widget)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    ok = buttons.button(QDialogButtonBox.Ok)
    ok.setText(ok_text)
    ok.setObjectName("danger" if danger else "primary")
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(20, 18, 20, 16)
    root.setSpacing(14)
    root.addLayout(form)
    root.addWidget(buttons)

def _hint(text):
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:{MUTED}; font-size:11px;")
    lbl.setWordWrap(True)
    return lbl

