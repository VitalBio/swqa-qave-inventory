# Qave Inventory

A small desktop app for tracking stock: add items, check them out, restock, and see
what's running low. Data can live on your computer or in a **shared Google Sheet**,
so several people can use the app at once and anyone can view the data in the browser.

![icon](assets/icon.png)

## Features

The app has a sidebar with six pages:

- **Overview**: the numbers at a glance (units in stock, on loan, low on stock, on order),
  a stock-history chart for any item drawn from the change log, loans by place, the most
  urgent items, and a **Needs attention** list with one-click fixes (order, return, open)
- **Stock**: every item with filters (All, Low, Out of stock, Needs repair, On loan,
  On order) and a type filter. Click an item to open its **detail panel**, the one place
  for its actions (check out, return, restock, remove, order, edit), its serial numbers or
  open loans, part number, order link, and recent history
- **Loans**: everything checked out, grouped by place, with how long it's been out
- **Orders**: open, received and cancelled orders, with links to reorder
- **Activity**: the full change log, searchable and filterable
- **Settings**: the Google Sheet connection, your name, the default low-stock alert level,
  item types, and updates

How items are tracked:

- **Item types** (Test Bench, TBox, Instruments, Cables, Disc, …) decide whether an item is
  tracked by **serial number** or by **count**. Any item can have a **part number**
- **Check out always means lending**, with a note of where it's going. Everything out shows
  on the Loans page until it's returned. **− Remove** takes stock out for good instead
- **Orders** record the quantity, where to order from, and a note. Marking one received adds
  the stock
- **Google Sheets sync**: the sheet is the database. The app pulls changes every minute,
  and every change is written straight to the sheet and its **Log** tab
- **Built-in updates**: when a new version is released, an **⬆ Update** button appears in
  the sidebar

## Install

**On any Apple Silicon Mac**, paste this into Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/shivthakar-vital/qave-inventory/main/install.sh | bash
```

See **[INSTALL.md](INSTALL.md)** for step-by-step instructions to share with coworkers,
including how to connect to the shared sheet.

### Building it yourself

`./scripts/build_mac.sh --install` builds `Qave Inventory.app` from source and copies it to
`/Applications`. Drop `--install` to only build into `dist/`.

To publish a new version for everyone, bump `APP_VERSION` in `src/app_info.py`,
commit, and push a matching tag (e.g. `v2.0.0`). GitHub Actions checks that the two match,
builds the app, and attaches it to a GitHub Release, which the install line downloads.

**Windows:** run `scripts\build_windows.bat` on a Windows PC with Python 3. The app ends up in
`dist\Qave Inventory\Qave Inventory.exe`.

**Run from source (for development):**

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/qave_inventory.py
```

## Connect a Google Sheet

The app signs in to Google with a *service account*: a robot Google account that you
share the sheet with. This is a one-time setup, about 10 minutes.

1. **Create a Google Cloud project.** Go to <https://console.cloud.google.com/>, then
   project picker → **New project** (for example, `qave-inventory`).
2. **Enable the API.** Go to **APIs & Services → Library**, search for
   **Google Sheets API**, and click **Enable**.
3. **Create the service account.** Go to **APIs & Services → Credentials →
   Create credentials → Service account**. Give it a name (for example,
   `inventory-bot`) and click **Done**. Skip the optional role steps.
4. **Download a key.** Click the new service account → **Keys → Add key →
   Create new key → JSON**. A `.json` file downloads. Keep it private: anyone with the
   file can edit sheets shared with the account.
5. **Create the sheet** at <https://sheets.new> (or use an existing one).
6. **Share the sheet** with the service account's email, which looks like
   `inventory-bot@your-project.iam.gserviceaccount.com`, as an **Editor**.
7. **Configure the app.** In the app, click **⚙ Settings**, paste the sheet link, click
   **Choose key file…**, pick the JSON file, then click **Save**.

The app creates **Inventory**, **Units**, **Types**, **Orders**, **Loans**, and **Log** tabs. The sheet is
the one source of truth: when the app connects, it shows what's in the sheet and never uploads
data from a computer's offline copy into it.

Each teammate installs the app and repeats step 7 with the same link and key file.

> If sharing with the service account fails ("can't share outside your organization"),
> your Google Workspace admin may need to allow it, or create the service account in the
> company's Google Cloud organization.

## Types and tracking

Every item has a **Type**, and each type is tracked one of two ways:

| Tracking | Default types | How it works |
|----------|---------------|--------------|
| Serial number per unit | Test Bench, TBox, Instruments | Each unit has its own serial number (e.g. `HT-12005`) and status |
| Count only | Cables, Disc | Just a quantity |

Each disc lot is its own item, named after its family and nickname (e.g. **CC Discs · IM3.3**),
with the lot's serial number as its **part number** (e.g. `1001033-01E`). Part numbers show
under the item's name and work in search. (Before v2.0, discs were "batches" inside one
item; the app converts those into their own items automatically.)

To add a type, pick **+ New type…** at the bottom of any Type dropdown (or **Settings →
Item types**), then name it and choose how it's tracked. It's saved to the sheet's **Types** tab, so everyone gets it. To
rename or delete a type, edit the Types tab directly.

### Low-stock alerts

Counted items show as **Low** at or below the alert level in **Settings** (3 by default).
Any item can have its own level instead: click **Edit** in its panel and set **Low-stock
alert at**, or leave it at **Default** to follow Settings. Serial items (e.g. test benches) have no
alert unless you set one; with one, they show as Low when that many units or fewer are
available (not loaned, broken or in repairs).

