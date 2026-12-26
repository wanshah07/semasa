/* Perancang, the money half (Wan, 26 Dec 2026): goals, the budget against what was spent, and the reliefs still open. Pure functions
   (web/plannerMoney.test.mjs). A payment still marked "to check" is never counted as spent or earned: it is shown beside the figure. */
import { r2 } from "./billing.js";
import { PERSONAL } from "./businesses.js";
import { TX_CATEGORIES, bookOf, hasReceipt, taxBooks, txMYR } from "./transactions.js";
import { amountMYR as receiptMYR } from "./receipts.js";
import { reliefLines } from "./tax.js";
import { addMonths, collect, daysBetween } from "../../../supabase/functions/semasa-calendar/planner.js";

const inMonth = (d, month) => String(d || "").startsWith(month);
const inBook = (x, book) => book === "all" || bookOf(x) === book;

/* ---- goals ---- */
/** Where a goal's number comes from: typed by Wan, or added up from confirmed transactions since its first day. */
export const GOAL_SOURCES = { manual: ["Saya taip sendiri", "I type it"], income: ["Wang masuk (Transaksi)", "Money in (Transactions)"], net: ["Wang masuk tolak keluar", "Money in less money out"] };
export const blankGoal = (today) => ({ title: "", unit: "RM", source: "manual", book: "all", start_value: 0, target: "", start_date: `${today.slice(0, 4)}-01-01`, end_date: `${today.slice(0, 4)}-12-31`, results: [] });
export function validateGoal(g, t = (bm) => bm) {
  const bad = [];
  if (!String(g.title || "").trim()) bad.push(t("nama matlamat", "the goal's name"));
  if (!(Number(g.target) > 0) || Number(g.target) === Number(g.start_value)) bad.push(t("sasaran", "a target"));
  if (!g.start_date || !g.end_date || g.end_date <= g.start_date) bad.push(t("tarikh mula dan tamat", "start and end dates"));
  return bad;
}
/** The value on `date`: the last result typed by then, or the transactions added up to it. null = nothing recorded yet. */
export function goalValue(g, date, txs = []) {
  const start = Number(g.start_value) || 0;
  if (date < g.start_date) return null;
  if (g.source === "income" || g.source === "net") {
    let sum = start;
    for (const x of txs) {
      const d = String(x.tx_date);
      if (x.needs_check || x.direction === "transfer" || d < g.start_date || d > date || d > g.end_date || !inBook(x, g.book || "all")) continue;
      const rm = txMYR(x);
      if (rm != null && (x.direction === "in" || g.source === "net")) sum += x.direction === "in" ? rm : -rm;
    }
    return r2(sum);
  }
  const past = (g.results || []).filter((r) => r.date <= date).sort((a, b) => a.date.localeCompare(b.date));
  return past.length ? Number(past[past.length - 1].value) : null;
}
/** Where a straight line from start to target would be on `date`. */
export function plannedOn(g, date) {
  const start = Number(g.start_value) || 0, all = daysBetween(g.start_date, g.end_date) || 1;
  const gone = Math.min(all, Math.max(0, daysBetween(g.start_date, date)));
  return r2(start + ((Number(g.target) - start) * gone) / all);
}
/** Everything the goal card and its chart show. */
export function goalState(g, today, txs = []) {
  const start = Number(g.start_value) || 0, target = Number(g.target) || 0;
  const now = goalValue(g, today, txs) ?? start, span = target - start || 1;
  // typed: a point where a result was typed; added up: the first of each month. Always the first day, today and the last day
  const typed = g.source !== "income" && g.source !== "net", days = new Set([g.start_date, g.end_date]);
  if (typed) (g.results || []).forEach((r) => days.add(r.date));
  else for (let n = 1, d; n < 121 && (d = addMonths(`${g.start_date.slice(0, 7)}-01`, n)) < g.end_date; n++) days.add(d);
  if (today > g.start_date && today < g.end_date) days.add(today);
  const points = [...days].filter((d) => d >= g.start_date && d <= g.end_date).sort()
    .map((date) => ({ date, at: Date.parse(`${date}T00:00:00Z`), planned: plannedOn(g, date), actual: date > today ? null : goalValue(g, date, txs) ?? (date === g.start_date ? start : null), ...(date === today ? { today: true } : {}) }));
  const planned = plannedOn(g, today);
  return { now, target, start, pct: Math.max(0, Math.min(100, Math.round(((now - start) / span) * 100))), planned, ahead: r2((now - planned) * Math.sign(span)), left: r2(target - now), daysLeft: Math.max(0, daysBetween(today, g.end_date)), done: (now - target) * Math.sign(span) >= 0, points };
}

/* ---- the budget ---- */
/** The categories a budget can have: money out only. */
export const BUDGET_CATEGORIES = TX_CATEGORIES.filter((c) => !["pendapatan", "gaji"].includes(c));
/* a bill's own category (Langganan) → the category its payment is filed under (Transaksi) */
const BILL_CATEGORY = { software: "langganan", membership: "langganan", telco: "utiliti", utilities: "utiliti", insurance: "insurans", finance: "pinjaman", other: "lain" };

