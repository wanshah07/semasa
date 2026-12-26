/* The planner's calendar (Wan, 26 Dec 2026: "add auto planner feature same like this into semasa"): every dated thing Semasa already
   knows, as one list of events. ONE copy, used by the page (web/src/lib/planner.js), the phone calendar link and the Telegram morning
   report (./index.ts), so the three can never disagree. Plain functions: no reads, no clock of their own (web/planner.test.mjs).

   Dates are "YYYY-MM-DD" calendar strings in Malaysia. Nothing here writes: a bill is paid on Langganan and an invoice on Bil, and the
   event goes away by itself. Only Wan's own plans and tasks (semasa_plans) are moved or ticked in the planner. */
import { cp500Dates, deadlines } from "./taxDates.js";

/** kind → [Malay, English, on the phone calendar by default?]. Posts are off there: three a day would bury everything else. */
export const KINDS = {
  plan: ["Rancangan saya", "My plans", true], task: ["Tugasan", "Tasks", true], bill: ["Bil", "Bills", true], invoice: ["Invois & sebut harga", "Invoices & quotations", true],
  tax: ["Cukai (LHDN)", "Tax (LHDN)", true], project: ["Projek", "Projects", true], crm: ["Susulan CRM", "CRM follow-up", true], renewal: ["Pembaharuan", "Renewals", true], post: ["Post", "Posts", false],
};
export const DEFAULT_FEED = Object.keys(KINDS).filter((k) => KINDS[k][2]);

export function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
/** n calendar months on, held to the month's last day (31 Jan + 1 month = 28 Feb). */
export function addMonths(iso, n) {
  const [y, m, day] = iso.split("-").map(Number);
  const first = new Date(Date.UTC(y, m - 1 + n, 1));
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
  first.setUTCDate(Math.min(day, last));
  return first.toISOString().slice(0, 10);
}
export const daysBetween = (a, b) => Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86400_000);
/** The n-th date of a cycle, always counted from the first one, so a bill on the 31st goes back to the 31st after February. */
function nth(start, cycle, n) {
  if (cycle === "daily") return addDays(start, n);
  if (cycle === "weekly") return addDays(start, 7 * n);
  if (cycle === "monthly") return addMonths(start, n);
  if (cycle === "quarterly") return addMonths(start, 3 * n);
  if (cycle === "yearly") return addMonths(start, 12 * n);
  return n === 0 ? start : null;
}
/** Every date of a cycle from `start` that falls between from and to. */
export function occurrences(start, cycle, from, to) {
  const out = [];
  for (let n = 0; n < 800; n++) {
    const d = nth(start, cycle, n);
    if (!d || d > to) break;
    if (d >= from) out.push(d);
  }
  return out;
}

const day = (v) => (/^\d{4}-\d{2}-\d{2}/.test(String(v || "")) ? String(v).slice(0, 10) : "");
const left = (doc) => {
  const paid = (Array.isArray(doc.payment?.parts) ? doc.payment.parts : []).reduce((s, p) => s + (Number(p?.amount) > 0 ? Number(p.amount) : 0), 0);
  return Math.max(0, Math.round((Number(doc.total || 0) - paid) * 100) / 100);
};
const OPEN = ["issued", "sent", "viewed"];

/** Events between `from` and `to` (both counted). An event: { id, ref, kind, date, end, time, bm, en, who, amount, currency, state, tab,
    own, later, expected }. state: open | done | late. `who` and `amount` are for Wan's own page and chat, never the phone calendar. */
