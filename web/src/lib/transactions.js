/* Transaksi (supabase/113_tax_and_transactions.sql; Wan, 25 Dec 2026: "add personal segment other than ws regulab and valorith ...
   list out all transaction there"). Pure, so web/transactions.test.mjs runs it under Node.

   A row still marked `needs_check` is money whose owner or purpose the e-mail did not say (a bank alert never names the payer).
   It is listed, and never summed as income, as spending or into the tax estimate, until Wan confirms it. */
import { r2 } from "./billing.js";
import { PERSONAL } from "./businesses.js";

export const DIRECTIONS = ["out", "in", "transfer"];
export const DIRECTION_WORDS = { out: ["Keluar", "Out"], in: ["Masuk", "In"], transfer: ["Pindahan sendiri", "Own transfer"] };
export const TX_CATEGORIES = ["pendapatan", "gaji", "makan", "pengangkutan", "perjalanan", "bekalan", "pejabat", "klien", "iklan", "langganan", "utiliti", "rumah", "pinjaman", "insurans", "perubatan", "pendidikan", "gajet", "zakat", "cukai", "lain"];
export const TX_CATEGORY_WORDS = {
  pendapatan: ["Pendapatan", "Income"], gaji: ["Gaji", "Salary"], makan: ["Makan", "Food"], pengangkutan: ["Pengangkutan", "Transport"], perjalanan: ["Perjalanan", "Travel"],
  bekalan: ["Bekalan", "Supplies"], pejabat: ["Pejabat", "Office"], klien: ["Klien", "Client"], iklan: ["Iklan", "Advertising"], langganan: ["Langganan", "Subscription"], utiliti: ["Utiliti", "Utilities"],
  rumah: ["Rumah", "Home"], pinjaman: ["Pinjaman", "Loan"], insurans: ["Insurans", "Insurance"], perubatan: ["Perubatan", "Medical"], pendidikan: ["Pendidikan", "Education"], gajet: ["Gajet", "Gadgets"],
  zakat: ["Zakat", "Zakat"], cukai: ["Cukai", "Tax"], lain: ["Lain", "Other"],
};

const isMYR = (c) => !c || String(c).toUpperCase() === "MYR";
/** The ringgit of a row: what the bank took for a foreign payment, or null when that is not known (never converted by guess). */
export function txMYR(x) {
  if (x.amount_myr != null && x.amount_myr !== "") return r2(x.amount_myr);
  return isMYR(x.currency) ? r2(x.amount) : null;
}
export const bookOf = (x) => x.business_id || PERSONAL;

/** The rows the page shows. `year`/`month` "" = all; book "all", "personal" or a business id; q searches the words. */
export function filterTx(rows, { year = "", month = "", book = "all", direction = "", check = false, q = "" } = {}) {
  const words = String(q).toLowerCase().split(/\s+/).filter(Boolean);
  return (rows || []).filter((x) => {
    if (year && !String(x.tx_date).startsWith(String(year))) return false;
    if (month && String(x.tx_date).slice(5, 7) !== month) return false;
    if (book !== "all" && bookOf(x) !== book) return false;
    if (direction && x.direction !== direction) return false;
    if (check && !x.needs_check) return false;
    const hay = [x.merchant, x.description, x.reference, x.category, x.method, x.notes, x.account_last4, x.amount].join(" ").toLowerCase();
    return words.every((w) => hay.includes(w));
  }).sort((a, b) => String(b.tx_date).localeCompare(String(a.tx_date)) || String(a.merchant).localeCompare(String(b.merchant)));
}

/** Money in, money out and what still waits for Wan. A transfer between his own accounts is neither. */
export function txSummary(rows) {
  const s = { count: 0, in: 0, out: 0, check: 0, checkIn: 0, checkOut: 0, foreign: 0 };
  for (const x of rows || []) {
    s.count += 1;
    if (x.direction === "transfer") continue;
    const rm = txMYR(x);
    if (rm == null) { s.foreign += 1; continue; }
    const side = x.direction === "in" ? "in" : "out";
    if (x.needs_check) { s.check += 1; s[side === "in" ? "checkIn" : "checkOut"] = r2(s[side === "in" ? "checkIn" : "checkOut"] + rm); }
    else s[side] = r2(s[side] + rm);
  }
  s.net = r2(s.in - s.out);
  return s;
}

/** The line under the title: when the nightly reader last read Wan's payment e-mails, and whether something is wrong. null before
    its first run. `now` is injectable for the test. */
export function feedLine(state, lang = "bm", now = Date.now()) {
  if (!state?.at) return null;
  const en = lang === "en", at = Date.parse(state.at);
  const here = new Date(at + 8 * 3600_000).toISOString();
  const when = `${here.slice(8, 10)}/${here.slice(5, 7)} ${here.slice(11, 16)}`;
  if (Object.values(state.boxes || {}).some((b) => b?.error)) return { bad: true, text: en ? `Read from your e-mail ${when}, but one mailbox could not be opened.` : `Dibaca daripada e-mel ${when}, tetapi satu peti tidak dapat dibuka.` };
  if (now - at > 36 * 3600_000) return { bad: true, text: en ? `Your e-mail was last read ${when}: the nightly reading has not run since.` : `E-mel terakhir dibaca ${when}: bacaan malam belum berjalan selepas itu.` };
  return { bad: false, text: en ? `Read from your e-mail every night. Last: ${when}, ${state.new || 0} new.` : `Dibaca daripada e-mel setiap malam. Terakhir: ${when}, ${state.new || 0} baharu.` };
}

