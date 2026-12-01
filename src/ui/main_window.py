"""
The main window: the sidebar, the pages, and everything that talks to the data layer —
connecting, syncing, and the actions (check out, return, restock, remove, order, …).
Pages and dialogs call back into this window; it re-draws every page after each change.
"""

import subprocess, sys, time
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget)
from PyQt5.QtCore import QThreadPool, QTimer

from app_info import APP_TITLE, APP_VERSION, INSTALL_CMD, REFRESH_MS, REPO
from data import store
from ui.common import _Task, _open_link, _unit_summary, _version_tuple
from ui.dialogs import (ItemDialog, MoveDialog, NewItemDialog, NewTypeDialog, OrderDialog,
                        ReceiveDialog, UnitsDialog)
from ui.theme import AMBER, GREEN, MUTED, RED
from ui.updates import SNOOZE_HOURS, UpdateDialog, changelog_since, fetch_update
from ui.widgets import Sidebar
from ui.overview_page import OverviewPage
from ui.stock_page import StockPage
from ui.loans_page import LoansPage
from ui.orders_page import OrdersPage
from ui.activity_page import ActivityPage
from ui.settings_page import SettingsPage


class Toast(QLabel):
    """A short message that floats at the bottom of the window, then fades away."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet("background:#1E3A2F; color:#FFFFFF; border-radius:10px; padding:10px 16px; "
                           "font-size:13px;")
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_message(self, text, ms=4000):
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 24)
        self.raise_()
        self.show()
        self.timer.start(ms)


class MainWindow(QMainWindow):
    PAGES = ["overview", "stock", "loans", "orders", "activity", "settings"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1380, 880)
        self.setMinimumSize(1120, 720)

        self.cfg = store.load_config()
        cached = store.load_cache()         # shown right away, refreshed once connected
        self.items, self.types = cached["items"], cached["types"]
        self.orders, self.loans, self.log = cached["orders"], cached["loans"], cached.get("log", [])
        self.backend = None
        self.workspace = "This computer"
        self.conn_state, self.conn_detail = "connecting", ""
        self.last_sync = None
        self.latest, self.latest_notes = None, ""
        self._snooze = (None, 0)                       # (tag, until) after "Ask me later"
        self._offering = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)                 # one at a time, in the order asked
        self.net_pool = QThreadPool(self)              # update checks, off the sheet queue
        self._tasks, self._net_tasks = set(), set()
        self._units_dlg = None
        self._converting = False

        self._build_ui()
        self._refresh_all()

        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self._sync(quiet=True))
        self.timer.start(REFRESH_MS)
        self.clock = QTimer(self)                      # keeps "synced 2 min ago" current
        self.clock.timeout.connect(self._show_connection)
        self.clock.start(30_000)
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self._check_for_update)
        self.update_timer.start(3600 * 1000)
        QTimer.singleShot(0, self._connect)
        QTimer.singleShot(1500, self._check_for_update)
        QTimer.singleShot(600, self._whats_new)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.show_page)
        self.sidebar.check_updates.connect(lambda: self._check_for_update(manual=True))
        self.sidebar.install_update.connect(self._install_update)
        row.addWidget(self.sidebar)

        self.content = QWidget()
        self.content.setObjectName("content")
        col = QVBoxLayout(self.content)
        col.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        col.addWidget(self.stack)
        row.addWidget(self.content, 1)

        self.pages = {"overview": OverviewPage(self), "stock": StockPage(self), "loans": LoansPage(self),
                      "orders": OrdersPage(self), "activity": ActivityPage(self),
                      "settings": SettingsPage(self)}
        for key in self.PAGES:
            self.stack.addWidget(self.pages[key])
        self.toast = Toast(self.content)
        self.show_page("overview")

    def show_page(self, key):
        self.sidebar.select(key)
        self.stack.setCurrentWidget(self.pages[key])
        self.pages[key].refresh()

    def search_stock(self, text):
        """The Overview search box hands off to the Stock page."""
        self.show_page("stock")
        self.pages["stock"].search.setText(text)
        self.pages["stock"].search.setFocus()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.show_message(self.toast.text(), self.toast.timer.remainingTime())

    # ── item facts (used by every page) ───────────────────────────────────────

    def _mode(self, it):
        return store.tracking_of(it, self.types)

    def _alert_at(self, it):
        """(level, is the item's own): the item's low-stock alert, or the default from Settings.
        Serial items have no default alert — only one set on the item itself."""
        own = store.alert_value(it.get("alert_at"))
        if own != "":
            return own, True
        return (None if self._mode(it) == "serial" else self.cfg["low_stock"]), False

    def _kind(self, it):
        """"out", "low", "repair" (serial units broken or in repairs), or "ok"."""
        alert, _ = self._alert_at(it)
        if self._mode(it) == "serial":
            statuses = [u["status"] for u in it["units"]]
            if "working" not in statuses:
                return "out"
            if any(s in ("broken", "in repairs") for s in statuses):
                return "repair"
            available = sum(s in store.LOANABLE for s in statuses)
            return "low" if alert is not None and available <= alert else "ok"
        if it["qty"] == 0:
            return "out"
        return "low" if it["qty"] <= alert else "ok"

    def _level(self, it):
        """0 = out / none working, 1 = low / needs repair, 2 = ok (also the sort order)."""
        return {"out": 0, "low": 1, "repair": 1}.get(self._kind(it), 2)

    def _status(self, it):
        """(short label for a pill, longer description)"""
        kind = self._kind(it)
        alert, own = self._alert_at(it)
        at = f"alert at {alert}" + ("" if own else " (default)") if alert is not None else ""
        if self._mode(it) == "serial":
            if not it["units"]:
                return "No units", "No serial numbers yet"
            label = {"out": "None working", "repair": "Needs repair", "low": "Low"}.get(kind, "Healthy")
            available = sum(u["status"] in store.LOANABLE for u in it["units"])
            detail = _unit_summary(it["units"])
            if kind == "low":
                detail = f"{available} available · {at} · {detail}"
            return label, detail
        label = {"out": "Out of stock", "low": "Low"}.get(kind, "Healthy")
        detail = {"out": "Out of stock", "low": f"{it['qty']} left · {at}"}.get(kind, f"In stock · {at}")
        return label, detail

    def _open_loans_for(self, it):
        return [ln for ln in self.loans if ln["item_id"] == it["id"] and ln["status"] == "loaned"]

    def _on_loan(self, it):
        return (sum(u["status"] == "loaned" for u in it["units"])
                + sum(ln["qty"] for ln in self._open_loans_for(it)))

    def _in_stock(self, it):
        if self._mode(it) == "serial":
            return sum(u["status"] != "loaned" for u in it["units"])
        return it["qty"]

    def _open_orders_for(self, it):
        return [o for o in self.orders if o["item_id"] == it["id"] and o["status"] == "ordered"]

    def _on_order(self, it):
        return sum(o["qty"] for o in self._open_orders_for(it))

    def item(self, item_id):
        return next((i for i in self.items if i["id"] == item_id), None)

    def _unit(self, it, unit_id):
        return next((u for u in it["units"] if u["id"] == unit_id), {})

    def _qty_of(self, data, item_id):
        return next((i["qty"] for i in data["items"] if i["id"] == item_id), 0)

    # ── status ────────────────────────────────────────────────────────────────

    def _set_status(self, msg):
        if msg:
            self.toast.show_message(msg)

    def _set_conn(self, state, detail=""):
        self.conn_state, self.conn_detail = state, detail
        self._show_connection()

    def _show_connection(self):
        state = self.conn_state
        ago = ""
        if self.last_sync:
            mins = int((datetime.now() - self.last_sync).total_seconds() // 60)
            ago = "just now" if mins < 1 else f"{mins} min ago" if mins < 60 else self.last_sync.strftime("%H:%M")
        title, sub, color = {
            "local":      ("Saved on this computer", "Not connected to a Google Sheet", MUTED),
            "connecting": ("Connecting…", "Google Sheets", AMBER),
            "sheets":     ("Google Sheets", f"Synced {ago}" if ago else "Connected", "#5BD08F"),
            "offline":    ("Offline", "Showing the last synced data", RED),
        }[state]
        self.sidebar.set_connection(title, sub, color)
        self.sidebar.setToolTip(self.conn_detail)
        dot = {"sheets": GREEN, "local": MUTED, "connecting": AMBER, "offline": RED}[state]
        when = datetime.now().strftime("%a, %b %-d %Y")
        line = {"sheets": f"Synced {ago or 'just now'}", "local": "Saved on this computer",
                "connecting": "Connecting to Google Sheets…", "offline": "Offline — last synced data"}[state]
        html = f'<span style="color:{dot};">●</span>&nbsp; {line} &nbsp;·&nbsp; {when}'
        for page in self.pages.values():
            page.header.set_sync(html)

    # ── background runner ─────────────────────────────────────────────────────

    def _run(self, fn, on_done, on_error=None, busy_msg=None):
        """Run fn() on the worker thread (one at a time, in order)."""
        if busy_msg:
            self._set_status(busy_msg)
        task = _Task(fn)

        def done(result):
            self._tasks.discard(task)
            on_done(result)

        def failed(exc):
            self._tasks.discard(task)
            (on_error or self._on_error)(exc)

        task.signals.done.connect(done)
        task.signals.failed.connect(failed)
        self._tasks.add(task)
        self.pool.start(task)

    def _on_error(self, exc, note="Your change was not saved."):
        msg = store.describe_error(exc)
        if self._units_dlg:              # undo e.g. a status dropdown that didn't save
            self._units_dlg._shown = None
            self._units_dlg.refresh()
        if isinstance(exc, store.InventoryError):
            self.toast.hide()
            QMessageBox.warning(self, "Can't do that", msg)
            return
        if self.backend and self.backend.kind == "sheets":
            self._set_conn("offline", msg)
        self.toast.hide()
        QMessageBox.warning(self, "Problem", f"{msg}\n\n{note}".strip())

    # ── connecting & syncing ──────────────────────────────────────────────────

    def _connect(self):
        self.backend = None
        cfg = dict(self.cfg)
        self.sidebar.set_user(cfg["user_name"])
        if not cfg["sheet_url"]:
            self.backend = store.LocalBackend(cfg["user_name"])
            self.workspace = "This computer"
            self._set_conn("local")
            self._set_items(self.backend.load())
            return
        self._set_conn("connecting")
        self._run(lambda: store.SheetsBackend(cfg["sheet_url"], store.CREDS_FILE, cfg["user_name"]),
                  self._on_connected, self._on_connect_failed)

    def _on_connected(self, backend):
        self.backend = backend
        try:
            self.workspace = backend.book.title
        except Exception:
            self.workspace = "Google Sheet"
        self._run(backend.load, self._on_first_fetch, busy_msg="Loading…")

    def _on_connect_failed(self, exc):
        msg = store.describe_error(exc)
        self._set_conn("offline", msg)
        QMessageBox.warning(self, "Couldn't connect to Google Sheets",
                            msg + "\n\nShowing the last synced data. Editing is paused until "
                                  "the connection works.")

    def _on_first_fetch(self, data):
        # The sheet is the one source of truth: whatever this computer had offline is
        # replaced by it, never pushed into it (even when the sheet is empty).
        self._set_items(data, "Loaded from Google Sheets.")

    def sync_now(self):
        self._sync(quiet=False)

    def _sync(self, quiet):
        if self.backend is None:
            if not quiet and self.cfg["sheet_url"]:
                self._connect()
            return
        if self.backend.kind == "local":
            self._set_items(self.backend.load(), None if quiet else "Reloaded.")
            return
        if quiet and self._tasks:
            return      # something is already running; skip this tick
        self._run(self.backend.load,
                  lambda d: self._set_items(d, None if quiet else "Synced."),
                  on_error=(lambda exc: self._set_conn("offline", store.describe_error(exc))) if quiet
                           else (lambda exc: self._on_error(exc, note="")),
                  busy_msg=None if quiet else "Syncing…")

    def _set_items(self, data, msg=None):
        self.items, self.types = data["items"], data["types"]
        self.orders, self.loans = data["orders"], data["loans"]
        self.log = data.get("log", self.log)
        store.save_cache(dict(data, log=self.log))
        if self.backend and self.backend.kind == "sheets":
            self.last_sync = datetime.now()
            self._set_conn("sheets")
        self._refresh_all()
        if self._units_dlg:
            self._units_dlg.refresh()
        if msg:
            self._set_status(msg(data) if callable(msg) else msg)
        if store.needs_batch_migration(data) and self.backend and not self._converting:
            self._convert_batches()

    def _convert_batches(self):
        """Data from before v2.0: turn each disc batch into its own item, once."""
        self._converting = True
        n = sum(len(i["units"]) for i in self.items if self._mode(i) == store.LEGACY_BATCH)

        def done(data):
            self._converting = False
            self._set_items(data, f"Converted {n} batch{'es' if n != 1 else ''} into their own items.")

        def failed(exc):
            self._converting = False
            self._on_error(exc, note="The batches weren't converted; the app will try again on the next sync.")
        self._run(self.backend.migrate_batches, done, failed, busy_msg="Converting batches into items…")

    def _refresh_all(self):
        n_types = len({i.get("type") for i in self.items if i.get("type")})
        self.sidebar.set_workspace(self.workspace, f'{len(self.items)} items · {n_types} types')
        self.sidebar.set_user(self.cfg["user_name"])
        self.sidebar.set_badge("loans", sum(self._on_loan(i) for i in self.items))
        self.sidebar.set_badge("orders", sum(o["status"] == "ordered" for o in self.orders))
        for page in self.pages.values():
            page.refresh()
        self._show_connection()

    def apply_settings(self, cfg, new_creds=None):
        if new_creds:
            store.install_credentials(new_creds)
        reconnect = (cfg["sheet_url"] != self.cfg["sheet_url"] or bool(new_creds)
                     or cfg["user_name"] != self.cfg["user_name"])
        self.cfg = cfg
        store.save_config(cfg)
        if reconnect:
            self._connect()
        else:
            self._refresh_all()
        self._set_status("Settings saved.")

    # ── actions ───────────────────────────────────────────────────────────────

    def _do(self, fn, msg, then=None):
        """Apply a change through the backend in the background."""
        if self.backend is None:
            QMessageBox.information(self, "Not connected",
                                    "Not connected to the Google Sheet, so changes can't be saved.\n\n"
                                    "Check ⚙ Settings, or wait for the connection to come back.")
            return False

        def done(data):
            self._set_items(data, msg)
            if then:
                then(data)
        self._run(fn, done, busy_msg="Saving…")
        return True

    def _create_type(self, combo):
        """Called by a TypeCombo's “+ New type…”. Returns the new type's name, or None."""
        dlg = NewTypeDialog(combo.window())
        if dlg.exec_() != QDialog.Accepted:
            return None
        name, tracking = dlg.values()
        existing = next((t for t in self.types if t["name"].lower() == name.lower()), None)
        if existing:
            return existing["name"]
        if not self._do(lambda: self.backend.add_type(name, tracking), f'Added type "{name}".'):
            return None
        self.types.append({"name": name, "tracking": tracking})   # show it now; confirmed on save
        return name

    def new_type(self):
        dlg = NewTypeDialog(self)
        if dlg.exec_() != QDialog.Accepted:
            return
        name, tracking = dlg.values()
        self._do(lambda: self.backend.add_type(name, tracking), f'Added type "{name}".')

    def open_units(self, it):
        self._units_dlg = UnitsDialog(self, it["id"])
        self._units_dlg.exec_()
        self._units_dlg = None

    def new_item(self):
        dlg = NewItemDialog(self)
        if dlg.exec_() != QDialog.Accepted:
            return
        name, type_, qty, part, link, alert = dlg.values()
        serial = store.tracking_of({"type": type_}, self.types) == "serial"
        if any(i["name"].lower() == name.lower() for i in self.items):
            QMessageBox.warning(self, "Duplicate", f'"{name}" already exists.')
            return

        def after(data):
            it = next((i for i in data["items"] if i["name"] == name), None)
            if not it:
                return
            self.show_page("stock")
            self.pages["stock"].select(it["id"])
            if serial:                                # add each unit's serial number right away
                self.open_units(it)

        msg = f'Added "{name}".' if serial else f'Added "{name}" ×{qty}.'
        self._do(lambda: self.backend.add(name, 0 if serial else qty, type_, part, link, alert), msg,
                 then=after)

    def checkout(self, it):
        """Check out = lend. Always asks where it's going; shows up under Loans."""
        mode, item_id, name = self._mode(it), it["id"], it["name"]
        if mode == "serial" and not MoveDialog.choices(it, mode, "loan"):
            if not it["units"]:
                QMessageBox.information(self, "Nothing to check out",
                                        f'"{name}" has no serial numbers recorded yet. Add them first.')
                return self.open_units(it)
            QMessageBox.information(self, "Nothing available",
                                    f'No "{name}" available to check out.' +
                                    ("\n\nEvery unit is loaned, broken, or in repairs."
                                     if mode == "serial" else ""))
            return
        if mode == "count" and it["qty"] == 0:
            QMessageBox.information(self, "Out of stock", f'"{name}" has no stock left.')
            return
        dlg = MoveDialog(self, it, mode, "loan")
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        if mode == "serial":
            serial = self._unit(it, v["unit_id"]).get("serial")
            self._do(lambda: self.backend.loan_unit(item_id, v["unit_id"], v["note"]),
                     f'{serial} loaned → {v["note"]}.')
        else:
            self._do(lambda: self.backend.loan_stock(item_id, v["qty"], v["note"]),
                     f'Loaned {v["qty"]}× {name} → {v["note"]}.')

    def return_item(self, it):
        if self._mode(it) == "serial":
            if not MoveDialog.choices(it, "serial", "return"):
                QMessageBox.information(self, "Nothing on loan", f'No "{it["name"]}" units are on loan.')
                return
            return self.return_unit(it["id"], None)
        loans = self._open_loans_for(it)
        if not loans:
            QMessageBox.information(self, "Nothing on loan", f'No "{it["name"]}" is on loan.')
            return
        self.return_loan(loans[0]["id"])

    def return_unit(self, item_id, unit_id, parent=None):
        it = self.item(item_id)
        if it is None:
            return
        dlg = MoveDialog(parent or self, it, "serial", "return")
        dlg.unit.setCurrentIndex(max(0, dlg.unit.findData(unit_id)))
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        serial = self._unit(it, v["unit_id"]).get("serial")
        self._do(lambda: self.backend.return_unit(item_id, v["unit_id"], v["status"], v["note"]),
                 f'{serial} returned ({v["status"]}).')

    def return_loan(self, loan_id, parent=None):
        ln = next((x for x in self.loans if x["id"] == loan_id), None)
        it = self.item(ln["item_id"]) if ln else None
        if it is None:
            QMessageBox.warning(parent or self, "Item not found",
                                "That item is no longer in the inventory, so the loan can't be returned.")
            return
        dlg = MoveDialog(parent or self, it, self._mode(it), "return", self.loans)
        dlg.unit.setCurrentIndex(max(0, dlg.unit.findData(loan_id)))
        if dlg.exec_() != QDialog.Accepted: return
        v, name = dlg.values(), it["name"]
        self._do(lambda: self.backend.return_stock(v["unit_id"], v["qty"], v["note"]),
                 f'Returned {v["qty"]}× {name}.')

    def restock(self, it):
        mode, item_id, name = self._mode(it), it["id"], it["name"]
        if mode == "serial":
            QMessageBox.information(self, "Add units", f'"{name}" is tracked by serial number.\n\n'
                                    "Add the new units with their serial numbers.")
            return self.open_units(it)
        dlg = MoveDialog(self, it, mode, "restock")
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        self._do(lambda: self.backend.adjust(item_id, v["qty"], v["note"]),
                 lambda d: f'Restocked "{name}" +{v["qty"]} → {self._qty_of(d, item_id)} in stock.')

    def remove_stock(self, it):
        """Take stock out for good (used up, broken, sold). Not tracked as a loan."""
        mode, item_id, name = self._mode(it), it["id"], it["name"]
        if (mode == "serial" and not MoveDialog.choices(it, mode, "remove")) or \
                (mode != "serial" and it["qty"] == 0):
            QMessageBox.information(self, "Nothing to remove", f'No "{name}" in stock to remove.')
            return
        dlg = MoveDialog(self, it, mode, "remove")
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        if mode == "serial":
            serial = self._unit(it, v["unit_id"]).get("serial")
            self._do(lambda: self.backend.remove_unit(item_id, v["unit_id"], v["note"]),
                     f"Removed {serial} from inventory.")
        else:
            self._do(lambda: self.backend.adjust(item_id, -v["qty"], v["note"], action="remove"),
                     lambda d: f'Removed {v["qty"]}× {name} — {self._qty_of(d, item_id)} left.')

    def edit(self, it):
        dlg = ItemDialog(self, it)
        if dlg.exec_() != QDialog.Accepted: return
        name, type_, part, link, alert = dlg.values()
        old_mode = self._mode(it)
        new_mode = store.tracking_of(dict(it, type=type_), self.types)
        if new_mode != old_mode:
            if it["units"]:
                QMessageBox.warning(self, "Can't change type",
                                    f'"{it["name"]}" has serial numbers recorded. Remove '
                                    "them first, or pick a type that is tracked the same way.")
                return
            if old_mode == "count" and it["qty"] > 0:
                reply = QMessageBox.question(
                    self, "Change type",
                    f'"{it["name"]}" currently has a quantity of {it["qty"]}.\n\n'
                    f"As a {type_}, its quantity will come from the serial numbers you add. Continue?",
                    QMessageBox.Yes | QMessageBox.No)
                if reply != QMessageBox.Yes: return
        item_id = it["id"]
        then = (lambda d: self.open_units(self.item(item_id))) \
            if new_mode != old_mode and new_mode == "serial" else None
        self._do(lambda: self.backend.edit_item(item_id, name, type_, link, part, alert), f'Saved "{name}".',
                 then=then)

    def delete_item(self, it):
        reply = QMessageBox.question(self, "Delete item",
                                     f'Delete "{it["name"]}" and everything recorded under it?\n\n'
                                     "This can't be undone. (To take some stock out, use Remove instead.)",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes: return
        item_id, name = it["id"], it["name"]
        self._do(lambda: self.backend.remove(item_id), f'Deleted "{name}".')

    def order(self, it=None):
        if it is None:                                  # "+ New order" with no item chosen yet
            names = sorted((i["name"] for i in self.items), key=str.lower)
            if not names:
                QMessageBox.information(self, "No items", "Add an item first.")
                return
            name, ok = QInputDialog.getItem(self, "New order", "Item to order:", names, 0, False)
            if not ok:
                return
            it = next(i for i in self.items if i["name"] == name)
        dlg = OrderDialog(self, it)
        if dlg.exec_() != QDialog.Accepted: return
        item_id, name, v = it["id"], it["name"], dlg.values()
        self._do(lambda: self.backend.add_order(item_id, **v), f'Ordered {v["qty"]}× {name}.')

    def receive_order(self, o, parent=None):
        it = self.item(o["item_id"])
        parent = parent or self
        if it is None:
            QMessageBox.warning(parent, "Item not found",
                                f'"{o["item"]}" is no longer in the inventory. You can cancel this order.')
            return
        mode, order_id = self._mode(it), o["id"]
        if mode == "serial":
            reply = QMessageBox.question(
                parent, "Mark received",
                f'Mark {o["qty"]}× "{it["name"]}" as received?\n\n'
                "Next, add the serial numbers of the new units.", QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes: return
            item_id = it["id"]
            self._do(lambda: self.backend.receive_order(order_id), f'Received {o["qty"]}× {it["name"]}.',
                     then=lambda d: self.open_units(self.item(item_id)))
            return
        dlg = ReceiveDialog(parent, o, it)
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        self._do(lambda: self.backend.receive_order(order_id, **v),
                 f'Received {v["qty"]}× {it["name"]}.')

    def cancel_order(self, o, parent=None):
        reply = QMessageBox.question(parent or self, "Cancel order",
                                     f'Cancel the order for {o["qty"]}× "{o["item"]}"?',
                                     QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes: return
        order_id = o["id"]
        self._do(lambda: self.backend.cancel_order(order_id), f'Cancelled order for {o["item"]}.')

    # ── updates ───────────────────────────────────────────────────────────────

    def _check_for_update(self, manual=False):
        """Look for a newer release on GitHub: at launch, every hour, and on demand.
        A new release pops up on its own (unless snoozed with "Ask me later")."""
        task = _Task(fetch_update)

        def got(result):
            self._net_tasks.discard(task)
            tag, notes = result
            if _version_tuple(tag) > _version_tuple(APP_VERSION):
                self.latest, self.latest_notes = tag, notes
                self.sidebar.show_update(tag)
                if manual:
                    self._install_update()
                elif not (self._snooze[0] == tag and time.time() < self._snooze[1]):
                    self._offer_update()
            elif manual:
                QMessageBox.information(self, "No updates", f"You have the latest version (v{APP_VERSION}).")

        def failed(exc):
            self._net_tasks.discard(task)
            if manual:
                reply = QMessageBox.question(
                    self, "Couldn't check for updates",
                    f"Couldn't reach GitHub to check for updates ({type(exc).__name__}).\n\n"
                    "Open the releases page in your browser instead?", QMessageBox.Yes | QMessageBox.No)
                if reply == QMessageBox.Yes:
                    _open_link(f"https://github.com/{REPO}/releases/latest")

        task.signals.done.connect(got)
        task.signals.failed.connect(failed)
        self._net_tasks.add(task)
        self.net_pool.start(task)

    def _offer_update(self):
        """Pop the update up, but not over another window the user is busy in."""
        if self._offering:
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            QTimer.singleShot(30_000, self._offer_update)
            return
        self._install_update()

    def _install_update(self):
        if not self.latest or self._offering:
            return
        self._offering = True
        try:
            dlg = UpdateDialog(self, self.latest_notes, self.latest)
            if dlg.exec_() != UpdateDialog.Accepted:
                self._snooze = (self.latest, time.time() + SNOOZE_HOURS * 3600)
                return
        finally:
            self._offering = False
        if not (getattr(sys, "frozen", False) and sys.platform == "darwin"):
            _open_link(f"https://github.com/{REPO}/releases/latest")      # running from source
            return
        self._set_status("Updating… the app will reopen by itself.")
        self.pool.waitForDone(10_000)          # let an in-flight save finish first
        subprocess.Popen(["/bin/bash", "-c", INSTALL_CMD], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        QTimer.singleShot(800, QApplication.quit)

    def _whats_new(self):
        """The first time a new version opens, show what changed since the last one used."""
        seen = self.cfg.get("seen_version")
        if seen == APP_VERSION:
            return
        if seen:
            notes = changelog_since(seen)
        elif self.cfg.get("sheet_url"):        # updated from a version that didn't record this
            notes = changelog_since(None)
        else:                                  # a brand-new install
            notes = ""
        self.cfg["seen_version"] = APP_VERSION
        store.save_config(self.cfg)
        if notes:
            UpdateDialog(self, notes).exec_()

    def closeEvent(self, event):
        self.pool.waitForDone(5000)     # let an in-flight save finish
        super().closeEvent(event)
