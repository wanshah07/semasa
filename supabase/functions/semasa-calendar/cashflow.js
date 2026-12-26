/* The cash forecast (Wan, 26 Dec 2026): what will be left in the accounts on each of the next days, from what Semasa already knows. ONE copy,
   used by the planner (web/src/components/planner/PlannerCash.jsx) and by the Telegram morning report (./index.ts). Pure: no reads, no clock.

   It is careful on purpose. Money out is counted when it is likely; money in only when it has a date and a reason. What is left out is
   listed (`left`), never quietly dropped: an invoice due when a job is done, one already late, a bill whose ringgit is not known. */
import { addDays, addMonths, collect, daysBetween, occurrences } from "./planner.js";

const r2 = (n) => Math.round(Number(n || 0) * 100) / 100;
const day = (v) => (/^\d{4}-\d{2}-\d{2}/.test(String(v || "")) ? String(v).slice(0, 10) : "");
const inRM = (x) => (x.amount_myr != null && x.amount_myr !== "" ? Number(x.amount_myr) : !x.currency || String(x.currency).toUpperCase() === "MYR" ? Number(x.amount) || 0 : null);

/** What Wan usually spends a month beside his bills: the last three whole months of confirmed payments that belong to no bill. Loans and
    insurance are left out, because they are bills or happen once. { monthly, months } with months = how many had anything at all. */
export function usualSpending(txs, today) {
  const first = `${today.slice(0, 7)}-01`, from = addMonths(first, -3);
  let sum = 0;
  const seen = new Set();
  for (const x of txs || []) {
    const d = day(x.tx_date);
    if (d < from || d >= first || x.direction !== "out" || x.needs_check || x.subscription_id || ["pinjaman", "insurans", "cukai"].includes(x.category)) continue;
    const rm = inRM(x);
    if (rm != null) { sum += rm; seen.add(d.slice(0, 7)); }
  }
  return { monthly: seen.size ? r2(sum / seen.size) : 0, months: seen.size };
}

/** The balance to start from: what Wan typed, moved on by the payments recorded after that day. */
export function startBalance(cash, txs, today) {
  if (cash?.balance === "" || cash?.balance == null || !day(cash.as_of)) return null;
  let moved = 0;
  if (day(cash.as_of) < today) for (const x of txs || []) {
    const d = day(x.tx_date);
    if (d <= day(cash.as_of) || d > today || x.direction === "transfer") continue;
    const rm = inRM(x);
    // money that left has left, checked or not; money that came in counts only once Wan has confirmed whose it is
    if (rm != null && (x.direction === "out" || !x.needs_check)) moved += x.direction === "in" ? rm : -rm;
  }
  return { typed: r2(cash.balance), moved: r2(moved), now: r2(Number(cash.balance) + moved), age: Math.max(0, daysBetween(day(cash.as_of), today)) };
}

/** { start, days: [{ date, balance, in, out }], items, low, at, totals, left, monthly }. `cash`: { balance, as_of, salary, salary_day, living, floor,
    extras: [{ id, title, amount, direction, date, repeat }] }. `living` empty = usualSpending. */
