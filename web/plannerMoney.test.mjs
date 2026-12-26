// Perancang, the money half: goals, the budget, the reliefs left and the reports. Made-up data only.
import assert from "node:assert/strict";
import { BUDGET_CATEGORIES, blankGoal, budgetFor, budgetMonth, budgetYear, goalState, goalValue, plannedOn, reliefLeft, validateGoal, withBudget } from "./src/lib/plannerMoney.js";
import { REPORTS, buildReport, reportFile, reportHtml, reportSheets } from "./src/lib/plannerReport.js";
let n = 0;
const t = (name, fn) => { try { fn(); n++; } catch (e) { console.error("FAIL:", name); throw e; } };
const today = "2027-03-10";
const tx = (o) => ({ id: Math.random(), tx_date: "2027-03-02", direction: "out", merchant: "Kedai", amount: 10, currency: "MYR", category: "makan", business_id: null, needs_check: false, ...o });

t("a typed goal reads the last result, and the line it should be on is straight", () => {
  const g = { ...blankGoal(today), title: "Simpan", target: 60000, results: [{ date: "2027-02-01", value: 8000 }, { date: "2027-01-05", value: 3000 }] };
  assert.equal(goalValue(g, "2027-01-20"), 3000); assert.equal(goalValue(g, today), 8000); assert.equal(goalValue(g, "2027-01-02"), null);
  assert.equal(plannedOn(g, "2027-01-01"), 0); assert.equal(plannedOn(g, "2027-12-31"), 60000);
  const s = goalState(g, today); assert.equal(s.pct, 13); assert.ok(s.ahead < 0); assert.equal(s.left, 52000); assert.ok(!s.done);
  assert.equal(s.points[0].actual, 0); assert.equal(s.points.at(-1).planned, 60000); assert.equal(s.points.at(-1).actual, null); assert.ok(s.points.some((p) => p.today));
  assert.deepEqual([...s.points].sort((a, b) => a.date.localeCompare(b.date)), s.points);
});
t("a goal that goes down (weight, debt) counts the right way", () => {
  const s = goalState({ ...blankGoal(today), title: "Hutang", start_value: 100, target: 0, results: [{ date: "2027-03-01", value: 40 }] }, today);
  assert.equal(s.pct, 60); assert.ok(s.ahead > 0); assert.ok(!s.done);
});
t("a goal added up from Transaksi counts confirmed money only, in its own books and dates", () => {
  const g = { ...blankGoal(today), title: "Jualan", source: "income", book: "wsregulab", target: 1000 };
  const txs = [tx({ direction: "in", amount: 300, business_id: "wsregulab" }), tx({ direction: "in", amount: 900, business_id: "wsregulab", needs_check: true }), tx({ direction: "in", amount: 50 }), tx({ direction: "in", amount: 70, business_id: "wsregulab", tx_date: "2026-12-31" }), tx({ amount: 100, business_id: "wsregulab" })];
  assert.equal(goalValue(g, today, txs), 300); assert.equal(goalValue({ ...g, source: "net" }, today, txs), 200);
});
t("a goal says what it lacks", () => { assert.equal(validateGoal({ ...blankGoal(today) }).length, 2); assert.deepEqual(validateGoal({ ...blankGoal(today), title: "x", target: 5 }), []); });