export function collect({ from, to, today, plans = [], posts = [], subs = [], docs = [], projects = [], contacts = [], taxYears = [], renewals = [] }) {
  const out = [];
  const put = (e) => { if (e.date && e.date <= to && (e.end || e.date) >= from) out.push({ end: "", time: "", who: "", amount: null, currency: "MYR", state: "open", own: false, later: false, expected: false, ...e }); };
  const late = (d) => (d < today ? "late" : "open");

  for (const p of plans) {
    const start = day(p.start_date);
    if (!start) continue;
    const span = day(p.end_date) ? daysBetween(start, day(p.end_date)) : 0;
    const done = new Set((p.done_on || []).map(day));
    for (const d of (p.repeat ? occurrences(start, p.repeat, addDays(from, -span), to) : [start])) {
      const end = span ? addDays(d, span) : "";
      put({ id: `plan-${p.id}-${d}`, ref: p.id, kind: p.kind === "task" ? "task" : "plan", date: d, end, time: p.at_time || "", bm: p.title, en: p.title, own: true, repeats: Boolean(p.repeat), hidden: Boolean(p.is_private), goal: Boolean(p.is_goal), area: p.area || "work",
        state: done.has(d) ? "done" : p.kind === "task" ? late(end || d) : "open" });
    }
  }
  for (const p of posts) {
    const d = day(p.date);
    if (!d || p.status === "rejected") continue;
    const title = String(p.hook || p.title || "").trim() || "Post";
    put({ id: `post-${p.id}`, ref: p.id, kind: "post", date: d, time: p.slot || "", bm: title, en: title, status: p.status, stream: p.stream || "regulab", state: p.status === "posted" ? "done" : "open", tab: p.stream === "linkedin" ? "li-post" : "post" });
  }
  for (const s of subs) {
    const next = day(s.next_payment);
    if (!next || s.status !== "active") continue;
    const foreign = String(s.currency || "MYR").toUpperCase() !== "MYR";
    const amount = s.amount_myr != null && s.amount_myr !== "" ? Number(s.amount_myr) : foreign ? null : Number(s.amount) || 0;
    // the date on the row is what is owed now; the ones after it are worked out from the cycle and marked `later`
    for (const d of occurrences(next, s.cycle === "one_time" ? "" : s.cycle, from, to)) {
      if (s.cycle === "daily" && d !== next) continue;
      put({ id: `bill-${s.id}-${d}`, ref: s.id, kind: "bill", date: d, bm: `Bayar ${s.vendor}`, en: `Pay ${s.vendor}`, who: s.name || "", amount, category: s.category || "other", book: s.business_id || "personal", auto: Boolean(s.auto_pay),
        later: d !== next, state: d === next && !s.auto_pay ? late(d) : "open", tab: "langganan" });
    }
  }
  for (const x of docs) {
    const d = day(x.due_date);
    if (!d || !OPEN.includes(x.status) || !["invoice", "quotation"].includes(x.kind)) continue;
    const inv = x.kind === "invoice";
    if (inv && x.payment?.on_completion === true) continue;  // the rest is due when the job is done, not on a date (billing.js onCompletion)
    if (!inv && d < today) continue;                         // a quotation that has run out is not late work
    put({ id: `doc-${x.id}`, ref: x.id, kind: "invoice", date: d, bm: inv ? `Invois ${x.number || ""} perlu dibayar klien` : `Sebut harga ${x.number || ""} tamat`, en: inv ? `Invoice ${x.number || ""} due from the client` : `Quotation ${x.number || ""} expires`,
      who: x.client?.company || x.client?.name || "", amount: left(x), currency: x.currency || "MYR", state: inv ? late(d) : "open", tab: x.business_id === "valorith" ? "bil-valorith" : "bil" });
  }
  for (const p of projects) {
    const d = day(p.end_date);
    if (!d || !["active", "on_hold", "lead"].includes(p.status)) continue;
    put({ id: `project-${p.id}`, ref: p.id, kind: "project", date: d, bm: "Tarikh siap projek", en: "Project due", who: p.name || "", state: late(d), tab: "bil" });
  }
  for (const r of renewals) {
    const d = day(r.expires_on);
    if (!d || r.status === "ended") continue;
    // one tied to a bill that falls due around then is that bill: said once, and its cost counted once
    const bill = r.subscription_id && subs.find((s) => s.id === r.subscription_id && s.status === "active" && day(s.next_payment));
    if (bill && Math.abs(daysBetween(day(bill.next_payment), d)) <= 45) continue;
    const client = Boolean(r.client_id);
    put({ id: `renewal-${r.id}-${d}`, ref: r.id, kind: "renewal", date: d, bm: client ? "Pembaharuan klien" : `Tamat tempoh: ${r.title}`, en: client ? "Client renewal" : `Expires: ${r.title}`, who: client ? [r.client, r.title].filter(Boolean).join(": ") : "",
      amount: client || r.cost == null || r.cost === "" ? null : Number(r.cost), check: Boolean(r.needs_check), client, book: r.business_id || "personal", state: late(d), tab: "perancang" });
  }
  for (const c of contacts) {
    const d = day(c.next_action_at);
    if (!d) continue;
    put({ id: `crm-${c.id}`, ref: c.id, kind: "crm", date: d, bm: "Susulan pelanggan", en: "Customer follow-up", who: [c.company || c.name, c.next_action].filter(Boolean).join(": "), state: late(d), tab: "crm" });
  }
  // Form B's dates, never Form BE's: there is a business. CP500 only when a payment has been typed, because it needs LHDN's notice
  const y0 = Number(from.slice(0, 4)) - 1, y1 = Number(to.slice(0, 4));
  for (let ya = y0; ya <= y1; ya++) {
    for (const x of deadlines(ya)) if (x.who !== "individual") put({ id: `tax-${x.date}`, kind: "tax", date: x.date, bm: x.bm, en: x.en, expected: x.status !== "official", tab: "cukai" });
    if (Number(taxYears.find((t) => Number(t.year) === ya)?.data?.cp500) > 0) for (const d of cp500Dates(ya)) put({ id: `cp500-${d}`, kind: "tax", date: d, bm: `Ansuran CP500 (TT ${ya})`, en: `CP500 instalment (YA ${ya})`, expected: true, tab: "cukai" });
  }
  return out.sort(byDay);
}
const ORDER = { tax: 0, renewal: 1, invoice: 2, bill: 3, project: 4, crm: 5, task: 6, plan: 7, post: 8 };
export const byDay = (a, b) => a.date.localeCompare(b.date) || (a.time || "99").localeCompare(b.time || "99") || ORDER[a.kind] - ORDER[b.kind] || a.bm.localeCompare(b.bm);
/** The events on one day, a run of days on each of its days. */
export const onDay = (events, d) => events.filter((e) => e.date <= d && (e.end || e.date) >= d);

