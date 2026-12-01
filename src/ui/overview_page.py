"""
Overview: the numbers that matter at a glance, an item's stock history, where loans
are, what's running low, and a "Needs attention" list with one-click fixes.
"""

from collections import Counter
from datetime import datetime

from PyQt5.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt

from data import store
from ui.common import (Card, NO_PLACE, SortItem, _days_since, _natural, _reset_rows, _small_label,
                       item_cell, make_table, pill, pill_cell)
from ui.theme import ACCENT, AMBER, BLUE, INK, LEVEL_PILL, MUTED, PILLS, RED, SUBTLE
from ui.widgets import BarList, KpiCard, PageHeader, StockChart

LONG_LOAN_DAYS = 30        # loans out longer than this show up under Needs attention
LATE_ORDER_DAYS = 14       # and orders waiting longer than this


def loan_rows(win):
    """Every open loan — serial units and stock loans — as plain dicts."""
    names = {i["id"]: i["name"] for i in win.items}
    rows = [dict(key=f'unit:{u["id"]}', item_id=it["id"], unit_id=u["id"], item=it["name"],
                 what=u["serial"], qty=1, where=u.get("loaned_to") or NO_PLACE,
                 since=u.get("loaned_at") or u.get("updated_at", ""),
                 by=u.get("loaned_by") or u.get("updated_by", ""))
            for it in win.items for u in it["units"] if u["status"] == "loaned"]
    rows += [dict(key=f'loan:{ln["id"]}', item_id=ln["item_id"], loan_id=ln["id"],
                  item=names.get(ln["item_id"], ln["item"]), what=ln.get("batch", ""), qty=ln["qty"],
                  where=ln.get("loaned_to") or NO_PLACE, since=ln.get("loaned_at", ""),
                  by=ln.get("loaned_by", ""))
             for ln in win.loans if ln["status"] == "loaned"]
    return rows


def history(win, it):
    """[(datetime, qty)] for an item, from the change log, ending with today's quantity."""
    name = it["name"].lower()
    pts = []
    for row in win.log:
        item = (row.get("item") or "").lower()
        if item != name and not item.startswith(name + " ("):
            continue
        try:
            pts.append((datetime.strptime(row["timestamp"], store.TIME_FMT), int(float(row["qty_after"]))))
        except (KeyError, TypeError, ValueError):
            continue
    pts.sort()
    pts.append((datetime.now(), it["qty"]))
    return pts


class AttentionRow(QFrame):
    """An icon, a title and subtitle, and one action button."""

    def __init__(self, glyph, color, title, subtitle, action, on_click):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(12)
        icon = QLabel(glyph)
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignCenter)
        bg = {RED: PILLS["out"][0], AMBER: PILLS["low"][0], BLUE: PILLS["info"][0]}.get(color, "#EFEEEA")
        icon.setStyleSheet(f"background:{bg}; color:{color}; border-radius:9px; font-size:15px; font-weight:700;")
        lay.addWidget(icon)
        text = QVBoxLayout()
        text.setSpacing(1)
        t = QLabel(title)
        t.setStyleSheet(f"font-weight:600; color:{INK};")
        s = _small_label(subtitle, MUTED, 12)
        text.addWidget(t)
        text.addWidget(s)
        lay.addLayout(text, 1)
        btn = QPushButton(action)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(on_click)
        lay.addWidget(btn)


class OverviewPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.chart_item = None

        search = QLineEdit()
        search.setObjectName("search")
        search.setPlaceholderText("🔍  Search items, part and serial numbers…")
        search.textEdited.connect(lambda t: t.strip() and (win.search_stock(t), search.clear()))
        new = QPushButton("+  New item")
        new.setObjectName("primary")
        new.setCursor(Qt.PointingHandCursor)
        new.clicked.connect(win.new_item)
        self.header = PageHeader("Overview", [search, new])

        # KPIs
        self.k_stock = KpiCard("Units in stock", "▣")
        self.k_loan = KpiCard("On loan", "⇄")
        self.k_low = KpiCard("Low on stock", "⚠")
        self.k_order = KpiCard("On order", "▤")
        self.k_stock.clicked.connect(lambda: self._to_stock("all"))
        self.k_loan.clicked.connect(lambda: win.show_page("loans"))
        self.k_low.clicked.connect(lambda: self._to_stock("low"))
        self.k_order.clicked.connect(lambda: win.show_page("orders"))
        kpis = QHBoxLayout()
        kpis.setSpacing(16)
        for k in (self.k_stock, self.k_loan, self.k_low, self.k_order):
            kpis.addWidget(k)

        # stock history chart
        self.chart_pick = QComboBox()
        self.chart_pick.setMinimumWidth(200)
        self.chart_pick.activated.connect(self._chart_picked)
        self.chart_card = Card("Stock history", "Quantity over time, from the change log", [self.chart_pick])
        legend = QHBoxLayout()
        legend.addWidget(_small_label(f'<span style="color:{ACCENT}; font-size:14px;">━</span>  Quantity', SUBTLE, 12))
        legend.addSpacing(14)
        self.legend_alert = _small_label(f'<span style="color:{AMBER};">╍╍</span>  Low-stock alert', SUBTLE, 12)
        legend.addWidget(self.legend_alert)
        legend.addStretch(1)
        self.chart_card.body.addLayout(legend)
        self.chart = StockChart()
        self.chart_card.body.addWidget(self.chart, 1)

        # loans by place
        see_loans = QPushButton("View all →")
        see_loans.setObjectName("link")
        see_loans.clicked.connect(lambda: win.show_page("loans"))
        self.places_card = Card("Loans by place", "", [see_loans])
        self.places = BarList("Nothing is on loan.")
        self.places_card.body.addWidget(self.places, 1)

        # stock table
        see_stock = QPushButton("View all →")
        see_stock.setObjectName("link")
        see_stock.clicked.connect(lambda: self._to_stock("all"))
        self.stock_card = Card("Stock by status", "Most urgent first", [see_stock], margins=(18, 16, 18, 8))
        self.table = make_table(["Item", "In stock", "On loan", "On order", "Status"],
                                widths={1: 84, 2: 78, 3: 86, 4: 156}, stretch=(0,), sort_col=4, row_height=52)
        self.table.cellDoubleClicked.connect(self._open_row)
        self.stock_card.body.addWidget(self.table, 1)

        # needs attention
        self.attn_count = pill("0", "low")
        self.attn_card = Card("Needs attention", "", [self.attn_count])
        self.attn = QVBoxLayout()
        self.attn.setSpacing(0)
        self.attn_card.body.addLayout(self.attn)
        self.attn_card.body.addStretch(1)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        grid.addLayout(kpis, 0, 0, 1, 3)
        grid.addWidget(self.chart_card, 1, 0, 1, 2)
        grid.addWidget(self.places_card, 1, 2)
        grid.addWidget(self.stock_card, 2, 0, 1, 2)
        grid.addWidget(self.attn_card, 2, 2)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        grid.setRowMinimumHeight(1, 330)
        grid.setRowMinimumHeight(2, 400)

        inner = QWidget()
        inner.setObjectName("page")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 28)
        lay.setSpacing(18)
        lay.addWidget(self.header)
        lay.addLayout(grid)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def _to_stock(self, show):
        self.win.show_page("stock")
        self.win.pages["stock"].set_filter(show)

    def _open_row(self, row, _col):
        item_id = self.table.item(row, 0).data(Qt.UserRole)
        self.win.show_page("stock")
        self.win.pages["stock"].select(item_id)

    def _chart_picked(self, i):
        self.chart_item = self.chart_pick.itemData(i)
        self._draw_chart()

    # ── refresh ───────────────────────────────────────────────────────────────

    def refresh(self):
        win, items = self.win, self.win.items
        loans = loan_rows(win)
        in_stock = sum(win._in_stock(i) for i in items)
        on_loan = sum(r["qty"] for r in loans)
        places = Counter()
        for r in loans:
            places[r["where"]] += r["qty"]
        low = [i for i in items if win._kind(i) == "low"]
        out = [i for i in items if win._kind(i) == "out"]
        open_orders = [o for o in win.orders if o["status"] == "ordered"]
        needs_po = [i for i in low + out if not win._open_orders_for(i)]
        today = datetime.now().strftime("%Y-%m-%d")
        moved = sum(1 for r in win.log if r.get("timestamp", "").startswith(today))

        self.k_stock.set(in_stock, "", f"{moved} change{'s' if moved != 1 else ''} today" if moved else "",
                         "ok", f"across {len(items)} items")
        self.k_loan.set(on_loan, "", f"{len(places)} place{'s' if len(places) != 1 else ''}" if loans else "",
                        "info", "units out right now" if loans else "nothing on loan")
        self.k_low.set(len(low) + len(out), "items",
                       f"{len(needs_po)} need an order" if needs_po else ("all on order" if low or out else ""),
                       "low" if needs_po else "ok",
                       f"{len(out)} out of stock" if out else "at or below the alert level")
        self.k_order.set(len(open_orders), "orders", "", "neutral",
                         f'{sum(o["qty"] for o in open_orders)} units on the way' if open_orders
                         else "nothing on order")

        self.places_card.subtitle.setText(f"{on_loan} on loan in {len(places)} place(s)" if loans
                                          else "Where checked-out items are")
        self.places.set_rows(sorted(places.items(), key=lambda kv: (-kv[1], kv[0].lower())))
        self._fill_table()
        self._fill_chart_picker()
        self._fill_attention(loans, open_orders)

    def _fill_table(self):
        win = self.win
        rows = sorted(win.items, key=lambda i: (win._level(i), win._in_stock(i), _natural(i["name"])))[:8]
        self.table.sortByColumn(4, Qt.AscendingOrder)
        _reset_rows(self.table, len(rows))
        for r, it in enumerate(rows):
            label, detail = win._status(it)
            level = win._level(it)
            name = SortItem("", _natural(it["name"]))
            name.setData(Qt.UserRole, it["id"])
            cells = [name, SortItem(str(win._in_stock(it)), win._in_stock(it)),
                     SortItem(str(win._on_loan(it) or ""), win._on_loan(it)),
                     SortItem(str(win._on_order(it) or ""), win._on_order(it)),
                     SortItem("", (level, _natural(it["name"])))]
            for c, cell in enumerate(cells):
                if 1 <= c <= 3:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, cell)
            self.table.setCellWidget(r, 0, item_cell(it["name"], " · ".join(
                filter(None, [it.get("type") or "No type", it.get("part_number", "")]))))
            self.table.setCellWidget(r, 4, pill_cell(f"● {label}", LEVEL_PILL[level]))
            self.table.cellWidget(r, 4).setToolTip(detail)
        self.table.setSortingEnabled(True)
        self.table.setFixedHeight(min(8, max(len(rows), 3)) * 52 + 36)

    def _fill_chart_picker(self):
        win = self.win
        names = sorted((i["name"] for i in win.items), key=_natural)
        if self.chart_item not in names:
            # default: the most urgent item that has some history
            urgent = sorted(win.items, key=lambda i: (win._level(i), _natural(i["name"])))
            with_history = [i for i in urgent if len(history(win, i)) > 1]
            pick = (with_history or urgent or [None])[0]
            self.chart_item = pick["name"] if pick else None
        self.chart_pick.blockSignals(True)
        self.chart_pick.clear()
        for n in names:
            self.chart_pick.addItem(n, n)
        self.chart_pick.setCurrentIndex(max(0, self.chart_pick.findData(self.chart_item)))
        self.chart_pick.blockSignals(False)
        self._draw_chart()

    def _draw_chart(self):
        win = self.win
        it = next((i for i in win.items if i["name"] == self.chart_item), None)
        if it is None:
            self.chart.set_series([], empty="Add an item to see its history here.")
            return
        alert, own = win._alert_at(it)
        if win._mode(it) == "serial":
            alert = None                      # the history counts all units; the alert counts available ones
        self.legend_alert.setVisible(alert is not None)
        self.legend_alert.setText(f'<span style="color:{AMBER};">╍╍</span>  Low-stock alert'
                                  + ("" if own else " (default)"))
        self.chart.set_series(history(win, it), alert, empty=f'No changes recorded for {it["name"]} yet.')

    def _fill_attention(self, loans, open_orders):
        win = self.win
        while self.attn.count():
            w = self.attn.takeAt(0).widget()
            if w:
                w.deleteLater()
        rows = []
        for it in sorted(win.items, key=lambda i: (win._level(i), _natural(i["name"]))):
            kind, mode = win._kind(it), win._mode(it)
            if kind == "repair":
                bad = [u for u in it["units"] if u["status"] in ("broken", "in repairs")]
                rows.append(("⚙", AMBER, it["name"], ", ".join(f'{u["serial"]} {u["status"]}' for u in bad[:3]),
                             "Open", lambda _=0, it=it: win.open_units(it)))
            elif kind in ("low", "out") and not win._open_orders_for(it):
                if mode == "serial" and kind == "out":
                    continue                          # no working units: out on loan, or none added yet
                glyph, color = ("!", RED) if kind == "out" else ("↓", AMBER)
                rows.append((glyph, color, it["name"], win._status(it)[1], "Order",
                             lambda _=0, it=it: win.order(it)))
        for r in loans:
            days = _days_since(r["since"])
            if days > LONG_LOAN_DAYS:
                label = f'{r["item"]} ({r["what"]})' if r["what"] else r["item"]
                if "unit_id" in r:
                    act = lambda _=0, r=r: win.return_unit(r["item_id"], r["unit_id"])
                else:
                    act = lambda _=0, r=r: win.return_loan(r["loan_id"])
                rows.append(("⏱", BLUE, label, f'{r["qty"]} at {r["where"]} · {days} days', "Return", act))
        for o in open_orders:
            days = _days_since(o.get("ordered_at", ""))
            if days > LATE_ORDER_DAYS:
                rows.append(("▣", BLUE, f'Order · {o["item"]}', f'{o["qty"]} ordered {days} days ago',
                             "Receive", lambda _=0, o=o: win.receive_order(o)))
        self.attn_count.setText(str(len(rows)))
        self.attn_count.setVisible(bool(rows))
        if not rows:
            self.attn.addWidget(_small_label("All good — nothing needs attention.", MUTED, 12))
        for i, (glyph, color, title, sub, action, fn) in enumerate(rows[:7]):
            if i:
                line = QFrame()
                line.setObjectName("hline")
                self.attn.addWidget(line)
            self.attn.addWidget(AttentionRow(glyph, color, title, sub, action, fn))
        if len(rows) > 7:
            more = QPushButton(f"+ {len(rows) - 7} more on the Stock page")
            more.setObjectName("link")
            more.clicked.connect(lambda: self._to_stock("low"))
            self.attn.addWidget(more)
