# Changelog

What changed in each version of The Armoury (called Qave Inventory before 2.2.0). The release build copies the section
for its version onto the GitHub release, so add a section here before tagging.

## v2.2.0

Qave Inventory is now **The Armoury**.

### New name
- The app, its window and its Dock icon are now called **The Armoury**. To open it, press **⌘ Space** and type `Armoury`.
- Updating replaces the old **Qave Inventory** app, so you won't end up with two. If you kept it in your Dock, remove the old icon and drag **The Armoury** there from Applications.
- Nothing else changes: your settings, the shared sheet and all the inventory data stay as they are.

### Slack stock summary
- What's low, out of stock or needs repair is posted to Slack on weekdays at about 8:00, 12:00 and 17:00. It runs from the shared sheet, so it works even when nobody has the app open.

## v2.1.0

Updates now come to you.

### Automatic updates
- **The app tells you when a new version is out.** Within an hour of a release, a window pops up with what's new and two choices: **Update now** or **Ask me later**.
- **Update now** closes the app, installs the new version and reopens it by itself in about a minute. Any change still being saved to the sheet finishes first.
- **Ask me later** hides it for 4 hours. The **⬆ Update** button stays in the sidebar if you change your mind sooner.
- The pop-up waits until you've closed any window you're working in, so it never interrupts an edit.
- **What's new:** the first time a new version opens, it shows what changed.

### How to update
- **On 2.0.0 or earlier:** click **⬆ Update** in the sidebar once. From 2.1.0 on, new versions pop up by themselves.

## v2.0.0

A complete redesign of Qave Inventory: a clearer layout, a dashboard, and everything about an item in one place.

### New layout
- **Sidebar** with six pages (Overview, Stock, Loans, Orders, Activity, Settings), count badges for loans and orders, and the connection status at the bottom.
- **Overview:** the key numbers at a glance (in stock, on loan, low on stock, on order), a stock-history chart for any item, loans by place, the most urgent items, and a **Needs attention** list with one-click fixes (Order, Return, Open, Receive).
- **Stock:** filters for Low, Out of stock, Needs repair, On loan and On order, plus a type filter. Click an item to open its **detail panel** with all its actions, serial numbers, loans, order link and recent history.
- **Loans, Orders, Activity and Settings** are now full pages instead of pop-up windows. Activity shows the whole change log and is searchable.

### Changes to how items work
- **Discs are their own items.** Batches are gone: each disc lot is now a counted item such as **CC Discs · IM3.3**, and the lot's serial number is its part number. Existing batches convert automatically.
- **Part numbers:** any item can have one. It shows under the item's name and works in search.
- **Per-item low-stock alerts:** set **Low-stock alert at** under Edit on any item. Items without one use the default in Settings.

### Other changes
- The Google Sheet is now the only source of truth. The app never offers to upload a computer's offline copy into it.
- The **⬆ Update** button now sits at the bottom of the sidebar. The app checks for updates every hour, and you can click the version number to check now.

### How to update
- **On 1.0.5 or later:** click **⬆ Update** in the app.
- **Older versions, or a new install:** follow [INSTALL.md](https://github.com/VitalBio/swqa-qave-inventory/blob/main/INSTALL.md).

The sheet gets new `part_number` and `alert_at` columns. They're added automatically the first time 2.0.0 connects, so there's nothing to set up.

## v1.0.6

- **Check out now means loan.** It asks where the item is going, and everything checked out shows on the On loan page.
- New **↩ Return** button for every item, and **− Remove** for stock that is gone for good. The old Remove button became **Delete item**.
- The main list shows **In stock** and **On loan** columns.

## v1.0.5

- **On loan tracker:** every loaned unit, where it is, since when, and who loaned it.
- Order links shown on the main page.
- Built-in **⬆ Update** button.