t("a budget carries on until it is changed, and changing March never moves January", () => {
  let b = withBudget({}, "personal", "2027-01", "makan", "600"); b = withBudget(b, "personal", "2027-03", "makan", 700); b = withBudget(b, "personal", "2027-03", "rumah", 100);
  assert.equal(budgetFor(b, "personal", "2027-02").rows.makan, 600); assert.deepEqual(budgetFor(b, "personal", "2027-05").rows, { makan: 700, rumah: 100 }); assert.deepEqual(budgetFor(b, "personal", "2026-12").rows, {});
  assert.equal(budgetFor(withBudget(b, "personal", "2027-03", "makan", ""), "personal", "2027-03").rows.makan, undefined);
  assert.ok(!BUDGET_CATEGORIES.includes("gaji"));
});
const money = { today, book: "personal", budget: withBudget({}, "personal", "2027-01", "makan", 100),
  txs: [tx({ amount: 60 }), tx({ amount: 55 }), tx({ amount: 500, needs_check: true }), tx({ amount: 999, direction: "transfer" }), tx({ amount: 77, business_id: "valorith" }), tx({ amount: 20, currency: "USD" }), tx({ amount: 2000, direction: "in", category: "gaji" })],
  receipts: [{ status: "done", doc_date: "2027-03-03", total: 60, currency: "MYR", category: "makan" }, { status: "done", doc_date: "2027-03-05", total: 15, currency: "MYR", category: "bekalan" }],
  subs: [{ id: "s", vendor: "Telco", amount: 139, currency: "MYR", cycle: "monthly", next_payment: "2027-03-20", status: "active", category: "telco" }] };
t("spent = confirmed payments and the receipts no payment covers; unchecked, transfers, other books and foreign money stay apart", () => {
  const m = budgetMonth({ month: "2027-03", ...money }), row = (c) => m.rows.find((r) => r.code === c);
  assert.deepEqual([row("makan").spent, row("makan").check, row("makan").over, row("makan").left], [115, 500, true, -15]);
  assert.equal(row("bekalan").spent, 15); assert.equal(row("utiliti").planned, 139);
  assert.deepEqual([m.totals.income, m.totals.spent, m.totals.net, m.totals.foreign], [2000, 130, 1870, 1]);
});
t("a bill already paid by its own payment is spent, not planned; a past month has no planned bills", () => {
  const paid = { ...money, txs: [...money.txs, tx({ amount: 139, category: "utiliti", subscription_id: "s" })] };
  assert.equal(budgetMonth({ month: "2027-03", ...paid }).totals.planned, 0); assert.equal(budgetMonth({ month: "2027-02", ...money }).totals.planned, 0);
  assert.equal(budgetYear({ year: "2027", ...money }).length, 12);
});
t("the reliefs left are the tax page's own figures: typed there beats tagged, capped at the limit", () => {
  const list = reliefLeft({ year: 2027, stored: { reliefs: { sports: 5000 } }, txs: [tx({ amount: 400, relief: "lifestyle" }), tx({ amount: 9, relief: "medical", needs_check: true })] });
  const r = (c) => list.find((x) => x.code === c);
  assert.deepEqual([r("lifestyle").used, r("lifestyle").left, r("sports").left, r("sports").over, r("medical").used], [400, 2100, 0, true, 0]);
  assert.ok(!list.some((x) => ["self", "spouse", "children"].includes(x.code))); assert.equal(list[0].code, "sports");
});

t("every report builds for a month and a year in both languages, adds up, and never lets a name into the page as code", () => {
  const data = { ...money, bookName: "<b>Peribadi</b>", docs: [], stored: {}, plans: [{ id: "p", kind: "plan", title: "<img src=x>", start_date: "2027-03-04" }] };
  for (const kind of Object.keys(REPORTS)) for (const period of ["2027-03", "2027"]) for (const lang of ["bm", "en"]) {
    const r = buildReport({ kind, period, lang, data }), html = reportHtml(r, { lang });
    assert.ok(r.sections.length && !/undefined|NaN|<img|<b>Per/.test(html), `${kind} ${period}`);
    for (const s of reportSheets(r)) assert.ok(s.sheet.length <= 31 && s.data.length >= 2);
    for (const s of r.sections) for (const x of [...s.rows, ...(s.total ? [s.total] : [])]) assert.equal(x.length, s.head.length, `${kind}: a row as wide as its head`);
  }
  const r = buildReport({ kind: "money", period: "2027-03", data }); assert.deepEqual(r.sections[0].total, ["Baki", 1870]); assert.match(r.sections[0].note, /500\.00/);
  assert.match(reportHtml(r), /\(130\.00\)/); assert.match(reportFile(r, "xlsx"), /^Semasa Ringkasan kewangan .*2027\.xlsx$/);
});
console.log(`planner money: ${n} checks passed`);
