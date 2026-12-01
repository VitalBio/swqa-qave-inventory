"""
Data layer for Qave Inventory.

Two interchangeable backends share the same operations:
  • LocalBackend  – a JSON file in the app's data folder (no setup needed)
  • SheetsBackend – a shared Google Sheet, accessed with a service account

Every operation re-reads the current data before changing it, so edits made
by other people (or typed straight into the sheet) are never overwritten.

Each item has a type, and each type has a tracking mode:
  • count  – just a quantity (e.g. Cables, Disc)
  • serial – one "unit" per serial number, each with a status (e.g. Test Bench)
For serial items, the item's qty is the number of units. Any item can have a
part number (e.g. a disc lot's 1001033-01E).

Before v2.0 there was a third mode, "batch" (an item holding nickname + serial +
quantity batches). migrate_batches() turns each batch into its own counted item.

Checking out always means lending: serial units are marked "loaned"; counted
items get a loan record (the Loans tab) and their stock goes down until they're
returned. Removing stock (used up, broken, …) is separate.

Orders track stock that has been ordered but not yet received: quantity,
where to order it (link), and a note. Receiving an order adds the stock.
"""

import csv, getpass, json, os, shutil, sys, uuid
from datetime import datetime

APP_NAME = "QaveInventory"
TIME_FMT = "%Y-%m-%d %H:%M"

INV_HEADERS  = ["id", "name", "type", "part_number", "qty", "alert_at", "order_link", "updated_at",
                "updated_by"]
UNIT_HEADERS = ["id", "item_id", "item", "nickname", "serial", "qty", "status", "notes",
                "loaned_to", "loaned_at", "loaned_by", "updated_at", "updated_by"]
TYPE_HEADERS = ["name", "tracking"]
LOAN_HEADERS = ["id", "item_id", "item", "unit_id", "batch", "qty", "loaned_to", "status",
                "loaned_at", "loaned_by", "returned_at", "returned_by"]
ORDER_HEADERS = ["id", "item_id", "item", "qty", "link", "note", "status",
                 "ordered_at", "ordered_by", "received_at", "received_by"]
LOG_HEADERS  = ["timestamp", "user", "action", "item", "change", "qty_after", "note"]

TRACKING = {"count":  "Count only",
            "serial": "Serial number per unit"}
LEGACY_BATCH = "batch"                 # pre-v2.0 tracking mode, converted by migrate_batches()
DEFAULT_TYPES = [{"name": "Test Bench",  "tracking": "serial"},
                 {"name": "TBox",        "tracking": "serial"},
                 {"name": "Instruments", "tracking": "serial"},
                 {"name": "Cables",      "tracking": "count"},
                 {"name": "Disc",        "tracking": "count"}]
STATUSES  = ["working", "loaned", "broken", "in repairs", "dormant"]
LOG_KEEP  = 2000                           # change-log entries kept in memory for history and charts
LOANABLE  = ("working", "dormant")       # statuses a unit can be checked out from


# ── files & config ────────────────────────────────────────────────────────────

def _data_dir():
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path

DATA_DIR    = _data_dir()
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
CACHE_FILE  = os.path.join(DATA_DIR, "inventory_data.json")
CREDS_FILE  = os.path.join(DATA_DIR, "service_account.json")
LOCAL_LOG   = os.path.join(DATA_DIR, "log.csv")

DEFAULTS = {"sheet_url": "", "user_name": getpass.getuser(), "low_stock": 3}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg

def save_config(cfg):
    _write_json(CONFIG_FILE, cfg)

def load_cache():
    """Returns {"items": [...], "types": [...]}."""
    _migrate_legacy_data()
    try:
        with open(CACHE_FILE) as f:
            raw = json.load(f)
    except (OSError, ValueError):
        raw = {}
    if isinstance(raw, list):                   # older versions stored just the items
        raw = {"items": raw}
    items = [i for i in raw.get("items", []) if isinstance(i, dict) and i.get("name")]
    for i in items:
        i.setdefault("type", "")
        i.setdefault("order_link", "")
        i.setdefault("part_number", "")
        i["alert_at"] = alert_value(i.get("alert_at"))
        for u in i.setdefault("units", []):
            for k, v in (("nickname", ""), ("qty", 1), ("status", "working"),
                         ("notes", ""), ("loaned_to", ""), ("loaned_at", ""), ("loaned_by", "")):
                u.setdefault(k, v)
    return {"items": items, "types": raw.get("types") or [dict(t) for t in DEFAULT_TYPES],
            "orders": raw.get("orders", []), "loans": raw.get("loans", []),
            "log": raw.get("log", [])}

def save_cache(data):
    _write_json(CACHE_FILE, data)

def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)

def _migrate_legacy_data():
    """Earlier versions kept inventory_data.json in the working directory."""
    if os.path.exists(CACHE_FILE):
        return
    for d in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        old = os.path.join(d, "inventory_data.json")
        if os.path.isfile(old):
            shutil.copy(old, CACHE_FILE)
            return

def service_account_email(path=CREDS_FILE):
    try:
        with open(path) as f:
            return json.load(f).get("client_email", "")
    except (OSError, ValueError, AttributeError):
        return ""

