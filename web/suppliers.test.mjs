/* Pembekal (Wan, 27 Dec 2026). Made-up rows only.   node web/suppliers.test.mjs */
import assert from "node:assert/strict";
import { blankDoc, blankSupplier, docRow, owed, supplierList, supplierRow, supplierSummary, tagsOf, validateDoc, validateSupplier } from "./src/lib/suppliers.js";

let n = 0;
const t = (name, fn) => { fn(); n += 1; console.log(`ok - ${name}`); };
const TODAY = "2027-01-10";
const S = (o) => ({ id: "a", name: "Makmal Contoh", supplies: "ujian", books: ["wsregulab"], tags: ["makmal"], status: "active", ...o });
const D = (o) => ({ id: "d", supplier_id: "a", kind: "invoice", status: "open", amount: 1000, paid: 0, currency: "MYR", doc_date: "2026-12-01", ...o });

t("only an open invoice with a price is owed, and never less than nothing", () => {
  assert.equal(owed(D({ paid: 300.1 })), 699.9);
  assert.equal(owed(D({ paid: 1200 })), 0);
  for (const o of [{ kind: "quotation" }, { status: "paid" }, { status: "void" }, { amount: null }]) assert.equal(owed(D(o)), 0);
});
t("a balance to check is shown apart from what is owed; foreign money is in neither", () => {
  const s = supplierSummary([S(), S({ id: "b", status: "offer" }), S({ id: "c", status: "past" })],
    [D({ due_date: "2027-01-09" }), D({ paid: 400, due_date: "2027-01-10" }), D({ needs_check: true, amount: 5000 }), D({ currency: "USD" }), D({ kind: "quotation" }), D({ kind: "quotation", status: "accepted" })], TODAY);
  assert.deepEqual(s, { suppliers: 2, inUse: 1, owe: 1600, oweCount: 2, check: 5000, checkCount: 1, late: 1, quotes: 1 });
});
t("the list finds a supplier by its paper, filters by business, and puts open balances first", () => {
  const sup = [S({ name: "Zeta" }), S({ id: "b", name: "Alfa", books: [], tags: ["hygr"] })], docs = [D({ number: "INV-77", business_id: "valorith" }), D({ id: "e", number: "INV-90", doc_date: "2027-01-01" })];
  const all = supplierList(sup, docs);
  assert.deepEqual(all.map((s) => s.name), ["Zeta", "Alfa"]);
  assert.deepEqual([all[0].owe, all[0].docs.map((d) => d.number)], [2000, ["INV-90", "INV-77"]]);
  assert.deepEqual(supplierList(sup, docs, { q: "inv-77" }).map((s) => s.name), ["Zeta"]);
  assert.deepEqual(supplierList(sup, docs, { book: "valorith" }).map((s) => s.name), ["Zeta"], "used on one paper is used");
  assert.deepEqual(supplierList(sup, docs, { tag: "hygr" }).map((s) => s.name), ["Alfa"]);
  assert.deepEqual(tagsOf(sup), ["hygr", "makmal"]);
});
t("what is saved: full payment closes an invoice, a quotation is never paid, a closed paper needs no check", () => {
  const base = { ...blankDoc("a", TODAY), number: " X1 ", amount: "100" };
  assert.deepEqual([docRow({ ...base, paid: "100" }).status, docRow({ ...base, paid: "40", needs_check: true }).status, docRow({ ...base, paid: "40", needs_check: true }).needs_check], ["paid", "open", true]);
  const ticked = docRow({ ...base, status: "paid", needs_check: true });
  assert.deepEqual([ticked.paid, ticked.needs_check, ticked.number], [100, false, "X1"], "marked paid = paid in full");
  assert.deepEqual([docRow({ ...base, kind: "quotation", paid: "5", status: "paid" }).status, docRow({ ...base, kind: "quotation", paid: "5" }).paid], ["open", 0]);
  assert.equal(docRow({ ...base, kind: "quotation", amount: "" }).amount, null);
});
t("a form that is not ready says what is missing", () => {
  assert.deepEqual(validateSupplier({ ...blankSupplier(), url: "contoh.my" }).length, 2);
  assert.deepEqual(validateDoc(blankDoc("a", TODAY)).length, 2);
  assert.deepEqual(validateDoc({ ...blankDoc("a", TODAY), kind: "quotation", item: "ujian" }), []);
  assert.deepEqual(supplierRow({ ...blankSupplier(), name: " A ", tags: "Makmal, makmal; OEM" }).tags, ["makmal", "oem"]);
});
console.log(`suppliers.test.mjs: ${n} groups OK`);
