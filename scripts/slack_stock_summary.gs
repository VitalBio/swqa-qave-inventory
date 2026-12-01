/**
 * Qave Inventory → Slack stock summary.
 *
 * Runs inside the inventory Google Sheet (Extensions → Apps Script) and posts what's
 * low or out of stock to a Slack channel on weekdays: morning, midday and end of day.
 * No Slack app or admin access is needed. It sends through either:
 *   - a Slack Workflow Builder webhook (a workflow that starts "From a webhook"), or
 *   - the channel's email address (channel details → Integrations → Send emails to this channel).
 *
 * Setup: see INSTALL.md → "Slack stock summary". The webhook URL or email address goes in
 * Project Settings → Script Properties (SLACK_WEBHOOK or SLACK_EMAIL), never in this file.
 */

const DEFAULT_ALERT = 3;                      // same as "Low-stock alert at" default in the app
const POST_HOURS = [8, 12, 17];               // morning, midday, end of day (the sheet's time zone)
const LOANABLE = ["working", "dormant"];

/** Run once by hand: replaces this script's timers with the three daily posts. */
function setUpSchedule() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  POST_HOURS.forEach(h =>
    ScriptApp.newTrigger("postStockSummary").timeBased().everyDays(1).atHour(h).nearMinute(0).create());
}

/** Run by hand to see a post right away. */
function sendTestNow() {
  postStockSummary(true);
}

function postStockSummary(force) {
  const tz = SpreadsheetApp.getActive().getSpreadsheetTimeZone();
  const now = new Date();
  const day = Number(Utilities.formatDate(now, tz, "u"));          // 1 = Mon … 7 = Sun
  if (force !== true && day > 5) return;                            // weekdays only

  const items = rows("Inventory");
  const units = rows("Units");
  const types = {};
  rows("Types").forEach(t => types[String(t.name).toLowerCase()] = t.tracking);
  const onOrder = {};
  rows("Orders").filter(o => o.status === "ordered")
    .forEach(o => onOrder[o.item_id] = (onOrder[o.item_id] || 0) + Number(o.qty || 0));

  const out = [], low = [], repair = [];
  items.forEach(it => {
    const own = String(it.alert_at).trim() === "" ? null : Number(it.alert_at);
    const mine = units.filter(u => u.item_id === it.id);
    const serial = (types[String(it.type).toLowerCase()] || (mine.length ? "serial" : "count")) === "serial";
    const ordered = onOrder[it.id] ? ` _(${onOrder[it.id]} on order)_` : "";
    const name = it.part_number ? `*${it.name}* · ${it.part_number}` : `*${it.name}*`;
    if (serial) {
      if (!mine.length) return;
      const st = mine.map(u => u.status);
      const available = st.filter(s => LOANABLE.includes(s)).length;
      if (!st.includes("working")) out.push(`${name}: none working${ordered}`);
      else if (st.some(s => s === "broken" || s === "in repairs"))
        repair.push(`${name}: ${st.filter(s => s === "broken" || s === "in repairs").length} broken or in repairs`);
      else if (own !== null && available <= own) low.push(`${name}: ${available} available (alert at ${own})${ordered}`);
    } else {
      const qty = Number(it.qty || 0), alert = own === null ? DEFAULT_ALERT : own;
      if (qty === 0) out.push(`${name}: out of stock${ordered}`);
      else if (qty <= alert) low.push(`${name}: ${qty} left (alert at ${alert})${ordered}`);
    }
  });

  const hour = Number(Utilities.formatDate(now, tz, "H"));
  const when = hour < 11 ? "Morning" : hour < 15 ? "Midday" : "End-of-day";
  let text;
  if (!out.length && !low.length && !repair.length) {
    if (force !== true && hour >= 11) return;                       // only say "all good" in the morning
    text = `✅ *${when} stock check:* everything is stocked.`;
  } else {
    const part = (title, list) => list.length ? `\n\n*${title} (${list.length})*\n• ` + list.join("\n• ") : "";
    text = `📦 *${when} stock check*` + part("🔴 Out of stock", out) + part("🟡 Low", low)
         + part("🔧 Needs repair", repair) + `\n\n<${SpreadsheetApp.getActive().getUrl()}|Open the sheet>`;
  }
  send(text, `Qave Inventory: ${when.toLowerCase()} stock check`);
}

function rows(tab) {
  const ws = SpreadsheetApp.getActive().getSheetByName(tab);
  if (!ws) return [];
  const [head, ...data] = ws.getDataRange().getValues();
  return data.filter(r => r.some(c => c !== "")).map(r => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}

function send(text, subject) {
  const props = PropertiesService.getScriptProperties();
  const hook = props.getProperty("SLACK_WEBHOOK"), email = props.getProperty("SLACK_EMAIL");
  if (hook) {
    // Workflow Builder webhooks take named variables; the workflow posts {{text}}.
    UrlFetchApp.fetch(hook, {method: "post", contentType: "application/json",
                             payload: JSON.stringify({text: text})});
  } else if (email) {
    MailApp.sendEmail(email, subject, text.replace(/\*|_/g, "").replace(/<([^|>]+)\|([^>]+)>/g, "$2: $1"));
  } else {
    throw new Error("Add SLACK_WEBHOOK or SLACK_EMAIL in Project Settings → Script Properties.");
  }
}