def install_credentials(src):
    shutil.copy(src, CREDS_FILE)
    os.chmod(CREDS_FILE, 0o600)


# ── errors ────────────────────────────────────────────────────────────────────

class InventoryError(Exception):
    """A problem the user can fix (duplicate name, not enough stock, …)."""

def describe_error(exc):
    """Turn any exception from a backend into a message a person can act on."""
    if isinstance(exc, InventoryError):
        return str(exc)
    import gspread, google.auth.exceptions as gauth
    email = service_account_email()
    share = f"\n\nMake sure the sheet is shared with:\n{email}\n(as an Editor)." if email else ""
    if isinstance(exc, FileNotFoundError):
        return "No Google service-account key installed. Add one in ⚙ Settings."
    if isinstance(exc, (gspread.exceptions.SpreadsheetNotFound,
                        gspread.exceptions.NoValidUrlKeyFound)):
        return "Couldn't find that Google Sheet. Check the link in ⚙ Settings." + share
    if isinstance(exc, PermissionError):
        return "No permission to open the Google Sheet." + share
    if isinstance(exc, gspread.exceptions.APIError):
        code = exc.response.status_code
        if code == 403:
            return "No permission to edit the Google Sheet." + share
        if code == 429:
            return "Google Sheets is rate-limiting requests. Wait a minute and try again."
        return f"Google Sheets error ({code}): {exc}"
    if isinstance(exc, gauth.RefreshError):
        return "Google rejected the service-account key. It may have been deleted — add a new one in ⚙ Settings."
    if isinstance(exc, (gauth.TransportError, OSError)):
        return "Couldn't reach Google Sheets. Check your internet connection."
    return f"{type(exc).__name__}: {exc}"


# ── helpers ───────────────────────────────────────────────────────────────────

def _now():
    return datetime.now().strftime(TIME_FMT)

def _to_int(text):
    try:
        return max(0, int(float(str(text).replace(",", "").strip() or 0)))
    except ValueError:
        return 0

def alert_value(v):
    """An item's own low-stock alert level as an int, or "" for "use the default"."""
    text = str(v if v is not None else "").strip()
    return int(float(text)) if text.replace(".", "", 1).isdigit() else ""

def needs_batch_migration(data):
    """True while any type still tracks batches (data from before v2.0)."""
    return any(t.get("tracking") == LEGACY_BATCH for t in data.get("types", []))

def tracking_of(item, types):
    """"count" or "serial" for an item, based on its type ("batch" for unconverted old data)."""
    name = (item.get("type") or "").lower()
    for t in types:
        if t["name"].lower() == name:
            return t["tracking"]
    return "serial" if item.get("units") else "count"   # untyped items from older versions

def unit_label(item, unit):
    if unit.get("nickname"):
        return f'{item["name"]} ({unit["nickname"]} · {unit["serial"]})'
    return f'{item["name"]} ({unit["serial"]})'


# ── shared operations ─────────────────────────────────────────────────────────

