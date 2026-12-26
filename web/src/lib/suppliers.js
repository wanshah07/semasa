/* Pembekal (Wan, 27 Dec 2026; supabase/119): who he buys from, their quotations and their invoices. Pure, so web/suppliers.test.mjs runs
   it under Node. The money is counted in Transaksi, once: nothing here is added to money out. A balance marked "to check" is shown and
   never counted as owed, because a paper the bank does not match is not proof of a debt. */
import { daysBetween, r2 } from "./billing.js";

export const SUPPLIER_STATUS = { active: ["Digunakan", "In use"], offer: ["Belum pernah beli", "Not used yet"], past: ["Dahulu", "Past"] };
export const DOC_KINDS = { quotation: ["Sebut harga", "Quotation"], invoice: ["Invois", "Invoice"] };
export const DOC_STATUS = {
  quotation: { open: ["Belum pilih", "Not decided"], accepted: ["Diterima", "Accepted"], declined: ["Tidak dipilih", "Not chosen"] },
  invoice: { open: ["Belum selesai", "Open"], paid: ["Dibayar", "Paid"], void: ["Dibatalkan", "Void"] },
};
const isMYR = (d) => !d.currency || String(d.currency).toUpperCase() === "MYR";

/** What is left to pay on an invoice: 0 for a quotation, a paid or void paper, or one with no price. */
export const owed = (d) => (d.kind !== "invoice" || d.status !== "open" || d.amount == null ? 0 : Math.max(0, r2(Number(d.amount) - (Number(d.paid) || 0))));

/** The tiles: `owe` is confirmed and in ringgit, `check` is the balance the papers and the bank do not agree on. */
export function supplierSummary(suppliers, docs, today) {
  const open = (docs || []).filter((d) => owed(d) > 0 && isMYR(d));
  const sum = (xs) => r2(xs.reduce((n, d) => n + owed(d), 0));
  const sure = open.filter((d) => !d.needs_check), check = open.filter((d) => d.needs_check);
  const late = sure.filter((d) => d.due_date && daysBetween(d.due_date, today) > 0);
  const quotes = (docs || []).filter((d) => d.kind === "quotation" && d.status === "open");
  return { suppliers: (suppliers || []).filter((s) => s.status !== "past").length, inUse: (suppliers || []).filter((s) => s.status === "active").length,
    owe: sum(sure), oweCount: sure.length, check: sum(check), checkCount: check.length, late: late.length, quotes: quotes.length };
}

/** The suppliers that match, each with its papers (newest first) and its balances; the ones with money open come first, then by name. */
export function supplierList(suppliers, docs, { q = "", book = "all", status = "", tag = "" } = {}) {
  const words = String(q).toLowerCase().split(/\s+/).filter(Boolean);
  const by = new Map();
  for (const d of docs || []) by.set(d.supplier_id, [...(by.get(d.supplier_id) || []), d]);
  return (suppliers || []).map((s) => {
    const mine = (by.get(s.id) || []).sort((a, b) => String(b.doc_date || "").localeCompare(String(a.doc_date || "")));
    const open = mine.filter((d) => owed(d) > 0 && isMYR(d));
    return { ...s, docs: mine, owe: r2(open.filter((d) => !d.needs_check).reduce((n, d) => n + owed(d), 0)), check: r2(open.filter((d) => d.needs_check).reduce((n, d) => n + owed(d), 0)) };
  }).filter((s) => {
    if (book !== "all" && !(s.books || []).includes(book) && !s.docs.some((d) => d.business_id === book)) return false;
    if (status && s.status !== status) return false;
    if (tag && !(s.tags || []).includes(tag)) return false;
    const hay = [s.name, s.supplies, s.contact, s.phone, s.email, s.notes, ...(s.tags || []), ...s.docs.flatMap((d) => [d.number, d.item])].join(" ").toLowerCase();
    return words.every((w) => hay.includes(w));
  }).sort((a, b) => (b.owe + b.check > 0) - (a.owe + a.check > 0) || a.name.localeCompare(b.name));
}
export const tagsOf = (suppliers) => [...new Set((suppliers || []).flatMap((s) => s.tags || []))].sort();

export const blankSupplier = () => ({ name: "", supplies: "", contact: "", phone: "", email: "", url: "", books: [], tags: "", status: "active", notes: "" });
export const blankDoc = (supplier_id, today) => ({ supplier_id, kind: "invoice", number: "", doc_date: today, due_date: "", item: "", amount: "", paid: "", currency: "MYR", status: "open", business_id: null, client_id: "", needs_check: false, notes: "" });

const s1 = (v) => String(v ?? "").trim();
export function validateSupplier(f, t = (bm) => bm) {
  const bad = [];
  if (!s1(f.name)) bad.push(t("nama", "a name"));
  if (s1(f.url) && !/^https?:\/\//i.test(s1(f.url))) bad.push(t("pautan bermula https://", "a link starting with https://"));
  return bad;
}
export const supplierRow = (f) => ({ name: s1(f.name).slice(0, 200), supplies: s1(f.supplies), contact: s1(f.contact), phone: s1(f.phone), email: s1(f.email), url: s1(f.url), books: f.books || [],
  tags: [...new Set((Array.isArray(f.tags) ? f.tags : s1(f.tags).split(/[,;\n]/)).map((x) => s1(x).toLowerCase()).filter(Boolean))], status: f.status in SUPPLIER_STATUS ? f.status : "active", notes: s1(f.notes) });
export function validateDoc(f, t = (bm) => bm) {
  const bad = [], amount = s1(f.amount), paid = s1(f.paid);
  if (!s1(f.item) && !s1(f.number)) bad.push(t("perkara atau nombor", "the item or a number"));
  if (amount && !(Number(amount) >= 0)) bad.push(t("jumlah", "the amount"));
  if (paid && !(Number(paid) >= 0)) bad.push(t("dibayar", "the amount paid"));
  if (f.kind === "invoice" && !amount) bad.push(t("jumlah invois", "the invoice's amount"));
  return bad;
}
/** The row as the database takes it. An invoice paid in full is closed; a status of the other kind falls back to open. */
export function docRow(f) {
  const kind = f.kind === "quotation" ? "quotation" : "invoice", amount = s1(f.amount) === "" ? null : r2(f.amount);
  const paid = kind === "invoice" ? r2(f.paid || 0) : 0;
  let status = f.status in DOC_STATUS[kind] ? f.status : "open";
  if (status === "open" && kind === "invoice" && amount > 0 && paid >= amount) status = "paid";
  return { supplier_id: f.supplier_id, kind, number: s1(f.number), doc_date: f.doc_date || null, due_date: f.due_date || null, item: s1(f.item), amount, paid: status === "paid" && amount != null ? Math.max(paid, amount) : paid,
    currency: (s1(f.currency) || "MYR").toUpperCase().slice(0, 3), status, business_id: f.business_id || null, client_id: f.client_id || null, needs_check: status === "open" && Boolean(f.needs_check), notes: s1(f.notes) };
}