For serial items, the quantity is the number of units. Select the item on the Stock page and
click **Serial numbers…** in its panel (or double-click it) to add, edit, or remove them. You
can also change a unit's status straight from its dropdown. To change an item's name, type,
part number, or order link, click **Edit** in its panel.

### Checking out, returning, restocking, and removing

**Check out means lending.** It always asks where the item is going, and everything checked
out appears on the **Loans** page until it's returned. The Stock page shows **In stock**
(on the shelf) and **On loan** side by side. All of these actions are in the item's panel.

| | Serial number | Count |
|---|---|---|
| **− Check out** | Pick the unit and where it's going. It's marked **loaned** | How many, and where they're going |
| **↩ Return** | Pick the loaned unit and set its condition (working, broken, …) | Pick the loan and how many came back |
| **+ Restock** | Add the new units under Serial numbers | How many |
| **− Remove** | Pick the unit. It's deleted from the inventory | How many |

**− Remove** is for stock that's gone for good (used up, broken, sold): it asks for an
optional reason and isn't tracked afterwards. **Delete item** removes an entire item.

Every movement, with its note, is recorded in the **Log** tab.

### Loans

The **Loans** page lists everything checked out across all items: the item, serial number or
how many, where it is, since when, and who loaned it. Click a place on the left (e.g.
"Lab 3 — Priya  2") or search to narrow it down, and **↩ Return…** to check it back in.
Loans out for more than 30 days are flagged, and also show under **Needs attention**.

### Orders

Click **▣ Order** in an item's panel (or **+ New order** on the Orders page) to record an
order. Enter how many were ordered, the link to order from, and an optional note (vendor, PO
number, expected date). The link is remembered on the item, so it's pre-filled next time.

The Stock page shows how many of each item are on order, and the **Orders** page lists them
all. From there you can:

- **✓ Mark received…** to enter how many arrived. Counted items get that many added.
  Serial-numbered items open the Serial numbers window so you can add the new units.
- **Open link** to reorder.
- **Cancel order** if it isn't coming.

### Sheet format

**Inventory** tab: one row per item

| id | name | type | part_number | qty | alert_at | order_link | updated_at | updated_by |
|----|------|------|-------------|-----|----------|------------|------------|------------|

`alert_at` is the item's own low-stock alert level; leave it blank to use the default.

**Units** tab: one row per serial-numbered unit (`nickname` and `qty` are left over from batches)

| id | item_id | item | nickname | serial | qty | status | notes | loaned_to | loaned_at | loaned_by | updated_at | updated_by |
|----|---------|------|----------|--------|-----|--------|-------|-----------|-----------|-----------|------------|------------|

**Types** tab: `name` and `tracking` (`serial` or `count`)

**Loans** tab: one row per loan of a counted item (serial units are marked
`loaned` on the Units tab instead)

| id | item_id | item | unit_id | batch | qty | loaned_to | status | loaned_at | loaned_by | returned_at | returned_by |
|----|---------|------|---------|-------|-----|-----------|--------|-----------|-----------|-------------|-------------|

`status` is `loaned` or `returned`.

**Orders** tab: one row per order

| id | item_id | item | qty | link | note | status | ordered_at | ordered_by | received_at | received_by |
|----|---------|------|-----|------|------|--------|------------|------------|-------------|-------------|

`status` is `ordered`, `received`, or `cancelled`.

You can edit the sheet by hand, and you never need to fill in the `id` columns:

- **Add an item:** a row with just a `name` (plus `type` and `qty`) works.
- **Add a unit:** on the Units tab, `item` (the item's name) and `serial` are enough.
- **Add an order:** on the Orders tab, `item` and `qty` are enough (plus `link` and `note`).
- **Rename an item:** just change its `name`. Its units and orders stay linked through `item_id`.

On the next sync, the app fills in missing `id` / `item_id` values, gives copy-pasted rows
a fresh `id`, and updates the Units tab's `item` column to match renamed items.
Columns are matched by header name, so you can reorder them or add your own columns next to them.

## Where data is stored

Settings, the local data file, and the key are kept in
`~/Library/Application Support/QaveInventory/` on macOS or `%APPDATA%\QaveInventory\`
on Windows, never in this repo. `.gitignore` excludes data files and keys, so they
can't be committed by accident.

## Project layout

| File | What it is |
|------|------------|
| `src/qave_inventory.py` | Starts the app |
| `src/app_info.py` | App name and version (`APP_VERSION`) |
| `src/data/store.py` | Data layer: local JSON and Google Sheets backends, change log |
| `src/ui/main_window.py` | The window: sidebar, pages, syncing, and every action |
| `src/ui/*_page.py` | The Overview, Stock, Loans, Orders, Activity, and Settings pages |
| `src/ui/dialogs.py` | Check out / return / restock / remove, orders, items, serial numbers |
| `src/ui/widgets.py`, `common.py`, `theme.py` | Sidebar, KPI cards, chart, pills, tables, colours |
| `scripts/build_mac.sh` / `build_windows.bat` | Build the standalone app with PyInstaller |
| `install.sh` | One-line installer that downloads the latest release |
| `.github/workflows/release.yml` | Builds and publishes the Mac app when a version tag is pushed |
| `scripts/make_icon.py` | Regenerates `assets/icon.png` and `icon.icns` |