class Backend:
    kind = ""

    def __init__(self, user):
        self.user = user or getpass.getuser()
        self.types = [dict(t) for t in DEFAULT_TYPES]
        self.orders = []
        self.loans = []
        self.log_rows = []          # the change log, newest last (the latest LOG_KEEP entries)

    # Subclasses implement these. Operations mutate the list returned by
    # fetch() first, then call the matching primitive to persist the change.
    def fetch(self): raise NotImplementedError
    def _insert(self, items): raise NotImplementedError
    def _update(self, item): raise NotImplementedError
    def _delete(self, item): raise NotImplementedError
    def _insert_units(self, item, units): raise NotImplementedError
    def _update_units(self, item, units): raise NotImplementedError
    def _delete_units(self, units): raise NotImplementedError
    def _insert_type(self, t): raise NotImplementedError
    def _update_type(self, t): raise NotImplementedError
    def _insert_order(self, order): raise NotImplementedError
    def _update_orders(self, orders): raise NotImplementedError
    def _insert_loan(self, loan): raise NotImplementedError
    def _update_loans(self, loans): raise NotImplementedError
    def _log(self, action, name, change, qty_after, note=""): raise NotImplementedError

    def load(self):
        """Everything, including the change log (read here, not on every operation)."""
        items = self.fetch()
        try:
            self.log_rows = self._read_log()[-LOG_KEEP:]
        except Exception as exc:                 # history is nice to have; keep what we had
            print("Could not read the log:", exc, file=sys.stderr)
        return self._result(items)

    def _read_log(self): raise NotImplementedError

    def _remember(self, action, name, change, qty_after, note):
        self.log_rows.append({"timestamp": _now(), "user": self.user, "action": action, "item": name,
                              "change": str(change), "qty_after": str(qty_after), "note": note or ""})
        del self.log_rows[:-LOG_KEEP]

    def _result(self, items):
        return {"items": items, "types": list(self.types), "orders": list(self.orders),
                "loans": list(self.loans), "log": list(self.log_rows)}

    def _stamp(self, obj):
        obj["updated_at"] = _now()
        obj["updated_by"] = self.user
        return obj

    def _tracking(self, it):
        return tracking_of(it, self.types)

    def _recount(self, it):
        mode = self._tracking(it)
        if mode == "serial":
            it["qty"] = len(it["units"])

    def _find(self, items, item_id):
        it = next((i for i in items if i["id"] == item_id), None)
        if it is None:
            raise InventoryError("That item no longer exists — someone may have removed it.")
        return it

    def _find_unit(self, it, unit_id):
        u = next((u for u in it["units"] if u["id"] == unit_id), None)
        if u is None:
            raise InventoryError("That unit no longer exists — someone may have removed it.")
        return u

    def _check_unit(self, items, it, serial, unit_id=None):
        for i in items:                         # serial numbers: unique everywhere
            if self._tracking(i) != "serial":
                continue
            for u in i["units"]:
                if u["serial"].lower() == serial.lower() and u["id"] != unit_id:
                    raise InventoryError(f'Serial number "{serial}" is already used by {i["name"]}.')

    # ── types ──

    def add_type(self, name, tracking):
        items = self.fetch()
        if any(t["name"].lower() == name.lower() for t in self.types):
            raise InventoryError(f'Type "{name}" already exists.')
        t = {"name": name, "tracking": tracking}
        self.types.append(t)
        self._insert_type(t)
        self._log("add type", name, TRACKING[tracking], "")
        return self._result(items)

    # ── items ──

    def add(self, name, qty, type_="", part_number="", order_link="", alert_at=""):
        items = self.fetch()
        if any(i["name"].lower() == name.lower() for i in items):
            raise InventoryError(f'"{name}" already exists.')
        item = {"id": str(uuid.uuid4()), "name": name, "type": type_, "part_number": part_number,
                "qty": qty, "alert_at": alert_value(alert_at), "order_link": order_link, "units": []}
        self._recount(item)
        items.append(self._stamp(item))
        self._insert([item])
        self._log("add", name, f"+{item['qty']}", item["qty"], type_)
        return self._result(items)

    def adjust(self, item_id, delta, note="", action=None):
        items = self.fetch()
        it = self._find(items, item_id)
        if self._tracking(it) != "count":
            raise InventoryError(f'"{it["name"]}" is tracked by serial number.')
        if it["qty"] + delta < 0:
            raise InventoryError(f'Only {it["qty"]} × "{it["name"]}" left.')
        it["qty"] += delta
        self._update(self._stamp(it))
        self._log(action or ("remove" if delta < 0 else "restock"), it["name"], f"{delta:+d}",
                  it["qty"], note)
        return self._result(items)

    def edit_item(self, item_id, name, type_, order_link=None, part_number=None, alert_at=None):
        items = self.fetch()
        it = self._find(items, item_id)
        if any(i["name"].lower() == name.lower() and i["id"] != item_id for i in items):
            raise InventoryError(f'"{name}" already exists.')
        if it["units"] and tracking_of(dict(it, type=type_), self.types) != self._tracking(it):
            raise InventoryError(
                f'"{it["name"]}" has serial numbers recorded. Remove them before '
                "switching to a type that is tracked differently.")
        diff = []
        if name != it["name"]:
            diff.append(f'{it["name"]} → {name}')
        if type_ != it.get("type", ""):
            diff.append(f'type: {it.get("type") or "—"} → {type_ or "—"}')
        if order_link is not None and order_link != it.get("order_link", ""):
            diff.append("order link")
            it["order_link"] = order_link
        if part_number is not None and part_number != it.get("part_number", ""):
            diff.append(f'part number: {it.get("part_number") or "—"} → {part_number or "—"}')
            it["part_number"] = part_number
        if alert_at is not None and alert_value(alert_at) != alert_value(it.get("alert_at")):
            new = alert_value(alert_at)
            diff.append(f'alert at: {it.get("alert_at") if it.get("alert_at") != "" else "default"} → '
                        f'{new if new != "" else "default"}')
            it["alert_at"] = new
        if not diff:
            return self._result(items)
        renamed = name != it["name"]
        it["name"], it["type"] = name, type_
        self._recount(it)
        self._update(self._stamp(it))
        if it["units"]:
            self._update_units(it, it["units"])
        if renamed:
            mine = [o for o in self.orders if o["item_id"] == it["id"]]
            for o in mine:
                o["item"] = name
            if mine:
                self._update_orders(mine)
            lent = [ln for ln in self.loans if ln["item_id"] == it["id"]]
            for ln in lent:
                ln["item"] = name
            if lent:
                self._update_loans(lent)
        self._log("edit", name, "; ".join(diff), it["qty"])
        return self._result(items)

    def remove(self, item_id):
        items = self.fetch()
        it = self._find(items, item_id)
        items.remove(it)
        if it["units"]:
            self._delete_units(it["units"])
        self._delete(it)
        self._log("remove", it["name"], f"-{it['qty']}", 0)
        return self._result(items)

    # ── serial-numbered units ──

    def add_unit(self, item_id, serial, status="working", notes=""):
        items = self.fetch()
        it = self._find(items, item_id)
        mode = self._tracking(it)
        if mode == "count":
            raise InventoryError(f'"{it["name"]}" is counted, not tracked by serial number. '
                                 "Change its type first.")
        self._check_unit(items, it, serial)
        unit = self._stamp({"id": str(uuid.uuid4()), "serial": serial, "nickname": "", "qty": 1,
                            "status": status or "working", "notes": notes, "loaned_to": ""})
        it["units"].append(unit)
        self._recount(it)
        self._insert_units(it, [unit])
        self._update(self._stamp(it))
        self._log("add unit", unit_label(it, unit), unit["status"], it["qty"])
        return self._result(items)

    def update_unit(self, item_id, unit_id, **changes):
        """changes: any of serial=, status=, notes="""
        items = self.fetch()
        it = self._find(items, item_id)
        u = self._find_unit(it, unit_id)
        if "serial" in changes:
            self._check_unit(items, it, changes["serial"], unit_id)
        if changes.get("status", "loaned") != "loaned":           # no longer on loan
            changes.update(loaned_to="", loaned_at="", loaned_by="")
        elif changes.get("status") == "loaned" and u["status"] != "loaned":
            changes.update(loaned_at=_now(), loaned_by=self.user)
        diff = []
        for k, v in changes.items():
            if u.get(k, "") != v:
                if k not in ("loaned_at", "loaned_by"):       # bookkeeping, not worth logging
                    diff.append(f'{k}: {u.get(k) or "—"} → {v or "—"}')
                u[k] = v
        if diff:
            self._recount(it)
            self._update_units(it, [self._stamp(u)])
            self._update(self._stamp(it))
            self._log("edit unit", unit_label(it, u), "; ".join(diff), it["qty"])
        return self._result(items)

    def remove_unit(self, item_id, unit_id, note=""):
        items = self.fetch()
        it = self._find(items, item_id)
        u = self._find_unit(it, unit_id)
        it["units"].remove(u)
        self._recount(it)
        self._delete_units([u])
        self._update(self._stamp(it))
        self._log("remove unit", unit_label(it, u), f"-{u['qty']}", it["qty"], note)
        return self._result(items)

    def loan_unit(self, item_id, unit_id, loaned_to):
        """Check out one serial-numbered unit: it's marked "loaned"."""
        items = self.fetch()
        it = self._find(items, item_id)
        u = self._find_unit(it, unit_id)
        if u["status"] == "loaned":
            raise InventoryError(f'{u["serial"]} is already on loan ({u["loaned_to"] or "no note"}).')
        u.update(status="loaned", loaned_to=loaned_to, loaned_at=_now(), loaned_by=self.user)
        self._update_units(it, [self._stamp(u)])
        self._update(self._stamp(it))
        self._log("loan", unit_label(it, u), "loaned", it["qty"], loaned_to)
        return self._result(items)

    def return_unit(self, item_id, unit_id, status="working", note=""):
        items = self.fetch()
        it = self._find(items, item_id)
        u = self._find_unit(it, unit_id)
        if u["status"] != "loaned":
            raise InventoryError(f'{u["serial"]} is not on loan.')
        was = u["loaned_to"]
        u.update(status=status, loaned_to="", loaned_at="", loaned_by="")
        self._update_units(it, [self._stamp(u)])
        self._update(self._stamp(it))
        self._log("return", unit_label(it, u), f"returned from {was}" if was else "returned",
                  it["qty"], note)
        return self._result(items)

    # ── loans of counted items ──

    def loan_stock(self, item_id, qty, loaned_to):
        """Lend qty of a counted item: stock goes down, a loan is recorded."""
        items = self.fetch()
        it = self._find(items, item_id)
        if it["qty"] < qty:
            raise InventoryError(f'Only {it["qty"]} × "{it["name"]}" left.')
        it["qty"] -= qty
        self._update(self._stamp(it))
        loan = {"id": str(uuid.uuid4()), "item_id": it["id"], "item": it["name"],
                "unit_id": "", "batch": "", "qty": qty, "loaned_to": loaned_to,
                "status": "loaned", "loaned_at": _now(), "loaned_by": self.user,
                "returned_at": "", "returned_by": ""}
        self.loans.append(loan)
        self._insert_loan(loan)
        self._log("loan", it["name"], f"-{qty}", it["qty"], loaned_to)
        return self._result(items)

    def return_stock(self, loan_id, qty=None, note=""):
        """Return all (or qty) of a loan; the stock goes back where it came from."""
        items = self.fetch()
        ln = next((x for x in self.loans if x["id"] == loan_id and x["status"] == "loaned"), None)
        if ln is None:
            raise InventoryError("That loan was already returned.")
        qty = ln["qty"] if qty is None else min(qty, ln["qty"])
        it = self._find(items, ln["item_id"])
        it["qty"] += qty
        self._update(self._stamp(it))
        ln["qty"] -= qty
        if ln["qty"] == 0:
            ln.update(status="returned", qty=qty, returned_at=_now(), returned_by=self.user)
        self._update_loans([ln])
        self._log("return", it["name"], f"+{qty} from {ln['loaned_to']}", it["qty"], note)
        return self._result(items)

    # ── orders ──

    def _find_order(self, order_id):
        o = next((o for o in self.orders if o["id"] == order_id), None)
        if o is None:
            raise InventoryError("That order no longer exists.")
        if o["status"] != "ordered":
            raise InventoryError(f'That order was already marked {o["status"]}.')
        return o

    def add_order(self, item_id, qty, link="", note="", save_link=True):
        items = self.fetch()
        it = self._find(items, item_id)
        if save_link and link and link != it.get("order_link", ""):
            it["order_link"] = link
            self._update(self._stamp(it))
        order = {"id": str(uuid.uuid4()), "item_id": it["id"], "item": it["name"], "qty": qty,
                 "link": link, "note": note, "status": "ordered", "ordered_at": _now(),
                 "ordered_by": self.user, "received_at": "", "received_by": ""}
        self.orders.append(order)
        self._insert_order(order)
        self._log("order", it["name"], f"{qty} ordered", it["qty"], note)
        return self._result(items)

    def receive_order(self, order_id, qty=None):
        """Mark an order received and add its stock. Counted items: qty is added.
        Serial items: no stock change; the new units are added with their serial
        numbers afterwards."""
        items = self.fetch()
        o = self._find_order(order_id)
        it = self._find(items, o["item_id"])
        qty = o["qty"] if qty is None else qty
        mode = self._tracking(it)
        if mode != "serial":
            it["qty"] += qty
            self._update(self._stamp(it))
        o.update(status="received", qty=qty, received_at=_now(), received_by=self.user)
        self._update_orders([o])
        self._log("received", it["name"], f"+{qty}", it["qty"], o["note"])
        return self._result(items)

    def cancel_order(self, order_id):
        items = self.fetch()
        o = self._find_order(order_id)
        o.update(status="cancelled", received_at=_now(), received_by=self.user)
        self._update_orders([o])
        self._log("cancel order", o["item"], f'{o["qty"]} cancelled', "", o["note"])
        return self._result(items)

    # ── converting old batches ──

    def migrate_batches(self):
        """Turn each batch (pre-v2.0) into its own counted item named "<item> · <nickname>",
        with the batch's serial number as its part number. Loans and open orders move with
        them, the old items and batch rows are removed, and batch types become count-only."""
        items = self.fetch()
        batch_types = [t for t in self.types if t["tracking"] == LEGACY_BATCH]
        if not batch_types:
            return self._result(items)
        parents = [i for i in items if self._tracking(i) == LEGACY_BATCH and i["units"]]
        names = {i["name"].lower() for i in items}
        made = {}                                       # old batch id → its new item
        for it in parents:
            for u in it["units"]:
                base = f'{it["name"]} · {u.get("nickname") or u["serial"]}'
                name = base if base.lower() not in names else f'{base} ({u["serial"]})'
                names.add(name.lower())
                made[u["id"]] = self._stamp({
                    "id": str(uuid.uuid4()), "name": name, "type": it.get("type", ""),
                    "part_number": u["serial"], "qty": _to_int(u["qty"]), "alert_at": "",
                    "order_link": it.get("order_link", ""), "units": []})
        new_items = list(made.values())
        if new_items:                                   # added at the bottom: old rows keep their place
            items.extend(new_items)
            self._insert(new_items)

        moved = []
        for ln in self.loans:
            if ln.get("unit_id") in made:
                new = made[ln["unit_id"]]
                ln.update(item_id=new["id"], item=new["name"], unit_id="", batch="")
                moved.append(ln)
        if moved:
            self._update_loans(moved)
        moved = []
        for o in self.orders:
            parent = next((p for p in parents if p["id"] == o["item_id"]), None)
            if parent and o["status"] == "ordered":
                new = made[parent["units"][0]["id"]]
                o.update(item_id=new["id"], item=new["name"])
                moved.append(o)
        if moved:
            self._update_orders(moved)

        self._delete_units([u for p in parents for u in p["units"]])
        rows = getattr(self, "_rows", {})
        for p in sorted(parents, key=lambda p: rows.get(p["id"], 0), reverse=True):   # bottom-up
            items.remove(p)
            self._delete(p)
        for t in batch_types:
            t["tracking"] = "count"
            self._update_type(t)
        for new in new_items:
            self._log("convert batch", new["name"], f'+{new["qty"]}', new["qty"],
                      f'from batches; part number {new["part_number"]}')
        return self._result(items)

    def upload(self, local_items, local_types=(), local_orders=(), local_loans=()):
        """Copy items and types (e.g. from local mode) in, skipping names that exist."""
        items = self.fetch()
        for t in local_types:
            if not any(x["name"].lower() == t["name"].lower() for x in self.types):
                self.types.append(dict(t))
                self._insert_type(t)
        names = {i["name"].lower() for i in items}
        new = []
        for i in local_items:
            if i["name"].lower() in names:
                continue
            it = {"id": i.get("id") or str(uuid.uuid4()), "name": i["name"],
                  "type": i.get("type", ""), "qty": _to_int(i["qty"]),
                  "order_link": i.get("order_link", ""), "part_number": i.get("part_number", ""),
                  "alert_at": alert_value(i.get("alert_at")),
                  "units": [dict(u) for u in i.get("units", [])]}
            self._recount(it)
            new.append(self._stamp(it))
        if new:
            items.extend(new)
            self._insert(new)
            for it in new:
                if it["units"]:
                    self._insert_units(it, it["units"])
            self._log("import", f"{len(new)} items", "", "")
        known = {o["id"] for o in self.orders}
        ids = {i["id"] for i in items}
        for o in local_orders:
            if o["id"] not in known and o["item_id"] in ids:
                self.orders.append(dict(o))
                self._insert_order(o)
        known = {ln["id"] for ln in self.loans}
        for ln in local_loans:
            if ln["id"] not in known and ln["item_id"] in ids:
                self.loans.append(dict(ln))
                self._insert_loan(ln)
        return self._result(items)


