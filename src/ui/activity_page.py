"""
Activity: the change log — every check out, return, restock, removal, order and edit.
"""

from PyQt5.QtWidgets import QButtonGroup, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor

from ui.common import Card, SortItem, _ago, _reset_rows, make_table
from ui.theme import PILLS
from ui.widgets import PageHeader

# filter → which log actions it covers
GROUPS = [("all", "All", None),
          ("loans", "Loans && returns", {"loan", "return", "check out"}),
          ("stock", "Restock && remove", {"restock", "remove", "remove unit", "add batch", "add unit",
                                         "convert batch"}),
          ("orders", "Orders", {"order", "received", "cancel order"}),
          ("edits", "Edits", {"add", "edit", "edit unit", "add type", "import", "rename"})]
ACTION_PILL = {"loan": "info", "check out": "info", "return": "ok", "restock": "ok", "received": "ok", "remove": "out",
               "remove unit": "out", "order": "neutral", "cancel order": "neutral"}


class ActivityPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.group = "all"

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("🔍  Search items, people, notes…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.header = PageHeader("Activity", [self.search])

        chips = QHBoxLayout()
        chips.setSpacing(6)
        group = QButtonGroup(self)
        self.chips = {}
        for key, label, _ in GROUPS:
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=0, k=key: self._pick(k))
            group.addButton(b)
            self.chips[key] = b
            chips.addWidget(b)
        chips.addStretch(1)
        self.chips["all"].setChecked(True)

        self.card = Card("Change log", "", margins=(18, 16, 18, 10))
        self.table = make_table(["When", "Who", "Action", "Item", "Change", "Qty after", "Note"],
                                widths={0: 130, 1: 120, 2: 130, 4: 200, 5: 80}, stretch=(3, 6),
                                sort_col=0, sort_order=Qt.DescendingOrder, row_height=38)
        self.card.body.addWidget(self.table, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)
        lay.addWidget(self.header)
        lay.addLayout(chips)
        lay.addWidget(self.card, 1)

    def _pick(self, key):
        self.group = key
        self.refresh()

    def refresh(self, *_):
        actions = dict((k, a) for k, _, a in GROUPS)[self.group]
        query = self.search.text().strip().lower()
        rows = [r for r in self.win.log
                if (actions is None or r.get("action") in actions)
                and (not query or any(query in (r.get(k) or "").lower()
                                      for k in ("item", "user", "note", "change", "action")))]
        self.card.subtitle.setText(f"{len(rows)} of {len(self.win.log)} entries"
                                   + (" (the latest are kept in the app; the sheet's Log tab has them all)"
                                      if len(self.win.log) >= 2000 else ""))
        _reset_rows(self.table, len(rows))
        for i, r in enumerate(rows):
            ts = r.get("timestamp", "")
            when = SortItem(_ago(ts), ts)
            when.setToolTip(ts)
            who = SortItem(r.get("user", ""))
            who.setForeground(Qt.gray)
            action = SortItem(r.get("action", ""))
            action.setForeground(QColor(PILLS[ACTION_PILL.get(r.get("action"), "neutral")][1]))
            f = action.font()
            f.setWeight(600)
            action.setFont(f)
            item = SortItem(r.get("item", ""))
            item.setToolTip(r.get("item", ""))
            change = SortItem(r.get("change", ""))
            change.setToolTip(r.get("change", ""))
            try:
                after_key = float(r.get("qty_after") or 0)
            except ValueError:
                after_key = 0
            after = SortItem(r.get("qty_after", ""), after_key)
            after.setTextAlignment(Qt.AlignCenter)
            note = SortItem(r.get("note", ""))
            note.setToolTip(r.get("note", ""))
            for c, cell in enumerate((when, who, action, item, change, after, note)):
                self.table.setItem(i, c, cell)
        self.table.setSortingEnabled(True)
