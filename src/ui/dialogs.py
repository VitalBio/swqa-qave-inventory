"""
The app's dialogs: item types, adding and editing an item, serial numbers,
check out / return / restock / remove, and orders.
"""

from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont

from data import store
from ui.common import (
    SortItem, STATUS_RANK, _ago, _filter_combo, _form_dialog, _hint, _natural,
    _reselect, _reset_rows, _search_box, _selected_row_id, _unit_summary, make_table)
from ui.theme import INK, MUTED, UNIT_COLORS


# ── item types ────────────────────────────────────────────────────────────────

NEW_TYPE = "+ New type…"



class NewTypeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New type")
        self.setMinimumWidth(480)
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Power supply")
        self.tracking = QComboBox()
        for key, label in store.TRACKING.items():
            self.tracking.addItem(label, key)
        _form_dialog(self, [
            ("Type name", self.name),
            ("Tracking", self.tracking),
            ("", _hint("Serial number per unit: each unit has its own serial number and status, "
                       "and is loaned out when checked out (e.g. test benches).\n"
                       "Count only: just a quantity (e.g. cables, discs).")),
        ], "Add type")

    def accept(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Missing name", "Please enter a type name.")
            return
        super().accept()

    def values(self):
        return self.name.text().strip(), self.tracking.currentData()


class TypeCombo(QComboBox):
    """Item-type dropdown that ends with “+ New type…”, which creates a type on the spot."""

    def __init__(self, win, current=""):
        super().__init__()
        self.win = win
        self.populate(current)
        self.activated.connect(self._on_activated)

    def populate(self, current=None):
        current = self.type_name() if current is None else current
        self.blockSignals(True)
        self.clear()
        self.addItem("No type", "")
        for t in self.win.types:
            self.addItem(t["name"], t["name"])
        if current and self.findData(current) < 0:       # e.g. type deleted from the sheet
            self.addItem(current, current)
        self.addItem(NEW_TYPE, NEW_TYPE)
        self.setCurrentIndex(max(0, self.findData(current)))
        self._last = current
        self.blockSignals(False)
        self.currentIndexChanged.emit(self.currentIndex())

    def type_name(self):
        data = self.currentData()
        return self._last if data == NEW_TYPE else (data or "")

    def _on_activated(self, index):
        if self.itemData(index) == NEW_TYPE:
            self.populate(self.win._create_type(self) or self._last)
        else:
            self._last = self.itemData(index) or ""


class AlertSpin(QSpinBox):
    """An item's low-stock alert: a number, or (at the bottom of the range) "use the default"."""

    def __init__(self, win, type_name, value=""):
        super().__init__()
        self.win = win
        self.setRange(-1, 999999)
        self.setMinimumWidth(170)
        self.set_type(type_name)
        self.setValue(-1 if value == "" else int(value))

    def set_type(self, type_name):
        serial = store.tracking_of({"type": type_name}, self.win.types) == "serial"
        self.setSpecialValueText("No alert" if serial else f'Default ({self.win.cfg["low_stock"]})')
        self.setToolTip("Serial items: show as Low when this many units or fewer are available."
                        if serial else "Show as Low at or below this quantity. "
                                       "Leave at Default to use the level in Settings.")

    def alert(self):
        return "" if self.value() < 0 else self.value()


class ItemDialog(QDialog):
    """Edit an item's name, type, part number and order link."""

    def __init__(self, win, it):
        super().__init__(win)
        self.setWindowTitle(f'Edit — {it["name"]}')
        self.setMinimumWidth(460)
        self.name = QLineEdit(it["name"])
        self.type = TypeCombo(win, it.get("type", ""))
        self.part = QLineEdit(it.get("part_number", ""))
        self.part.setPlaceholderText("Optional, e.g. 1001033-01E")
        self.alert = AlertSpin(win, it.get("type", ""), store.alert_value(it.get("alert_at")))
        self.type.currentIndexChanged.connect(lambda *_: self.alert.set_type(self.type.type_name()))
        self.link = QLineEdit(it.get("order_link", ""))
        self.link.setPlaceholderText("Optional: where to order more")
        _form_dialog(self, [("Name", self.name), ("Type", self.type), ("Part number", self.part),
                            ("Low-stock alert at", self.alert), ("Order link", self.link)], "Save")

    def accept(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Missing name", "Please enter a name.")
            return
        super().accept()

    def values(self):
        return (self.name.text().strip(), self.type.type_name(), self.part.text().strip(),
                self.link.text().strip(), self.alert.alert())


class NewItemDialog(QDialog):
    """Add an item: name, type, part number, starting quantity (counted items), order link."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("New item")
        self.setMinimumWidth(480)
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. HT Test bench, CC Discs · IM3.3, Barcode Scanner")
        self.type = TypeCombo(win)
        self.part = QLineEdit()
        self.part.setPlaceholderText("Optional, e.g. 1001033-01E")
        self.qty = QSpinBox()
        self.qty.setRange(0, 999999)
        self.qty.setValue(1)
        self.link = QLineEdit()
        self.link.setPlaceholderText("Optional: where to order more")
        self.hint = _hint("You'll add each unit's serial number next.")
        self.alert = AlertSpin(win, "")
        self.type.currentIndexChanged.connect(self._type_changed)
        _form_dialog(self, [("Name", self.name), ("Type", self.type), ("Part number", self.part),
                            ("Quantity", self.qty), ("", self.hint), ("Low-stock alert at", self.alert),
                            ("Order link", self.link)], "Add item")
        self._type_changed()

    def _type_changed(self, *_):
        serial = store.tracking_of({"type": self.type.type_name()}, self.win.types) == "serial"
        self.qty.setEnabled(not serial)
        self.hint.setVisible(serial)
        if hasattr(self, "alert"):
            self.alert.set_type(self.type.type_name())

    def accept(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Missing name", "Please enter a name.")
            return
        super().accept()

    def values(self):
        return (self.name.text().strip(), self.type.type_name(), self.qty.value(),
                self.part.text().strip(), self.link.text().strip(), self.alert.alert())


# ── serial numbers ────────────────────────────────────────────────────────────

class UnitDialog(QDialog):
    """Add or edit one serial-numbered unit."""

    def __init__(self, parent, title, unit=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        unit = unit or {}
        self.serial = QLineEdit(unit.get("serial", ""))
        self.serial.setPlaceholderText("e.g. HT-12005")
        self.status = QComboBox()
        self.status.addItems(store.STATUSES)
        current = unit.get("status", "working")
        if current not in store.STATUSES:
            self.status.addItem(current)
        self.status.setCurrentText(current)
        self.notes = QLineEdit(unit.get("notes", ""))
        self.notes.setPlaceholderText("Optional")
        _form_dialog(self, [("Serial number", self.serial), ("Status", self.status), ("Notes", self.notes)])

    def accept(self):
        if not self.serial.text().strip():
            QMessageBox.warning(self, "Missing serial", "Please enter a serial number.")
            return
        super().accept()

    def values(self):
        return dict(serial=self.serial.text().strip(), status=self.status.currentText(),
                    notes=self.notes.text().strip())


class UnitsDialog(QDialog):
    """An item's serial-numbered units. Status changes save immediately."""

    def __init__(self, win, item_id):
        super().__init__(win)
        self.win, self.item_id = win, item_id
        self._shown = None
        self.setMinimumSize(800, 440)

        self.title = QLabel()
        self.title.setStyleSheet("font-size:16px; font-weight:bold;")
        self.summary = QLabel()
        self.summary.setStyleSheet(f"color:{MUTED}; font-size:12px;")
        self.search = _search_box("Search serial numbers, notes, where it's loaned…", self._refilter)
        self.status_filter = _filter_combo(
            [("All statuses", None)] + [(st, st) for st in store.STATUSES], self._refilter)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.status_filter)

        self.table = make_table(["Serial number", "Status", "Notes", "Last change"],
                                widths={0: 150, 1: 170, 3: 175}, stretch=(2,), row_height=40)
        self.table.doubleClicked.connect(self._edit)

        add = QPushButton("+ Add unit")
        add.setObjectName("primary")
        edit = QPushButton("Edit…")
        remove = QPushButton("Remove")
        remove.setObjectName("danger")
        close = QPushButton("Close")
        add.clicked.connect(self._add)
        edit.clicked.connect(self._edit)
        remove.clicked.connect(self._remove)
        close.clicked.connect(self.accept)
        btns = QHBoxLayout()
        for b in (add, edit, remove):
            btns.addWidget(b)
        btns.addStretch()
        btns.addWidget(close)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        root.addWidget(self.title)
        root.addWidget(self.summary)
        root.addLayout(filters)
        root.addWidget(self.table)
        root.addLayout(btns)
        self.refresh()

    def _refilter(self, *_):
        self._shown = None
        self.refresh()

    def _item(self):
        return next((i for i in self.win.items if i["id"] == self.item_id), None)

    def _selected_unit(self):
        it, row = self._item(), self.table.currentRow()
        cell = self.table.item(row, 0) if row >= 0 else None
        u = next((u for u in it["units"] if cell and u["id"] == cell.data(Qt.UserRole)), None) if it else None
        if u is None:
            QMessageBox.information(self, "No selection", "Select a row first.")
        return u

    def refresh(self):
        it = self._item()
        if it is None:
            self.reject()
            return
        snapshot = (it["name"], repr(it["units"]))
        if snapshot == self._shown:
            return              # unchanged: don't rebuild (keeps open dropdowns alive)
        self._shown = snapshot
        keep = _selected_row_id(self.table)
        self.setWindowTitle(f'Serial numbers — {it["name"]}')
        self.title.setText(it["name"] + (f'  ·  {it["type"]}' if it.get("type") else ""))
        summary = (_unit_summary(it["units"]) if it["units"] else
                   "No serial numbers yet. Click “+ Add unit” to add one.")
        self.summary.setText(summary)

        query = self.search.text().strip().lower()
        status = self.status_filter.currentData()
        units = [u for u in it["units"]
                 if (not status or u["status"] == status)
                 and (not query or any(query in (u.get(k) or "").lower() for k in ("serial", "notes", "loaned_to")))]
        if len(units) < len(it["units"]):
            self.summary.setText(f"{summary}   ·   showing {len(units)} of {len(it['units'])}")

        _reset_rows(self.table, len(units))
        for r, u in enumerate(units):
            serial = SortItem(u["serial"])
            serial.setData(Qt.UserRole, u["id"])
            serial.setFont(QFont("Helvetica", 13, QFont.Bold))
            status_key = SortItem("", (STATUS_RANK.get(u["status"], 99), _natural(u["serial"])))
            notes_text = " · ".join(filter(None, [
                f'On loan → {u["loaned_to"]}' if u["status"] == "loaned" and u.get("loaned_to") else "",
                u.get("notes", "")]))
            notes = SortItem(notes_text)
            notes.setToolTip(notes_text)
            if u["status"] == "loaned":
                notes.setForeground(QColor(UNIT_COLORS["loaned"]))
            when, who = _ago(u.get("updated_at", "")), u.get("updated_by", "")
            change = SortItem(f"{when} · {who}" if when and who else when or who, u.get("updated_at", ""))
            change.setForeground(QColor(MUTED))
            for c, cell in enumerate((serial, status_key, notes, change)):
                self.table.setItem(r, c, cell)
            self.table.setCellWidget(r, 1, self._status_combo(u))
        self.table.setSortingEnabled(True)
        _reselect(self.table, keep)

    def _status_combo(self, u):
        combo = QComboBox()
        combo.addItems(store.STATUSES)
        if u["status"] not in store.STATUSES:
            combo.addItem(u["status"])
        combo.setCurrentText(u["status"])
        combo.setStyleSheet(f"QComboBox {{ color:{UNIT_COLORS.get(u['status'], INK)}; "
                            "font-weight:bold; margin: 5px 8px; }")
        combo.currentTextChanged.connect(
            lambda status, uid=u["id"], sn=u["serial"]: self._set_status(uid, sn, status))
        return combo

    def _set_status(self, unit_id, serial, status):
        self.win._do(lambda: self.win.backend.update_unit(self.item_id, unit_id, status=status),
                     f"{serial} → {status}.")

    def _add(self):
        it = self._item()
        if not it: return
        dlg = UnitDialog(self, f'Add unit — {it["name"]}')
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        self.win._do(lambda: self.win.backend.add_unit(self.item_id, **v),
                     f'Added {v["serial"]} to {it["name"]}.')

    def _edit(self, *_):
        u = self._selected_unit()
        if not u: return
        dlg = UnitDialog(self, f'Edit — {u["serial"]}', u)
        if dlg.exec_() != QDialog.Accepted: return
        unit_id, v = u["id"], dlg.values()
        self.win._do(lambda: self.win.backend.update_unit(self.item_id, unit_id, **v),
                     f'Updated {v["serial"]}.')

    def _remove(self):
        u = self._selected_unit()
        if not u: return
        reply = QMessageBox.question(self, "Remove", f'Remove unit {u["serial"]}?',
                                     QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes: return
        unit_id, serial = u["id"], u["serial"]
        self.win._do(lambda: self.win.backend.remove_unit(self.item_id, unit_id), f"Removed unit {serial}.")


# ── orders ────────────────────────────────────────────────────────────────────



class OrderDialog(QDialog):
    """Record that more of an item has been ordered."""

    def __init__(self, parent, it):
        super().__init__(parent)
        self.setWindowTitle(f'Order — {it["name"]}')
        self.setMinimumWidth(500)
        self.qty = QSpinBox()
        self.qty.setRange(1, 999999)
        self.link = QLineEdit(it.get("order_link", ""))
        self.link.setPlaceholderText("Where to order it, e.g. https://www.digikey.com/…")
        self.save_link = QCheckBox("Remember this link for next time")
        self.save_link.setChecked(True)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Optional, e.g. vendor, PO number, expected date")
        _form_dialog(self, [("Quantity ordered", self.qty), ("Order link", self.link),
                            ("", self.save_link), ("Note", self.note)], "Mark ordered")

    def values(self):
        return dict(qty=self.qty.value(), link=self.link.text().strip(),
                    note=self.note.text().strip(), save_link=self.save_link.isChecked())


class ReceiveDialog(QDialog):
    """Mark an order received: how many arrived."""

    def __init__(self, parent, order, it):
        super().__init__(parent)
        self.setWindowTitle(f'Receive — {it["name"]}')
        self.setMinimumWidth(420)
        self.qty = QSpinBox()
        self.qty.setRange(1, 999999)
        self.qty.setValue(order["qty"])
        _form_dialog(self, [("Quantity received", self.qty)], "Mark received")

    def values(self):
        return dict(qty=self.qty.value())


# ── check out / return ────────────────────────────────────────────────────────

class MoveDialog(QDialog):
    """Check out, return, restock or remove stock, adapting to how the item is tracked.

    loan     serial: pick a unit · count: how many.  Where it's going is required.
    return   serial: pick a loaned unit + its condition · count: pick an open loan + how many.
    restock  count: how many.  (Serial items add units under Serial numbers.)
    remove   serial: pick a unit · count: how many.  Reason is optional.
    """

    TITLES = {"loan": "Check out", "return": "Return", "restock": "Restock", "remove": "Remove"}
    OK = {"loan": "Loan out", "return": "Return", "restock": "Restock", "remove": "Remove from inventory"}

    def __init__(self, parent, it, mode, kind, loans=()):
        super().__init__(parent)
        self.mode, self.kind = mode, kind
        self.unit = self.qty = self.status = None
        self.setWindowTitle(f'{self.TITLES[kind]} — {it["name"]}')
        choices = self.choices(it, mode, kind, loans)
        rows = []

        if mode == "serial":
            self.unit = QComboBox()
            for u in sorted(choices, key=lambda u: _natural(u["serial"])):
                where = f'at {u["loaned_to"] or "unknown"}' if u["status"] == "loaned" else u["status"]
                self.unit.addItem(f'{u["serial"]}  ({where})', u["id"])
            rows.append(("Serial number", self.unit))
            if kind == "return":
                self.status = QComboBox()
                self.status.addItems([st for st in store.STATUSES if st != "loaned"])
                rows.append(("Condition", self.status))
        else:
            if kind == "return":
                self.unit = QComboBox()
                for ln in sorted(choices, key=lambda ln: ln.get("loaned_at", "")):
                    self.unit.addItem(f'{ln["qty"]} × at {ln["loaned_to"]}  '
                                      f'(since {ln.get("loaned_at", "")[:10]})', ln["id"])
                    self.unit.setItemData(self.unit.count() - 1, ln["qty"], Qt.UserRole + 1)
                rows.append(("Loan", self.unit))
            self.qty = QSpinBox()
            self.qty.setRange(1, 999999)
            rows.append(("Quantity", self.qty))
            if self.unit:
                self.unit.currentIndexChanged.connect(self._limit_qty)
                self._limit_qty()
                self.qty.setValue(self.qty.maximum())      # default: return the whole loan
            elif kind in ("loan", "remove"):
                self.qty.setMaximum(max(1, it["qty"]))

        self.note = QLineEdit()
        if kind == "loan":
            self.note.setPlaceholderText("Required, e.g. Instrument Lab — Radis, or Customer ACME")
            rows.append(("Where is it going?", self.note))
        elif kind == "remove":
            self.note.setPlaceholderText("Optional, e.g. used up, broken, sold")
            rows.append(("Reason", self.note))
        else:
            self.note.setPlaceholderText("Optional")
            rows.append(("Note", self.note))

        _form_dialog(self, rows, self.OK[kind], danger=kind == "remove")
        self.setMinimumWidth(480)

    @staticmethod
    def choices(it, mode, kind, loans=()):
        """What can be picked: units or open loans. Empty means nothing to do."""
        if mode == "serial":
            want = {"loan": lambda u: u["status"] in store.LOANABLE,
                    "return": lambda u: u["status"] == "loaned",
                    "remove": lambda u: u["status"] != "loaned"}.get(kind, lambda u: False)
            return [u for u in it["units"] if want(u)]
        if kind == "return":
            return [ln for ln in loans if ln["item_id"] == it["id"] and ln["status"] == "loaned"]
        return []

    def _limit_qty(self):
        self.qty.setMaximum(max(1, self.unit.currentData(Qt.UserRole + 1) or 1))

    def accept(self):
        if self.kind == "loan" and not self.note.text().strip():
            QMessageBox.warning(self, "Where is it going?", "Please add a note of where it's going.")
            return
        super().accept()

    def values(self):
        return dict(unit_id=self.unit.currentData() if self.unit else None,
                    qty=self.qty.value() if self.qty else 1,
                    status=self.status.currentText() if self.status else None,
                    note=self.note.text().strip())