/** The budget in force in a month: the latest one set for that month or before, so a budget carries on until Wan changes it. */
export function budgetFor(budget, book, month) {
  const months = budget?.[book] || {};
  const key = Object.keys(months).filter((m) => m <= month).sort().pop();
  return { rows: key ? months[key] : {}, since: key || "" };
}
/** The stored budget with one category of one month changed. The month starts from what was in force; earlier months never move. */
export function withBudget(budget, book, month, category, value) {
  const rows = { ...budgetFor(budget, book, month).rows };
  if (value === "" || value == null || !(Number(value) >= 0)) delete rows[category]; else rows[category] = r2(value);
  return { ...(budget || {}), [book]: { ...(budget?.[book] || {}), [month]: rows } };
}
/** A month's money by category: { rows: [{ code, budget, spent, planned, check, left, pct }], totals }. `planned` = bills of this month
    whose date has not come; `check` = payments Wan has not confirmed. A purchase receipt counts when no payment covers it. */
export function budgetMonth({ month, today, book = PERSONAL, budget, txs = [], receipts = [], subs = [] }) {
  const set = budgetFor(budget, book, month);
  const by = Object.fromEntries(BUDGET_CATEGORIES.map((c) => [c, { code: c, budget: set.rows[c] ?? null, spent: 0, planned: 0, check: 0 }]));
  const slot = (c) => by[c] || by.lain;
  let income = 0, checkIn = 0, foreign = 0;
  const mine = txs.filter((x) => inMonth(x.tx_date, month) && inBook(x, book) && x.direction !== "transfer");
  for (const x of mine) {
    const rm = txMYR(x);
    if (rm == null) { foreign += 1; continue; }
    if (x.direction === "in") { if (x.needs_check) checkIn = r2(checkIn + rm); else income = r2(income + rm); continue; }
    const s = slot(x.category), k = x.needs_check ? "check" : "spent";
    s[k] = r2(s[k] + rm);
  }
  for (const r of receipts) {
    if (r.status === "error" || !inMonth(r.doc_date, month) || !inBook(r, book)) continue;
    const rm = receiptMYR(r);
    if (rm == null) { foreign += 1; continue; }
    if (txs.some((x) => hasReceipt(x, [r]))) continue;
    const s = slot(r.category); s.spent = r2(s.spent + rm);
  }
  const first = `${month}-01`;
  if (month >= today.slice(0, 7)) {
    for (const e of collect({ from: first, to: `${month}-31`, today, subs })) {
      if (e.kind !== "bill" || e.amount == null || !(book === "all" || e.book === book)) continue;
      // already paid by a payment of this month tied to it? then it is spent, not planned
      if (mine.some((x) => x.subscription_id === e.ref && x.direction === "out")) continue;
      const s = slot(BILL_CATEGORY[e.category] || "lain"); s.planned = r2(s.planned + e.amount);
    }
  }
  const rows = Object.values(by).map((s) => ({ ...s, left: s.budget == null ? null : r2(s.budget - s.spent), pct: s.budget ? Math.round((s.spent / s.budget) * 100) : null, over: s.budget != null && s.spent > s.budget }));
  const sum = (k) => r2(rows.reduce((n, s) => n + (s[k] || 0), 0));
  const totals = { budget: sum("budget"), spent: sum("spent"), planned: sum("planned"), check: sum("check"), income, checkIn, foreign };
  return { rows, since: set.since, totals: { ...totals, left: r2(totals.budget - totals.spent), net: r2(income - totals.spent) } };
}
/** The twelve months of a year, for the chart and the report. */
export const budgetYear = ({ year, ...rest }) => Array.from({ length: 12 }, (_, i) => { const month = `${year}-${String(i + 1).padStart(2, "0")}`; return { month, ...budgetMonth({ ...rest, month }).totals }; });

/* ---- the reliefs still open ---- */
/** What can still be claimed for a year: [{ code, bm, en, cap, used, left, pct }], the ones already begun first. The figures are the tax
    page's own (typed there, else tagged in Transaksi), so the two pages always agree. */
export function reliefLeft({ year, stored = {}, docs = [], txs = [], receipts = [], businesses = [] }) {
  const { found } = taxBooks({ year, docs, txs, receipts, businesses, receiptMYR });
  return reliefLines(year, stored.reliefs || {}, found).filter((r) => !r.auto && !r.fixed && r.cap != null)
    .map((r) => ({ code: r.code, bm: r.bm, en: r.en, cap: r.cap, used: r.claim, left: r2(r.cap - r.claim), over: r.over, pct: Math.round((r.claim / r.cap) * 100) }))
    .sort((a, b) => (b.used > 0) - (a.used > 0) || b.pct - a.pct || b.left - a.left);
}