export function forecast({ today, days = 90, cash = {}, subs = [], docs = [], renewals = [], txs = [] }) {
  const to = addDays(today, days), start = startBalance(cash, txs, today), usual = usualSpending(txs, today);
  const living = cash?.living === "" || cash?.living == null ? usual.monthly : Number(cash.living) || 0;
  const items = [], left = [];
  // charged by itself, and no receipt for over a week after its date: it has probably stopped, so it is asked about, not counted
  const quiet = new Set(subs.filter((s) => s.status === "active" && s.auto_pay && day(s.next_payment) && daysBetween(day(s.next_payment), today) > 7).map((s) => s.id));
  for (const s of subs) if (quiet.has(s.id)) left.push({ id: `quiet-${s.id}`, bm: s.vendor, en: s.vendor, who: s.name || "", kind: "bill", why: "quiet" });
  const put = (e) => { if (e.amount) items.push({ ...e, amount: r2(e.amount) }); };
  for (const e of collect({ from: addDays(today, -120), to, today, subs, docs, renewals })) {
    if (e.kind === "bill" && quiet.has(e.ref)) continue;                       // named once in `left` below
    if (e.kind === "bill" && e.later && e.date < today) continue;              // one missed date is owed, not every month since
    if (e.client) continue;                                                  // a client pays for their own
    const late = e.date < today, base = { id: e.id, date: late ? today : e.date, bm: e.bm, en: e.en, who: e.who, kind: e.kind, late, was: e.date };
    if (e.kind === "bill" || e.kind === "renewal") {
      if (!e.amount) { if (!left.some((x) => x.ref === e.ref)) left.push({ ...base, ref: e.ref, why: "price" }); }
      else put({ ...base, amount: -e.amount });
    } else if (e.kind === "invoice" && e.amount && e.id.startsWith("doc-") && (docs.find((d) => d.id === e.ref) || {}).kind === "invoice") {
      if (e.currency !== "MYR") left.push({ ...base, amount: e.amount, why: "price" });
      else if (late) left.push({ ...base, amount: e.amount, why: "late" });
      else put({ ...base, amount: e.amount });
    }
  }
  for (const d of docs) {
    if (d.kind !== "invoice" || !["issued", "sent", "viewed"].includes(d.status) || d.payment?.on_completion !== true) continue;
    const paid = (d.payment?.parts || []).reduce((s, p) => s + (Number(p?.amount) || 0), 0), owed = r2(Number(d.total || 0) - paid);
    if (owed > 0) left.push({ id: `doc-${d.id}`, bm: `Invois ${d.number || ""}`, en: `Invoice ${d.number || ""}`, who: d.client?.company || d.client?.name || "", kind: "invoice", amount: owed, why: "completion" });
  }
  if (Number(cash?.salary) > 0) {
    const on = Math.min(31, Math.max(1, Number(cash.salary_day) || 28));
    for (let n = 0; n <= Math.ceil(days / 28) + 1; n++) {
      const first = addMonths(`${today.slice(0, 7)}-01`, n), d = addDays(first, Math.min(on, Number(addDays(addMonths(first, 1), -1).slice(8))) - 1);
      if (d > today && d <= to) put({ id: `salary-${d}`, date: d, bm: "Gaji", en: "Salary", who: "", kind: "salary", amount: Number(cash.salary) });
    }
  }
  for (const x of cash?.extras || []) {
    if (!day(x.date) || !(Number(x.amount) > 0)) continue;
    const dates = x.repeat ? occurrences(day(x.date), x.repeat, today, to) : day(x.date) >= today && day(x.date) <= to ? [day(x.date)] : [];
    for (const d of dates) put({ id: `extra-${x.id}-${d}`, ref: x.id, date: d, bm: x.title, en: x.title, who: "", kind: "extra", amount: x.direction === "in" ? Number(x.amount) : -Number(x.amount) });
  }
  items.sort((a, b) => a.date.localeCompare(b.date) || a.amount - b.amount);
  const perDay = (living * 12) / 365, out = [], totals = { in: 0, out: 0, living: 0 };
  let balance = start ? start.now : 0, low = null, i = 0;
  for (let n = 0; n <= days; n++) {
    const d = addDays(today, n), row = { date: d, in: 0, out: 0 };
    while (i < items.length && items[i].date === d) { const a = items[i++].amount; if (a > 0) row.in += a; else row.out -= a; }
    // spending goes first, so the lowest point is the one Wan would really meet that day
    const spend = n ? perDay : 0;
    balance += row.in - row.out - spend;
    totals.in += row.in; totals.out += row.out; totals.living += spend;
    row.balance = r2(balance); row.in = r2(row.in); row.out = r2(row.out);
    if (!low || row.balance < low.balance) low = { date: d, balance: row.balance };
    out.push(row);
  }
  const at = (n) => out[Math.min(n, out.length - 1)]?.balance ?? null;
  return { start, days: out, items, low, at: { 30: at(30), 60: at(60), 90: at(90) }, totals: { in: r2(totals.in), out: r2(totals.out), living: r2(totals.living) }, left, living: r2(living), usual };
}

const rm = (n) => `${n < 0 ? "-" : ""}RM${Math.abs(n).toLocaleString("en-MY", { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
/** The morning report's one line, or "": the balance goes under what Wan wants to keep within 30 days. Said on Mondays, and every day once it
    is a week away or less. Nothing without a typed balance: a forecast from zero would be a false alarm. */
export function cashLine({ today, cash, lang = "bm", ...rest }) {
  const f = forecast({ today, days: 30, cash, ...rest });
  const floor = Number(cash?.floor) || 0, hit = f.start && f.days.find((d) => d.balance < floor);
  if (!hit) return "";
  const away = daysBetween(today, hit.date), monday = new Date(`${today}T00:00:00Z`).getUTCDay() === 1;
  if (away > 7 && !monday) return "";
  const on = `${hit.date.slice(8)}/${hit.date.slice(5, 7)}`;
  return lang === "en" ? `💧 Cash forecast: about ${rm(f.low.balance)} at its lowest, under your ${rm(floor)} from ${on}.` : `💧 Ramalan tunai: paling rendah kira-kira ${rm(f.low.balance)}, di bawah ${rm(floor)} mulai ${on}.`;
}