const dayGap = (a, b) => Math.abs(Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86400_000;
/** True when a purchase receipt already filed is the same payment: same ringgit, same books, within a day. */
export function hasReceipt(x, receipts) {
  const rm = txMYR(x);
  return x.direction === "out" && rm != null && (receipts || []).some((r) => r.status !== "error" && r.doc_date && isMYR(r.currency)
    && Math.abs((Number(r.total) || 0) - rm) < 0.005 && bookOf(r) === bookOf(x) && dayGap(r.doc_date, x.tx_date) <= 1);
}

/** What the tax page needs from the books of one year. Business income is what was INVOICED in the year, paid or not (a debt
    counts when it arises), plus money in with no invoice; expenses are the purchase receipts and the payments no receipt covers.
    Rows still to be checked are kept apart in `unchecked`. `receiptMYR` reads a receipt's ringgit (lib/receipts.js). */
export function taxBooks({ year, docs = [], txs = [], receipts = [], businesses = [], receiptMYR = (r) => (isMYR(r.currency) ? Number(r.total) || 0 : null) }) {
  const inYear = (d) => String(d || "").startsWith(String(year));
  const by = {};
  const slot = (id) => (by[id] ||= { id, name: businesses.find((b) => b.id === id)?.name || id, invoiced: 0, sales: 0, expenses: 0, unchecked: 0, uncheckedIn: 0 });
  businesses.forEach((b) => slot(b.id));
  const found = {};
  let zakat = 0;
  for (const d of docs) {
    if (d.kind !== "invoice" || ["draft", "void"].includes(d.status) || !isMYR(d.currency) || !inYear(d.issue_date)) continue;
    const s = slot(d.business_id || "wsregulab"); s.invoiced = r2(s.invoiced + (Number(d.total) || 0));
  }
  for (const r of receipts) {
    if (r.status === "error" || !r.business_id || !inYear(r.doc_date)) continue;
    const rm = receiptMYR(r);
    if (rm != null) { const s = slot(r.business_id); s.expenses = r2(s.expenses + rm); }
  }
  for (const x of txs) {
    if (!inYear(x.tx_date) || x.direction === "transfer") continue;
    const rm = txMYR(x);
    if (rm == null) continue;
    if (x.needs_check) {
      if (x.business_id) { const s = slot(x.business_id); s.unchecked += 1; if (x.direction === "in") s.uncheckedIn = r2(s.uncheckedIn + rm); }
      continue;
    }
    if (x.business_id) {
      const s = slot(x.business_id);
      if (x.direction === "in") { if (!x.billing_doc_id && x.category === "pendapatan") s.sales = r2(s.sales + rm); }
      else if (!["cukai", "zakat"].includes(x.category) && !hasReceipt(x, receipts)) s.expenses = r2(s.expenses + rm);
    } else if (x.direction === "out") {
      if (x.category === "zakat") zakat = r2(zakat + rm);
      else if (x.relief && x.relief !== "business") found[x.relief] = r2((found[x.relief] || 0) + rm);
    }
  }
  const list = Object.values(by).map((s) => ({ ...s, income: r2(s.invoiced + s.sales), profit: r2(s.invoiced + s.sales - s.expenses) }));
  return { businesses: list, profit: r2(list.reduce((n, s) => n + s.profit, 0)), unchecked: list.reduce((n, s) => n + s.unchecked, 0), uncheckedIn: r2(list.reduce((n, s) => n + s.uncheckedIn, 0)), found, zakat };
}

export const blankTx = (day) => ({ tx_date: day, direction: "out", merchant: "", description: "", amount: "", currency: "MYR", amount_myr: "", category: "lain", method: "", account_last4: "", reference: "", business_id: null, relief: "", needs_check: false, notes: "" });
export function validateTx(f) {
  const bad = [];
  if (!/^\d{4}-\d{2}-\d{2}$/.test(f.tx_date || "")) bad.push("tarikh");
  if (!String(f.merchant || "").trim()) bad.push("nama");
  if (!(Number(f.amount) > 0)) bad.push("jumlah");
  if (f.account_last4 && !/^\d{1,4}$/.test(f.account_last4)) bad.push("4 angka akhir akaun");
  return bad;
}
export function txRow(f) {
  const s = (v) => String(v ?? "").trim();
  return { tx_date: f.tx_date, direction: DIRECTIONS.includes(f.direction) ? f.direction : "out", merchant: s(f.merchant), description: s(f.description), amount: r2(f.amount),
    currency: (s(f.currency) || "MYR").toUpperCase().slice(0, 3), amount_myr: f.amount_myr === "" || f.amount_myr == null ? null : r2(f.amount_myr), category: s(f.category) || "lain",
    method: s(f.method), account_last4: s(f.account_last4), reference: s(f.reference), business_id: f.business_id || null, relief: s(f.relief), needs_check: Boolean(f.needs_check), notes: s(f.notes) };
}