# ── local file ────────────────────────────────────────────────────────────────

class LocalBackend(Backend):
    kind = "local"

    def fetch(self):
        self._data = load_cache()
        self.types = self._data["types"]
        self.orders = self._data["orders"]
        self.loans = self._data["loans"]
        return self._data["items"]

    def _save(self, *_):
        save_cache(self._data)

    _insert = _update = _delete = _save
    _insert_units = _update_units = _delete_units = _insert_type = _update_type = _save
    _insert_order = _update_orders = _insert_loan = _update_loans = _save

    def _read_log(self):
        try:
            with open(LOCAL_LOG, newline="") as f:
                return [{h: (r.get(h) or "") for h in LOG_HEADERS} for r in csv.DictReader(f)]
        except OSError:
            return []

    def _log(self, action, name, change, qty_after, note=""):
        self._remember(action, name, change, qty_after, note)
        new = not os.path.exists(LOCAL_LOG)
        with open(LOCAL_LOG, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(LOG_HEADERS)
            w.writerow([_now(), self.user, action, name, change, qty_after, note])


# ── Google Sheets ─────────────────────────────────────────────────────────────

class SheetsBackend(Backend):
    """Uses tabs "Inventory" (one row per item), "Units" (one row per serial-
    numbered unit), "Types" (item types) and "Log" (history).

    Columns are found by header name, so they can be reordered in the sheet,
    and rows typed in by hand get their ids filled in on fetch.
    """
    kind = "sheets"

    def __init__(self, sheet_url, creds_path, user):
        super().__init__(user)
        import gspread
        gc = gspread.service_account(filename=creds_path)
        self.book = gc.open_by_url(sheet_url)
        self.inv, self._cols = self._tab("Inventory", INV_HEADERS)
        self.units, self._unit_cols = self._tab("Units", UNIT_HEADERS)
        self.types_ws, self._type_cols = self._tab("Types", TYPE_HEADERS)
        self.orders_ws, self._order_cols = self._tab("Orders", ORDER_HEADERS)
        self.loans_ws, self._loan_cols = self._tab("Loans", LOAN_HEADERS)
        self.log, self._log_cols = self._tab("Log", LOG_HEADERS)
        if len(self.types_ws.get_all_values()) <= 1:          # new sheet: add default types
            self.types_ws.append_rows([self._as_row(self._type_cols, t) for t in DEFAULT_TYPES],
                                      value_input_option="RAW", table_range="A1")
        self._rows, self._unit_rows, self._order_rows, self._loan_rows = {}, {}, {}, {}

    def _tab(self, title, headers):
        import gspread
        try:
            ws = self.book.worksheet(title)
        except gspread.WorksheetNotFound:
            tabs = self.book.worksheets()
            if title == "Inventory" and len(tabs) == 1 and not tabs[0].get_all_values():
                ws = tabs[0]                     # reuse a brand-new sheet's blank tab
                ws.update_title(title)
            else:
                ws = self.book.add_worksheet(title, rows=100, cols=len(headers))

        first = [h.strip().lower() for h in ws.row_values(1)]
        if not any(first):
            ws.update([headers], "A1")
            ws.format("1:1", {"textFormat": {"bold": True}})
            ws.freeze(rows=1)
            first = list(headers)
        else:
            if not set(headers) & set(first):
                raise InventoryError(
                    f'The "{title}" tab\'s first row should be headers: {", ".join(headers)}')
            missing = [h for h in headers if h not in first]
            if missing:
                need = len(first) + len(missing)
                if ws.col_count < need:
                    ws.add_cols(need - ws.col_count)
                start = gspread.utils.rowcol_to_a1(1, len(first) + 1)
                ws.update([missing], start)
                first += missing
        return ws, {h: first.index(h) + 1 for h in headers}

    @staticmethod
    def _as_row(cols, values):
        row = [""] * max(cols.values())
        for h, v in values.items():
            if h in cols:
                row[cols[h] - 1] = v
        return row

    def fetch(self):
        from gspread.utils import rowcol_to_a1
        inv_vals, unit_vals, type_vals, order_vals, loan_vals = (
            r.get("values", []) for r in self.book.values_batch_get(
                [f"'{ws.title}'" for ws in (self.inv, self.units, self.types_ws,
                                                  self.orders_ws, self.loans_ws)]
            )["valueRanges"])
        c, uc = self._cols, self._unit_cols
        items, self._rows, self._unit_rows = [], {}, {}
        fixes, unit_fixes = [], []

        def cells(row, cols):
            return {h: (row[i - 1].strip() if i <= len(row) else "") for h, i in cols.items()}

        self.types, self._type_rows = [], {}
        for r, row in enumerate(type_vals[1:], start=2):
            cell = cells(row, self._type_cols)
            if cell["name"] and not any(t["name"].lower() == cell["name"].lower() for t in self.types):
                tracking = cell["tracking"].lower()
                ok = tracking in TRACKING or tracking == LEGACY_BATCH
                self.types.append({"name": cell["name"], "tracking": tracking if ok else "count"})
                self._type_rows[cell["name"].lower()] = r

        for r, row in enumerate(inv_vals[1:], start=2):
            cell = cells(row, c)
            if not cell["name"]:
                continue
            item_id = cell["id"]
            if not item_id or item_id in self._rows:     # typed by hand or copy-pasted
                item_id = str(uuid.uuid4())
                fixes.append({"range": rowcol_to_a1(r, c["id"]), "values": [[item_id]]})
            items.append({"id": item_id, "name": cell["name"], "type": cell["type"],
                          "part_number": cell["part_number"], "alert_at": alert_value(cell["alert_at"]),
                          "qty": _to_int(cell["qty"]), "units": [], "order_link": cell["order_link"],
                          "updated_at": cell["updated_at"], "updated_by": cell["updated_by"]})
            self._rows[item_id] = r

        by_id = {i["id"]: i for i in items}
        by_name = {i["name"].lower(): i for i in items}
        for r, row in enumerate(unit_vals[1:], start=2):
            cell = cells(row, uc)
            it = by_id.get(cell["item_id"]) or by_name.get(cell["item"].lower())
            if not cell["serial"] or it is None:
                continue
            unit_id = cell["id"]
            if not unit_id or unit_id in self._unit_rows:
                unit_id = str(uuid.uuid4())
                unit_fixes.append({"range": rowcol_to_a1(r, uc["id"]), "values": [[unit_id]]})
            if cell["item_id"] != it["id"]:              # linked by name when typed by hand
                unit_fixes.append({"range": rowcol_to_a1(r, uc["item_id"]), "values": [[it["id"]]]})
            if cell["item"] != it["name"]:               # item was renamed in the sheet
                unit_fixes.append({"range": rowcol_to_a1(r, uc["item"]), "values": [[it["name"]]]})
            it["units"].append({"id": unit_id, "serial": cell["serial"], "nickname": cell["nickname"],
                                "qty": _to_int(cell["qty"]) if cell["qty"] else 1,
                                "status": cell["status"].lower(), "notes": cell["notes"],
                                "loaned_to": cell["loaned_to"], "loaned_at": cell["loaned_at"],
                                "loaned_by": cell["loaned_by"],
                                "updated_at": cell["updated_at"], "updated_by": cell["updated_by"]})
            self._unit_rows[unit_id] = r

        for it in items:
            if self._tracking(it) == "serial":
                for u in it["units"]:
                    u["status"] = u["status"] or "working"
            before = it["qty"]
            self._recount(it)                            # keep the sheet's qty column honest
            if it["qty"] != before:
                fixes.append({"range": rowcol_to_a1(self._rows[it["id"]], c["qty"]),
                              "values": [[it["qty"]]]})
        oc, order_fixes = self._order_cols, []
        self.orders, self._order_rows = [], {}
        for r, row in enumerate(order_vals[1:], start=2):
            cell = cells(row, oc)
            it = by_id.get(cell["item_id"]) or by_name.get(cell["item"].lower())
            if not (cell["item"] or it):
                continue
            order_id = cell["id"]
            if not order_id or order_id in self._order_rows:
                order_id = str(uuid.uuid4())
                order_fixes.append({"range": rowcol_to_a1(r, oc["id"]), "values": [[order_id]]})
            if it and cell["item_id"] != it["id"]:
                order_fixes.append({"range": rowcol_to_a1(r, oc["item_id"]), "values": [[it["id"]]]})
            if it and cell["item"] != it["name"]:
                order_fixes.append({"range": rowcol_to_a1(r, oc["item"]), "values": [[it["name"]]]})
            status = cell["status"].lower() or "ordered"
            self.orders.append(dict(cell, id=order_id, item_id=it["id"] if it else cell["item_id"],
                                    item=it["name"] if it else cell["item"],
                                    qty=_to_int(cell["qty"]) or 1,
                                    status=status if status in ("ordered", "received", "cancelled")
                                    else "ordered"))
            self._order_rows[order_id] = r

        lc, loan_fixes = self._loan_cols, []
        self.loans, self._loan_rows = [], {}
        for r, row in enumerate(loan_vals[1:], start=2):
            cell = cells(row, lc)
            it = by_id.get(cell["item_id"]) or by_name.get(cell["item"].lower())
            if not (cell["item"] or it):
                continue
            loan_id = cell["id"]
            if not loan_id or loan_id in self._loan_rows:
                loan_id = str(uuid.uuid4())
                loan_fixes.append({"range": rowcol_to_a1(r, lc["id"]), "values": [[loan_id]]})
            if it and cell["item_id"] != it["id"]:
                loan_fixes.append({"range": rowcol_to_a1(r, lc["item_id"]), "values": [[it["id"]]]})
            if it and cell["item"] != it["name"]:
                loan_fixes.append({"range": rowcol_to_a1(r, lc["item"]), "values": [[it["name"]]]})
            status = cell["status"].lower() or "loaned"
            self.loans.append(dict(cell, id=loan_id, item_id=it["id"] if it else cell["item_id"],
                                   item=it["name"] if it else cell["item"],
                                   qty=_to_int(cell["qty"]) or 1,
                                   status="returned" if status == "returned" else "loaned"))
            self._loan_rows[loan_id] = r

        if fixes:
            self.inv.batch_update(fixes, value_input_option="RAW")
        if unit_fixes:
            self.units.batch_update(unit_fixes, value_input_option="RAW")
        if order_fixes:
            self.orders_ws.batch_update(order_fixes, value_input_option="RAW")
        if loan_fixes:
            self.loans_ws.batch_update(loan_fixes, value_input_option="RAW")
        return items

    def _insert(self, items):
        rows = [self._as_row(self._cols, i) for i in items]
        self.inv.append_rows(rows, value_input_option="RAW", table_range="A1")

    def _update(self, item):
        from gspread.utils import rowcol_to_a1
        r = self._rows[item["id"]]
        self.inv.batch_update(
            [{"range": rowcol_to_a1(r, self._cols[h]), "values": [[item.get(h, "")]]}
             for h in ("name", "type", "part_number", "qty", "alert_at", "order_link", "updated_at",
                       "updated_by")],
            value_input_option="RAW")

    def _delete(self, item):
        self.inv.delete_rows(self._rows[item["id"]])

    def _unit_values(self, item, unit):
        return dict(unit, item_id=item["id"], item=item["name"])

    def _insert_units(self, item, units):
        rows = [self._as_row(self._unit_cols, self._unit_values(item, u)) for u in units]
        self.units.append_rows(rows, value_input_option="RAW", table_range="A1")

    def _update_units(self, item, units):
        from gspread.utils import rowcol_to_a1
        data = []
        for u in units:
            r, vals = self._unit_rows[u["id"]], self._unit_values(item, u)
            data += [{"range": rowcol_to_a1(r, self._unit_cols[h]), "values": [[vals.get(h, "")]]}
                     for h in UNIT_HEADERS[2:]]
        self.units.batch_update(data, value_input_option="RAW")

    def _delete_units(self, units):
        for r in sorted((self._unit_rows[u["id"]] for u in units), reverse=True):
            self.units.delete_rows(r)       # bottom-up so row numbers stay valid

    def _insert_order(self, order):
        self.orders_ws.append_row(self._as_row(self._order_cols, order),
                                  value_input_option="RAW", table_range="A1")

    def _update_orders(self, orders):
        from gspread.utils import rowcol_to_a1
        self.orders_ws.batch_update(
            [{"range": rowcol_to_a1(self._order_rows[o["id"]], self._order_cols[h]),
              "values": [[o.get(h, "")]]}
             for o in orders for h in ORDER_HEADERS[2:]],
            value_input_option="RAW")

    def _insert_loan(self, loan):
        self.loans_ws.append_row(self._as_row(self._loan_cols, loan),
                                 value_input_option="RAW", table_range="A1")

    def _update_loans(self, loans):
        from gspread.utils import rowcol_to_a1
        self.loans_ws.batch_update(
            [{"range": rowcol_to_a1(self._loan_rows[ln["id"]], self._loan_cols[h]),
              "values": [[ln.get(h, "")]]}
             for ln in loans for h in LOAN_HEADERS[2:]],
            value_input_option="RAW")

    def _update_type(self, t):
        from gspread.utils import rowcol_to_a1
        r = self._type_rows.get(t["name"].lower())
        if r:
            self.types_ws.update([[t["tracking"]]], rowcol_to_a1(r, self._type_cols["tracking"]))

    def _insert_type(self, t):
        self.types_ws.append_row(self._as_row(self._type_cols, t),
                                 value_input_option="RAW", table_range="A1")

    def _read_log(self):
        rows = self.log.get_all_values()
        cols = self._log_cols
        return [{h: (r[i - 1].strip() if i <= len(r) else "") for h, i in cols.items()}
                for r in rows[1:] if any(c.strip() for c in r)]

    def _log(self, action, name, change, qty_after, note=""):
        self._remember(action, name, change, qty_after, note)
        row = self._as_row(self._log_cols, {
            "timestamp": _now(), "user": self.user, "action": action,
            "item": name, "change": change, "qty_after": qty_after, "note": note})
        try:
            self.log.append_row(row, value_input_option="RAW", table_range="A1")
        except Exception as exc:      # the change itself already succeeded
            print("Could not write to Log tab:", exc, file=sys.stderr)
