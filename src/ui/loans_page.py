"""
Loans: everything checked out — serial units, counted items, disc batches — where it
is, since when, and who loaned it. Places on the left; return from the table.
"""

from collections import Counter

from PyQt5.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor

from ui.common import (Card, SortItem, _ago, _days_since, _reselect, _reset_rows, _selected_row_id,
                       _small_label, make_table, pill_cell)
from ui.theme import BLUE, MUTED
from ui.overview_page import LONG_LOAN_DAYS, loan_rows
from ui.widgets import PageHeader


class LoansPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.place = None

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("🔍  Search items, serial numbers, places, people…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        out = QPushButton("−  Check out an item")
        out.setObjectName("primary")
        out.setCursor(Qt.PointingHandCursor)
        out.clicked.connect(self._check_out)
        self.header = PageHeader("Loans", [self.search, out])

        # places list
        self.places_card = Card("Places", "Click one to filter")
        self.places_box = QVBoxLayout()
        self.places_box.setSpacing(4)
        self.places_card.body.addLayout(self.places_box)
        self.places_card.body.addStretch(1)
        self.places_card.setFixedWidth(260)

        # table
        ret = QPushButton("↩  Return…")
        ret.setObjectName("primary")
        ret.clicked.connect(self._return)
        self.table_card = Card("On loan", "", [ret], margins=(18, 16, 18, 10))
        self.table = make_table(["Item", "Serial / batch", "Qty", "Where", "Since", "Loaned by", ""],
                                widths={1: 190, 2: 60, 4: 110, 5: 120, 6: 110}, stretch=(0, 3), sort_col=3)
        self.table.doubleClicked.connect(self._return)
        self.table_card.body.addWidget(self.table, 1)

        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(self.places_card)
        row.addWidget(self.table_card, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(16)
        lay.addWidget(self.header)
        lay.addLayout(row, 1)

    def _check_out(self):
        self.win.show_page("stock")
        self.win.toast.show_message("Pick an item, then use − Check out in its panel.")

    def _place_button(self, label, n, place):
        b = QPushButton(f"{label}")
        b.setCheckable(True)
        b.setChecked(place == self.place)
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet("QPushButton { text-align:left; border:none; border-radius:8px; padding:8px 10px; "
                        "background:transparent; } QPushButton:hover { background:#F4F3EF; } "
                        "QPushButton:checked { background:#E3F1EA; font-weight:600; }")
        lay = QHBoxLayout(b)
        lay.setContentsMargins(0, 0, 10, 0)
        lay.addStretch(1)
        lay.addWidget(_small_label(str(n), MUTED, 12))
        b.clicked.connect(lambda: self._pick_place(place))
        return b

    def _pick_place(self, place):
        self.place = place
        self.refresh()

    def refresh(self, *_):
        rows = loan_rows(self.win)
        places = Counter()
        for r in rows:
            places[r["where"]] += r["qty"]
        if self.place not in places:
            self.place = None
        while self.places_box.count():
            w = self.places_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.places_box.addWidget(self._place_button("All places", sum(places.values()), None))
        for place, n in sorted(places.items(), key=lambda kv: (-kv[1], kv[0].lower())):
            self.places_box.addWidget(self._place_button(place, n, place))

        query = self.search.text().strip().lower()
        shown = [r for r in rows
                 if (self.place is None or r["where"] == self.place)
                 and (not query or any(query in (r[k] or "").lower() for k in ("item", "what", "where", "by")))]
        total = sum(r["qty"] for r in rows)
        self.table_card.subtitle.setText(f"{total} on loan in {len(places)} place(s)" if rows
                                         else "Nothing is on loan.")
        keep = _selected_row_id(self.table)
        _reset_rows(self.table, len(shown))
        for i, r in enumerate(shown):
            item = SortItem(r["item"])
            item.setData(Qt.UserRole, r["key"])
            item.setData(Qt.UserRole + 1, r["item_id"])
            f = item.font()
            f.setWeight(600)
            item.setFont(f)
            qty = SortItem(str(r["qty"]), r["qty"])
            qty.setTextAlignment(Qt.AlignCenter)
            where = SortItem(r["where"])
            where.setForeground(QColor(BLUE))
            where.setToolTip(r["where"])
            since = SortItem(_ago(r["since"]), r["since"])
            since.setToolTip(r["since"])
            by = SortItem(r["by"])
            by.setForeground(Qt.gray)
            days = _days_since(r["since"])
            for c, cell in enumerate((item, SortItem(r["what"]), qty, where, since, by, SortItem("", days))):
                self.table.setItem(i, c, cell)
            if days > LONG_LOAN_DAYS:
                self.table.setCellWidget(i, 6, pill_cell(f"{days} days", "low"))
        self.table.setSortingEnabled(True)
        _reselect(self.table, keep)

    def _return(self, *_):
        row = self.table.currentRow()
        cell = self.table.item(row, 0) if row >= 0 else None
        if cell is None:
            self.win.toast.show_message("Select a loan first.")
            return
        kind, _, row_id = cell.data(Qt.UserRole).partition(":")
        if kind == "unit":
            self.win.return_unit(cell.data(Qt.UserRole + 1), row_id)
        else:
            self.win.return_loan(row_id)
