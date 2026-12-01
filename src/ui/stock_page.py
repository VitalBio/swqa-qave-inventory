"""
Stock: every item, filterable by status and type. Selecting an item opens its detail
panel on the right — the one place for its actions, units or batches, loans and history.
"""

from PyQt5.QtWidgets import (
    QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSplitter, QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor

from ui.common import (Card, SortItem, _ago, _link_label, _natural, _reselect, _reset_rows,
                       _selected_row_id, _small_label, hline, item_cell, make_table, pill, pill_cell)


def _bold(font):
    font.setWeight(600)
    return font
from ui.theme import BLUE, INK, LEVEL_PILL, MUTED, SUBTLE, UNIT_PILL
from ui.widgets import PageHeader

FILTERS = [("all", "All"), ("low", "Low"), ("out", "Out of stock"), ("repair", "Needs repair"),
           ("loaned", "On loan"), ("ordered", "On order")]


class ItemPanel(QFrame):
    """Everything about one item, and everything you can do with it."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("card")
        self.setMinimumWidth(340)
        self.setMaximumWidth(440)
        self.item_id = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.inner = QWidget()
        self.lay = QVBoxLayout(self.inner)
        self.lay.setContentsMargins(20, 18, 20, 18)
        self.lay.setSpacing(12)
        scroll.setWidget(self.inner)
        outer.addWidget(scroll)
        self.show_item(None)

    def _clear(self):
        def wipe(layout):
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().hide()                # gone now, deleted later
                    item.widget().deleteLater()
                elif item.layout():
                    wipe(item.layout())
        wipe(self.lay)

    def _button(self, text, fn, primary=False, danger=False):
        b = QPushButton(text)
        b.setCursor(Qt.PointingHandCursor)
        if primary:
            b.setObjectName("primary")
        elif danger:
            b.setObjectName("danger")
        b.clicked.connect(fn)
        return b

    def _section(self, title, right=None):
        row = QHBoxLayout()
        row.addWidget(_small_label(title.upper(), MUTED, 11))
        row.addStretch(1)
        if right:
            row.addWidget(right)
        self.lay.addSpacing(6)
        self.lay.addLayout(row)

    def show_item(self, item_id):
        self.item_id = item_id
        self._clear()
        win = self.win
        it = win.item(item_id) if item_id else None
        if it is None:
            self.lay.addStretch(1)
            msg = _small_label("Select an item to see its details\nand everything you can do with it.",
                               MUTED, 13)
            msg.setAlignment(Qt.AlignCenter)
            self.lay.addWidget(msg)
            self.lay.addStretch(2)
            return
        mode, level = win._mode(it), win._level(it)
        label, detail = win._status(it)

        # title
        name = QLabel(it["name"])
        name.setWordWrap(True)
        name.setStyleSheet(f"font-size:20px; font-weight:700; color:{INK};")
        self.lay.addWidget(name)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        tags.addWidget(pill(f"● {label}", LEVEL_PILL[level]))
        if it.get("type"):
            tags.addWidget(pill(it["type"], "neutral"))
        tags.addWidget(_small_label({"serial": "by serial number", "batch": "in batches",
                                     "count": "counted"}[mode], MUTED, 12))
        tags.addStretch(1)
        edit = QPushButton("Edit")
        edit.setObjectName("link")
        edit.clicked.connect(lambda: win.edit(it))
        tags.addWidget(edit)
        self.lay.addLayout(tags)
        self.lay.addWidget(_small_label(detail, SUBTLE, 12))

        # numbers
        stats = QHBoxLayout()
        stats.setSpacing(8)
        for title, value, color in (("In stock", win._in_stock(it), INK), ("On loan", win._on_loan(it), BLUE),
                                    ("On order", win._on_order(it), SUBTLE)):
            box = QFrame()
            box.setStyleSheet("QFrame { background:#F7F6F2; border-radius:10px; }")
            b = QVBoxLayout(box)
            b.setContentsMargins(12, 8, 12, 8)
            b.setSpacing(0)
            b.addWidget(_small_label(title, MUTED, 11))
            v = QLabel(str(value))
            v.setStyleSheet(f"font-size:22px; font-weight:700; color:{color};")
            b.addWidget(v)
            stats.addWidget(box)
        self.lay.addLayout(stats)

        # actions
        grid = QGridLayout()
        grid.setSpacing(8)
        grid.addWidget(self._button("−  Check out", lambda: win.checkout(it), primary=True), 0, 0)
        grid.addWidget(self._button("↩  Return", lambda: win.return_item(it)), 0, 1)
        grid.addWidget(self._button("+  Restock", lambda: win.restock(it)), 1, 0)
        grid.addWidget(self._button("−  Remove", lambda: win.remove_stock(it)), 1, 1)
        grid.addWidget(self._button("▣  Order", lambda: win.order(it)), 2, 0)
        if mode != "count":
            grid.addWidget(self._button("Batches…" if mode == "batch" else "Serial numbers…",
                                        lambda: win.open_units(it)), 2, 1)
        self.lay.addLayout(grid)

        # order link
        link = it.get("order_link", "")
        row = QHBoxLayout()
        row.addWidget(_small_label("Order from", MUTED, 12))
        if link:
            row.addWidget(_link_label(link, padding=4))
        else:
            add = QPushButton("Add a link")
            add.setObjectName("link")
            add.clicked.connect(lambda: win.edit(it))
            row.addWidget(add)
        row.addStretch(1)
        self.lay.addLayout(row)

        # units / batches
        if mode != "count":
            manage = QPushButton("Manage")
            manage.setObjectName("link")
            manage.clicked.connect(lambda: win.open_units(it))
            self._section("Batches" if mode == "batch" else "Serial numbers", manage)
            units = sorted(it["units"], key=lambda u: (_natural(u.get("nickname", "")), _natural(u["serial"])))
            if not units:
                self.lay.addWidget(_small_label("None yet.", MUTED, 12))
            for u in units[:10]:
                r = QHBoxLayout()
                if mode == "batch":
                    r.addWidget(QLabel(f'<b>{u["nickname"] or "—"}</b> · {u["serial"]}'), 1)
                    r.addWidget(QLabel(f'<b>{u["qty"]}</b>'))
                else:
                    r.addWidget(QLabel(f'<b>{u["serial"]}</b>'))
                    where = u.get("loaned_to") if u["status"] == "loaned" else u.get("notes", "")
                    w = _small_label(where or "", MUTED, 12)
                    w.setToolTip(where or "")
                    r.addWidget(w, 1)
                    r.addWidget(pill(u["status"], UNIT_PILL.get(u["status"], "neutral")))
                self.lay.addLayout(r)
            if len(units) > 10:
                self.lay.addWidget(_small_label(f"+ {len(units) - 10} more", MUTED, 12))

        # open stock loans
        loans = win._open_loans_for(it)
        if loans:
            self._section("On loan")
            for ln in loans:
                r = QHBoxLayout()
                what = f'{ln["batch"]} · ' if ln.get("batch") else ""
                r.addWidget(QLabel(f'<b>{ln["qty"]}</b> × {what}{ln["loaned_to"]}'), 1)
                r.addWidget(_small_label(_ago(ln.get("loaned_at", "")), MUTED, 12))
                ret = QPushButton("Return")
                ret.clicked.connect(lambda _=0, ln=ln: win.return_loan(ln["id"]))
                r.addWidget(ret)
                self.lay.addLayout(r)

        # history
        name_l = it["name"].lower()
        recent = [row for row in reversed(win.log)
                  if (row.get("item") or "").lower() == name_l
                  or (row.get("item") or "").lower().startswith(name_l + " (")][:6]
        self._section("Recent activity")
        if not recent:
            self.lay.addWidget(_small_label("Nothing recorded yet.", MUTED, 12))
        for row in recent:
            line = QLabel(f'<b>{row["action"]}</b> {row.get("change", "")}'
                          + (f' · {row["note"]}' if row.get("note") else ""))
            line.setWordWrap(True)
            self.lay.addWidget(line)
            self.lay.addWidget(_small_label(f'{_ago(row["timestamp"])} · {row.get("user", "")}', MUTED, 11))

        self.lay.addStretch(1)
        self.lay.addWidget(hline())
        self.lay.addWidget(self._button("Delete item", lambda: win.delete_item(it), danger=True))


class StockPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.show_filter = "all"

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("🔍  Search items, types, serial numbers, nicknames…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        new = QPushButton("+  New item")
        new.setObjectName("primary")
        new.setCursor(Qt.PointingHandCursor)
        new.clicked.connect(win.new_item)
        self.header = PageHeader("Stock", [self.search, new])

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_group = QButtonGroup(self)
        self.chips = {}
        for key, label in FILTERS:
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=0, k=key: self.set_filter(k))
            self.chip_group.addButton(b)
            self.chips[key] = (b, label)
            chips.addWidget(b)
        chips.addStretch(1)
        self.type_filter = QComboBox()
        self.type_filter.setMinimumWidth(150)
        self.type_filter.currentIndexChanged.connect(self.refresh)
        chips.addWidget(self.type_filter)
        self.count = _small_label("", MUTED, 12)
        chips.addWidget(self.count)

        self.table = make_table(["Item", "In stock", "On loan", "On order", "Status", "Order from"],
                                widths={1: 72, 2: 72, 3: 80, 4: 138, 5: 150}, stretch=(0,), sort_col=4,
                                row_height=52)
        self.table.itemSelectionChanged.connect(self._selected)
        self.table.cellDoubleClicked.connect(self._double_clicked)
        table_card = Card(margins=(6, 6, 6, 6))
        table_card.body.addWidget(self.table)

        self.panel = ItemPanel(win)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(14)
        split.setStyleSheet("QSplitter::handle { background: transparent; }")
        split.addWidget(table_card)
        split.addWidget(self.panel)
        split.setStretchFactor(0, 1)
        split.setSizes([940, 360])

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 24)
        lay.setSpacing(14)
        lay.addWidget(self.header)
        lay.addLayout(chips)
        lay.addWidget(split, 1)
        self.chips["all"][0].setChecked(True)

    def set_filter(self, key):
        self.show_filter = key
        self.chips[key][0].setChecked(True)
        self.refresh()

    def select(self, item_id):
        if not _reselect(self.table, item_id):        # hidden by a filter: show everything
            self.search.clear()
            self.type_filter.setCurrentIndex(0)
            self.set_filter("all")
            _reselect(self.table, item_id)
        self.panel.show_item(item_id)

    def _selected(self):
        item_id = _selected_row_id(self.table)
        if item_id and item_id != self.panel.item_id:
            self.panel.show_item(item_id)

    def _double_clicked(self, row, _col):
        it = self.win.item(self.table.item(row, 0).data(Qt.UserRole))
        if it:
            (self.win.open_units if self.win._mode(it) != "count" else self.win.checkout)(it)

    def _matches(self, it, query, show, type_):
        win = self.win
        if query and not (query in it["name"].lower() or query in it.get("type", "").lower()
                          or any(query in u["serial"].lower() or query in u.get("nickname", "").lower()
                                 for u in it["units"])):
            return False
        if type_ is not None and (it.get("type") or "").lower() != type_.lower():
            return False
        return {"low": lambda: win._kind(it) == "low", "out": lambda: win._kind(it) == "out",
                "repair": lambda: win._kind(it) == "repair",
                "loaned": lambda: win._on_loan(it) > 0, "ordered": lambda: win._on_order(it) > 0,
                }.get(show, lambda: True)()

    def _fill_types(self):
        current = self.type_filter.currentData()
        self.type_filter.blockSignals(True)
        self.type_filter.clear()
        self.type_filter.addItem("All types", None)
        for t in self.win.types:
            self.type_filter.addItem(t["name"], t["name"])
        self.type_filter.addItem("No type", "")
        self.type_filter.setCurrentIndex(max(0, self.type_filter.findData(current)))
        self.type_filter.blockSignals(False)

    def refresh(self, *_):
        win = self.win
        self._fill_types()
        query = self.search.text().strip().lower()
        type_ = self.type_filter.currentData()
        counts = {k: sum(self._matches(i, "", k, None) for i in win.items) for k, _ in FILTERS}
        for key, (b, label) in self.chips.items():
            b.setText(f"{label}  {counts[key]}")
        shown = [i for i in win.items if self._matches(i, query, self.show_filter, type_)]
        self.count.setText(f"{len(shown)} of {len(win.items)} items")

        keep = _selected_row_id(self.table) or self.panel.item_id
        _reset_rows(self.table, len(shown))
        for r, it in enumerate(shown):
            level, mode = win._level(it), win._mode(it)
            label, detail = win._status(it)
            in_stock, on_loan, on_order = win._in_stock(it), win._on_loan(it), win._on_order(it)
            name = SortItem("", _natural(it["name"]))
            name.setData(Qt.UserRole, it["id"])
            link = it.get("order_link", "")
            cells = [name, SortItem(str(in_stock), in_stock),
                     SortItem(str(on_loan) if on_loan else "", on_loan),
                     SortItem(str(on_order) if on_order else "", on_order),
                     SortItem("", (level, _natural(it["name"]))),
                     SortItem("", (0 if link else 1, link.lower()))]
            for c, cell in enumerate(cells):
                if 1 <= c <= 3:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, cell)
            cells[1].setFont(_bold(cells[1].font()))
            if on_loan:
                cells[2].setForeground(QColor(BLUE))
            sub = " · ".join(filter(None, [it.get("type") or "No type",
                                           {"serial": f'{len(it["units"])} serial numbers',
                                            "batch": f'{len(it["units"])} batches'}.get(mode, "")]))
            self.table.setCellWidget(r, 0, item_cell(it["name"], sub))
            status = pill_cell(f"● {label}", LEVEL_PILL[level])
            status.setToolTip(detail)
            self.table.setCellWidget(r, 4, status)
            if link:
                self.table.setCellWidget(r, 5, _link_label(link))
        self.table.setSortingEnabled(True)
        if keep and not _reselect(self.table, keep):
            keep = None if not win.item(keep) else keep
        self.panel.show_item(keep)
