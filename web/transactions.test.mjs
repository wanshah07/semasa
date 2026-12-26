// Transaksi (web/src/lib/transactions.js) and what Money overview makes of it. Made-up people and figures only: this repo is public.
import assert from "node:assert/strict";
import { feedLine, filterTx, hasReceipt, taxBooks, txMYR, txRow, txSummary, validateTx } from "./src/lib/transactions.js";
import { moneyMovements } from "./src/lib/money.js";
let n = 0;
const t = (name, fn) => { fn(); n += 1; console.log("ok -", name); };
const tx = (o) => ({ id: "x", tx_date: "2026-03-10", direction: "out", merchant: "Kedai A", amount: 20, currency: "MYR", category: "makan", business_id: null, needs_check: false, relief: "", ...o });

t("a foreign amount is never converted by guess", () => {
  assert.equal(txMYR(tx({ currency: "USD", amount: 5 })), null);
  assert.equal(txMYR(tx({ currency: "USD", amount: 5, amount_myr: 21.3 })), 21.3);
  assert.equal(txMYR(tx({ currency: "myr", amount: 5 })), 5);
});
t("a row to check is counted apart, a transfer is neither, a foreign row with no ringgit is named", () => {
  const s = txSummary([tx({}), tx({ direction: "in", amount: 100 }), tx({ direction: "in", amount: 900, needs_check: true }), tx({ needs_check: true, amount: 7 }), tx({ direction: "transfer", amount: 500 }), tx({ currency: "USD" })]);
  assert.deepEqual([s.in, s.out, s.net, s.check, s.checkIn, s.checkOut, s.foreign, s.count], [100, 20, 80, 2, 900, 7, 1, 6]);
});
t("filters: year, month, whose books, to check, words, newest first", () => {
  const rows = [tx({ id: "a" }), tx({ id: "b", tx_date: "2026-05-01", business_id: "valorith", merchant: "Botol Kaca" }), tx({ id: "c", tx_date: "2025-12-31", needs_check: true })];
  const ids = (f) => filterTx(rows, f).map((x) => x.id);
  assert.deepEqual(ids({}), ["b", "a", "c"]);
  assert.deepEqual(ids({ year: "2026", month: "05" }), ["b"]);
  assert.deepEqual(ids({ book: "personal" }), ["a", "c"]);
  assert.deepEqual(ids({ book: "valorith" }), ["b"]);
  assert.deepEqual(ids({ check: true }), ["c"]);
  assert.deepEqual(ids({ q: "kaca botol" }), ["b"]);
});
const receipt = { id: "r", status: "read", doc_date: "2026-03-11", total: 20, currency: "MYR", business_id: null };
t("a payment a receipt already covers is found by ringgit, books and day", () => {
  assert.equal(hasReceipt(tx({}), [receipt]), true);
  assert.equal(hasReceipt(tx({ amount: 21 }), [receipt]), false);
  assert.equal(hasReceipt(tx({ business_id: "valorith" }), [receipt]), false);
  assert.equal(hasReceipt(tx({ tx_date: "2026-03-14" }), [receipt]), false);
});
t("money overview: no payment is counted twice, and one to check is pending", () => {
  const sub = { id: "s1", vendor: "Alat", name: "Pro", amount: 30, currency: "MYR", cycle: "monthly", status: "active", last_paid: "2026-03-05" };
  const moves = moneyMovements({ receipts: [receipt], subs: [sub], txs: [
    tx({ id: "1" }), tx({ id: "2", amount: 30, subscription_id: "s1", tx_date: "2026-03-05" }), tx({ id: "3", direction: "in", amount: 400, billing_doc_id: "inv" }),
    tx({ id: "4", direction: "in", amount: 60 }), tx({ id: "5", direction: "in", amount: 800, needs_check: true }), tx({ id: "6", direction: "transfer" })] }, "2026-03-20");
  assert.deepEqual(moves.filter((m) => m.status === "Completed").map((m) => m.id).sort(), ["rct-r", "tx-2", "tx-4"]);
  assert.deepEqual(moves.filter((m) => m.status === "Pending").map((m) => m.id), ["tx-5"]);
  assert.equal(moves.find((m) => m.id === "tx-2").amount, -30);
});
t("tax books: invoices by the year issued, sales without an invoice, expenses once, unchecked money apart", () => {
  const b = taxBooks({ year: 2026, businesses: [{ id: "wsregulab", name: "A" }, { id: "valorith", name: "B" }], receipts: [{ ...receipt, business_id: "valorith" }],
    docs: [{ kind: "invoice", status: "sent", total: 1000, issue_date: "2026-12-20", business_id: "wsregulab" }, { kind: "invoice", status: "void", total: 5, issue_date: "2026-01-01", business_id: "wsregulab" },
      { kind: "receipt", status: "issued", total: 1000, issue_date: "2026-12-21", business_id: "wsregulab" }, { kind: "invoice", status: "paid", total: 70, issue_date: "2025-12-31", business_id: "wsregulab" }],
    txs: [tx({ business_id: "valorith" }), tx({ business_id: "valorith", amount: 50, category: "iklan" }), tx({ business_id: "valorith", direction: "in", category: "pendapatan", amount: 300 }),
      tx({ business_id: "valorith", direction: "in", category: "lain", amount: 5000 }), tx({ business_id: "valorith", direction: "in", category: "pendapatan", amount: 9000, needs_check: true }),
      tx({ business_id: "wsregulab", direction: "in", category: "pendapatan", amount: 500, billing_doc_id: "d" }), tx({ category: "zakat", amount: 40 }), tx({ relief: "sports", amount: 90 }), tx({ relief: "sports", amount: 10 })] });
  const [ws, va] = b.businesses;
  assert.deepEqual([ws.invoiced, ws.sales, ws.expenses, ws.profit], [1000, 0, 0, 1000]);
  assert.deepEqual([va.sales, va.expenses, va.profit, va.unchecked, va.uncheckedIn], [300, 70, 230, 1, 9000], "money put in by the owner is not income, and the receipt's payment is counted once");
  assert.deepEqual([b.profit, b.zakat, b.found.sports], [1230, 40, 100]);
});
t("the form: what is missing, and what is kept", () => {
  assert.deepEqual(validateTx({ tx_date: "", merchant: " ", amount: 0, account_last4: "12a" }), ["tarikh", "nama", "jumlah", "4 angka akhir akaun"]);
  const r = txRow({ tx_date: "2026-01-02", direction: "x", merchant: " A ", amount: "3.456", currency: "usd", amount_myr: "", business_id: "" });
  assert.deepEqual([r.direction, r.merchant, r.amount, r.currency, r.amount_myr, r.business_id, r.needs_check], ["out", "A", 3.46, "USD", null, null, false]);
});
t("the line under the title says when the e-mails were last read, and when something is wrong", () => {
  const now = Date.parse("2027-01-10T01:00:00Z"), at = "2027-01-09T22:52:00Z";
  assert.equal(feedLine(null), null);
  const ok = feedLine({ at, new: 3, boxes: { 4: { ok: at, error: "" } } }, "bm", now);
  assert.equal(ok.bad, false); assert.match(ok.text, /10\/01 06:52, 3 baharu/);
  assert.equal(feedLine({ at, boxes: { 4: { error: "x" } } }, "en", now).bad, true);
  assert.equal(feedLine({ at }, "bm", now + 2 * 86400_000).bad, true, "a reader that stopped is said, not hidden");
});
console.log(`${n} transactions checks passed`);
