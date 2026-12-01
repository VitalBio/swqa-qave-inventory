"""
Orders: what's been ordered, by whom, and where from. Mark received to add the stock.
"""

from PyQt5.QtWidgets import QButtonGroup, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget
from PyQt5.QtCore import Qt

from ui.common import (Card, SortItem, _ago, _link_label, _open_link, _reselect, _reset_rows,
                       _selected_row_id, make_table, pill_cell)
from ui.widgets import PageHeader

SHOW = [("ordered", "Open"), ("received", "Received"), ("cancelled", "Cancelled"), (None, "All")]
STATUS_PILL = {"ordered": ("On order", "info"), "received": ("Received", "ok"),
               "cancelled": ("Cancelled", "neutral")}


class OrdersPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.show_status = "ordered"

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("🔍  Search items, notes, links…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        new = QPushButton("+  New order")
        new.setObjectName("primary")
        new.setCursor(Qt.PointingHandCursor)
        new.clicked.connect(lambda: win.order())
        self.header = PageHeader("Orders", [self.search, new])

        chips = QHBoxLayout()
        chips.setSpacing(6)
        group = QButtonGroup(self)
        self.chips = {}
        for key, label in SHOW:
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=0, k=key: self._show(k))
            group.addButton(b)
            self.chips[key] = (b, label)
            chips.addWidget(b)
        chips.addStretch(1)
        self.chips["ordered"][0].setChecked(True)

        receive = QPushButton("✓  Mark received…")
        receive.setObjectName("primary")
        receive.clicked.connect(lambda: self._with_selected(self.win.receive_order))
        link = QPushButton("Open link ↗")
        link.clicked.connect(lambda: self._with_selected(lambda o: _open_link(o["link"])))
        cancel = QPushButton("Cancel order")
        cancel.setObjectName("danger")
        cancel.clicked.connect(lambda: self._with_selected(self.win.cancel_order))
        self.card = Card("Orders", "", [cancel, link, receive], margins=(18, 16, 18, 10))
        self.table = make_table(["Item", "Qty", "Status", "Ordered", "By", "Order from", "Note"],
                                widths={1: 60, 2: 120, 3: 120, 4: 120, 5: 170}, stretch=(0, 6),
                                sort_col=3, sort_order=Qt.DescendingOrder)
        self.table.doubleClicked.connect(lambda *_: self._with_selected(self.win.receive_order))
        self.card.body.addWidget(self.table, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)
        lay.addWidget(self.header)
        lay.addLayout(chips)
        lay.addWidget(self.card, 1)

    def _show(self, key):
        self.show_status = key
        self.refresh()

    def _with_selected(self, fn):
        order_id = _selected_row_id(self.table)
        o = next((o for o in self.win.orders if o["id"] == order_id), None)
        if o is None:
            self.win.toast.show_message("Select an order first.")
            return
        if fn != _open_link and o["status"] != "ordered" and fn in (self.win.receive_order, self.win.cancel_order):
            self.win.toast.show_message(f'That order was already {o["status"]}.')
            return
        fn(o)

    def refresh(self, *_):
        orders = self.win.orders
        for key, (b, label) in self.chips.items():
            n = sum(1 for o in orders if key is None or o["status"] == key)
            b.setText(f"{label}  {n}")
        query = self.search.text().strip().lower()
        shown = [o for o in orders
                 if (self.show_status is None or o["status"] == self.show_status)
                 and (not query or any(query in str(o.get(k) or "").lower()
                                       for k in ("item", "note", "link", "ordered_by")))]
        open_ = [o for o in orders if o["status"] == "ordered"]
        self.card.subtitle.setText(f'{len(open_)} open · {sum(o["qty"] for o in open_)} units on the way'
                                   if open_ else "Nothing on order right now.")
        keep = _selected_row_id(self.table)
        _reset_rows(self.table, len(shown))
        for r, o in enumerate(shown):
            item = SortItem(o["item"])
            item.setData(Qt.UserRole, o["id"])
            f = item.font()
            f.setWeight(600)
            item.setFont(f)
            qty = SortItem(str(o["qty"]), o["qty"])
            qty.setTextAlignment(Qt.AlignCenter)
            label, kind = STATUS_PILL.get(o["status"], (o["status"], "neutral"))
            status = SortItem("", ({"ordered": 0, "received": 1}.get(o["status"], 2), o.get("ordered_at", "")))
            when = SortItem(_ago(o.get("ordered_at", "")), o.get("ordered_at", ""))
            when.setToolTip(o.get("ordered_at", ""))
            by = SortItem(o.get("ordered_by", ""))
            by.setForeground(Qt.gray)
            link = SortItem("", (o.get("link") or "~").lower())
            note = SortItem(o.get("note", ""))
            note.setToolTip(o.get("note", ""))
            for c, cell in enumerate((item, qty, status, when, by, link, note)):
                self.table.setItem(r, c, cell)
            pc = pill_cell(label, kind)
            if o["status"] != "ordered" and o.get("received_at"):
                pc.setToolTip(f'{o["status"]} {o["received_at"]} by {o.get("received_by", "")}')
            self.table.setCellWidget(r, 2, pc)
            self.table.setCellWidget(r, 5, _link_label(o.get("link", "")))
        self.table.setSortingEnabled(True)
        _reselect(self.table, keep)
        if not shown:
            self.card.subtitle.setText(self.card.subtitle.text() + "  ·  no orders match")