/* ---- the phone calendar (RFC 5545) ---- */
const esc = (s) => String(s ?? "").replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
/** Lines no longer than 75 bytes, a letter never cut in half. */
function fold(line) {
  const enc = new TextEncoder();
  let out = "", n = 0;
  for (const ch of line) {
    const b = enc.encode(ch).length;
    if (n + b > 73) { out += "\r\n "; n = 1; }
    out += ch; n += b;
  }
  return out;
}
const compact = (iso) => iso.replace(/-/g, "");
const utc = (d, time) => new Date(Date.parse(`${d}T${time}:00+08:00`)).toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");

/** What the phone may show of an event: never an amount, a client or a project's name. A plan marked private is only "Sibuk". */
export function feedTitle(e, lang = "bm") {
  if (e.hidden) return lang === "en" ? "Busy" : "Sibuk";
  const title = lang === "en" ? e.en : e.bm;
  return e.kind === "task" ? `☐ ${title}` : e.kind === "post" ? `Post: ${title}` : title;
}
export function toIcs(events, { kinds = DEFAULT_FEED, lang = "bm", now = new Date(), site = "" } = {}) {
  const stamp = now.toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ws.regulab//Semasa//MS", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Semasa", "X-WR-TIMEZONE:Asia/Kuala_Lumpur",
    "REFRESH-INTERVAL;VALUE=DURATION:PT4H", "X-PUBLISHED-TTL:PT4H"];
  for (const e of events) {
    if (!kinds.includes(e.kind) || (e.state === "done" && e.kind !== "post") || (e.kind === "post" && e.status === "draft")) continue;
    lines.push("BEGIN:VEVENT", `UID:${e.id}@semasa`, `DTSTAMP:${stamp}`);
    if (e.time && !e.end) {
      const start = Date.parse(`${e.date}T${e.time}:00+08:00`);
      lines.push(`DTSTART:${utc(e.date, e.time)}`, `DTEND:${new Date(start + (e.kind === "post" ? 15 : 60) * 60_000).toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "")}`);
    } else lines.push(`DTSTART;VALUE=DATE:${compact(e.date)}`, `DTEND;VALUE=DATE:${compact(addDays(e.end || e.date, 1))}`, "TRANSP:TRANSPARENT");
    lines.push(`SUMMARY:${esc(feedTitle(e, lang))}`, `CATEGORIES:${esc(KINDS[e.kind][lang === "en" ? 1 : 0])}`);
    if (e.expected) lines.push(`DESCRIPTION:${esc(lang === "en" ? "Expected date: confirm with LHDN." : "Tarikh jangkaan: sahkan dengan LHDN.")}`);
    if (site) lines.push(`URL:${site}#perancang`);
    lines.push("END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return lines.map(fold).join("\r\n") + "\r\n";
}

/* ---- the Telegram morning report ---- */
const rm = (n, c) => `${!c || c === "MYR" ? "RM" : `${c} `}${Number(n).toLocaleString("en-MY", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** The planner's lines for the report, [] when there is nothing to say: late, today, then the next `ahead` days. Posts are left out,
    because the report already has them. */
export function digestLines({ events, tasks = [], today, lang = "bm", ahead = 7, max = 8 }) {
  const en = lang === "en";
  const mine = events.filter((e) => e.kind !== "post" && e.state !== "done");
  const line = (e, withDate) => `• ${withDate ? `${e.date.slice(8)}/${e.date.slice(5, 7)} ` : ""}${e.time ? `${e.time} ` : ""}${en ? e.en : e.bm}${e.who ? ` (${e.who})` : ""}${e.amount ? ` · ${rm(e.amount, e.currency)}` : ""}${e.expected ? (en ? " · expected" : " · jangkaan") : ""}`;
  const some = (list, withDate) => [...list.slice(0, max).map((e) => line(e, withDate)), ...(list.length > max ? [en ? `… and ${list.length - max} more` : `… dan ${list.length - max} lagi`] : [])];
  const late = mine.filter((e) => e.state === "late");
  const now = onDay(mine, today).filter((e) => e.state !== "late");
  const next = mine.filter((e) => e.date > today && e.date <= addDays(today, ahead));
  const out = [];
  if (late.length) out.push(en ? `⚠️ Late (${late.length}):` : `⚠️ Lewat (${late.length}):`, ...some(late, true));
  if (now.length) out.push(...(out.length ? [""] : []), en ? "🗓 Today:" : "🗓 Hari ini:", ...some(now, false));
  if (next.length) out.push(...(out.length ? [""] : []), en ? `📌 Next ${ahead} days:` : `📌 ${ahead} hari akan datang:`, ...some(next, true));
  if (tasks.length) out.push(...(out.length ? [""] : []), en ? `☐ Tasks with no date: ${tasks.length}` : `☐ Tugasan tanpa tarikh: ${tasks.length}`);
  return out;
}
/** Tasks with no date that are not done. */
export const undated = (plans) => (plans || []).filter((p) => p.kind === "task" && !day(p.start_date) && !(p.done_on || []).length);
