// Cukai (web/src/lib/tax.js). The scale is checked against the cumulative figures on LHDN's own rate page (TT 2023 to 2025).
import assert from "node:assert/strict";
import { CLEARANCE, PAPERS, RELIEFS, SOURCES, cp500Dates, deadlines, estimateTax, nextDeadline, taxOn } from "./src/lib/tax.js";
let n = 0;
const t = (name, fn) => { fn(); n += 1; console.log("ok -", name); };

t("YA 2026: the tax at the top of every band is LHDN's cumulative figure", () => {
  for (const [income, tax] of [[5000, 0], [20000, 150], [35000, 600], [50000, 1500], [70000, 3700], [100000, 9400], [400000, 84400], [600000, 136400], [2000000, 528400], [2100000, 558400]]) assert.equal(taxOn(income, 2026), tax, `RM${income}`);
});
t("YA 2027: 18% to RM100,000, 24% to RM150,000, 30% above RM1 million", () => {
  for (const [income, tax] of [[70000, 3700], [100000, 9100], [150000, 21100], [400000, 83600], [600000, 135600], [1000000, 247600], [1100000, 277600]]) assert.equal(taxOn(income, 2027), tax, `RM${income}`);
});
t("nothing, a negative or a bad income pays nothing", () => { for (const v of [0, -5, "", null, "abc"]) assert.equal(taxOn(v, 2026), 0); });
t("a relief stops at its limit, typed beats found, and everyone's own relief follows the year", () => {
  const e = estimateTax({ year: 2026, salary: 60000, typed: { lifestyle: 4000 }, found: { lifestyle: 100, sports: 300 } });
  assert.equal(e.relief, 9000 + 2500 + 300);
  assert.equal(e.reliefs.find((r) => r.code === "lifestyle").over, true);
  assert.equal(estimateTax({ year: 2027, salary: 60000 }).relief, 12000);
});
t("a typed zero is a zero, not the amount found", () => assert.equal(estimateTax({ year: 2026, salary: 60000, typed: { sports: 0 }, found: { sports: 300 } }).relief, 9000));
t("the RM400 rebate is for chargeable income of RM35,000 or less, and never makes a refund", () => {
  const e = estimateTax({ year: 2026, salary: 44000 });
  assert.deepEqual([e.chargeable, e.gross, e.rebate, e.tax], [35000, 600, 400, 200]);
  assert.equal(estimateTax({ year: 2026, salary: 44001 }).rebate, 0);
  assert.equal(estimateTax({ year: 2026, salary: 20000 }).tax, 0);
});
t("zakat comes off the tax and stops at zero; PCB and CP500 can be refunded", () => {
  const e = estimateTax({ year: 2026, salary: 109000, zakat: 400, pcb: 9000, cp500: 1000 });
  assert.deepEqual([e.gross, e.tax, e.paid, e.balance], [9400, 9000, 10000, -1000]);
  assert.equal(estimateTax({ year: 2026, salary: 60000, zakat: 99999 }).tax, 0);
});
t("salary and business are one income: the business pays at the top of the scale, a loss brings the tax down", () => {
  const e = estimateTax({ year: 2026, salary: 109000, business: 10000 });
  assert.equal(e.fromBusiness, 2500);
  assert.equal(estimateTax({ year: 2026, salary: 109000, business: -10000 }).fromBusiness, -1900);
  assert.equal(estimateTax({ year: 2026, business: -500 }).income, 0);
});
t("dates: a person with a business follows Form B, and no 2027 filing date is called official", () => {
  assert.equal(nextDeadline(2026, "2027-04-01").date, "2027-06-30");
  assert.equal(nextDeadline(2026, "2027-04-01", false).date, "2027-04-30");
  assert.equal(nextDeadline(2026, "2028-01-01"), null);
  assert.ok(deadlines(2026).filter((d) => d.date >= "2027").every((d) => d.status === "expected"));
  assert.deepEqual(cp500Dates(2026), ["2026-03-01", "2026-05-01", "2026-07-01", "2026-09-01", "2026-11-01", "2027-01-01"]);
});
t("two different clearance papers, and every source used exists", () => {
  assert.deepEqual(CLEARANCE.map((c) => [c.id, c.who]), [["tcc", "enterprise"], ["spc", "individual"]]);
  for (const id of [...CLEARANCE.flatMap((c) => c.sources), ...deadlines(2026).map((d) => d.source)]) assert.ok(SOURCES[id], id);
  for (const s of Object.values(SOURCES)) { assert.match(s.url, /^https:\/\//); assert.equal(s.official, s.url.includes("hasil.gov.my")); }
  for (const list of [RELIEFS.map((r) => r.code), PAPERS.map((p) => p.id)]) assert.equal(new Set(list).size, list.length);
});
console.log(`${n} tax checks passed`);
