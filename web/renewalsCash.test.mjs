/* The renewals and the cash forecast (Wan, 26 Dec 2026). Made-up rows only.   node web/renewalsCash.test.mjs */
import assert from "node:assert/strict";
import { collect as everything, digestLines, feedTitle } from "./src/lib/planner.js";
import { cashLine, forecast, startBalance, usualSpending } from "./src/lib/cashflow.js";
import { blankRenewal, nextExpiry, remindDays, renewTied, renewalGroups, renewalRow, renewedPatch, validateRenewal } from "./src/lib/renewals.js";

const collect = (o) => everything(o).filter((e) => e.kind !== "tax");      // LHDN's own dates are planner.test.mjs's
let n = 0;
const t = async (name, fn) => { await fn(); n += 1; console.log(`ok - ${name}`); };
const TODAY = "2027-01-10"; // a Sunday
const R = (o = {}) => ({ id: "r", title: "SSM Contoh", kind: "business", expires_on: "2027-01-15", cycle_months: 12, cost: 60, status: "active", ...o });
const SUB = (o = {}) => ({ id: "s", vendor: "Contoh", name: "Bil", status: "active", cycle: "monthly", amount: 100, currency: "MYR", next_payment: "2027-01-20", ...o });
const TX = (o = {}) => ({ tx_date: "2026-12-05", direction: "out", amount: 300, currency: "MYR", category: "makan", needs_check: false, ...o });

await t("a renewal is on the calendar, late once it has passed, and a client's name never reaches the phone", () => {
  const [e] = collect({ from: TODAY, to: "2027-02-10", today: TODAY, renewals: [R()] });
  assert.deepEqual([e.kind, e.date, e.amount, e.state], ["renewal", "2027-01-15", 60, "open"]);
  const [late] = collect({ from: "2026-12-01", to: TODAY, today: TODAY, renewals: [R({ expires_on: "2027-01-05" })] });
  assert.equal(late.state, "late"); assert.match(digestLines({ events: [late], today: TODAY }).join("\n"), /Lewat \(1\)[\s\S]*SSM Contoh/);
  const [c] = collect({ from: TODAY, to: "2027-02-10", today: TODAY, renewals: [R({ client_id: "c", client: "Klien Rahsia", title: "NOT Rahsia" })] });
  assert.equal(feedTitle(c), "Pembaharuan klien"); assert.match(c.who, /Klien Rahsia: NOT Rahsia/); assert.equal(c.amount, null, "a client's cost is not Wan's");
  assert.equal(collect({ from: TODAY, to: "2027-02-10", today: TODAY, renewals: [R({ status: "ended" })] }).length, 0);
});
await t("a renewal tied to a bill due around then is that bill, said and counted once", () => {
  const near = collect({ from: TODAY, to: "2027-02-10", today: TODAY, subs: [SUB({ cycle: "yearly" })], renewals: [R({ subscription_id: "s" })] });
  assert.deepEqual(near.map((e) => e.kind), ["bill"]);
  const paid = collect({ from: TODAY, to: "2027-02-10", today: TODAY, subs: [SUB({ cycle: "yearly", next_payment: "2028-01-20" })], renewals: [R({ subscription_id: "s" })] });
  assert.deepEqual(paid.map((e) => e.kind), ["renewal"], "the bill moved a year on and the renewal did not: it is still shown");
});
await t("the next date counts from the paper, and something that only ends is finished", () => {
  assert.equal(nextExpiry(R(), TODAY), "2028-01-15"); assert.equal(nextExpiry(R({ expires_on: "2024-03-01" }), TODAY), "2027-03-01");
  assert.equal(nextExpiry(R({ expires_on: "2027-01-31", cycle_months: 1 }), "2027-02-28"), "2027-03-31");
  assert.equal(renewedPatch(R({ cycle_months: 0 }), TODAY).status, "ended");
  assert.deepEqual(renewedPatch(R(), TODAY).history, [{ on: TODAY, from: "2027-01-15", to: "2028-01-15" }]);
});
await t("the form, and the groups in the order they need doing", () => {
  assert.equal(validateRenewal(blankRenewal()).length, 2); assert.equal(validateRenewal({ title: "x", expires_on: "2027-01-01", url: "ssm.com.my" }).length, 1);
  assert.deepEqual([remindDays("60, 30,7"), remindDays("7 90 7"), remindDays("")], [[60, 30, 7], [90, 7], [60, 30, 7]]);
  const same = renewalRow({ ...blankRenewal(), title: " a ", expires_on: "2027-01-15", cost: "" }, R());
  assert.ok(!("told" in same)); assert.equal(same.cost, null); assert.deepEqual(renewalRow({ title: "a", expires_on: "2027-02-15" }, R()).told, [], "a new date starts its reminders again");
  assert.deepEqual(renewalGroups([R({ id: 1, expires_on: "2027-06-01" }), R({ id: 2, expires_on: "2027-01-01" }), R({ id: 3 }), R({ id: 4, expires_on: "2027-03-05" })], TODAY).map((g) => [g.key, g.rows[0].id]), [["late", 2], ["d30", 3], ["d60", 4], ["later", 1]]);
});
await t("a bill ticked on Langganan renews what is tied to it, only when it is for that date", async () => {
  const wrote = [];
  const db = { from: () => ({ select: () => ({ eq: () => ({ eq: async () => ({ data: [R({ id: "near" }), R({ id: "far", expires_on: "2027-12-01" })] }) }) }), update: (p) => ({ eq: async (_k, id) => { wrote.push([id, p.expires_on]); return {}; } }) }) };
  await renewTied(db, "x", "s", TODAY);
  assert.deepEqual(wrote, [["near", "2028-01-15"]]);
});
await t("usual spending: whole months, checked payments, no bills, no loans", () => {
  const u = usualSpending([TX(), TX({ tx_date: "2026-11-05", amount: 100 }), TX({ needs_check: true }), TX({ subscription_id: "s" }), TX({ category: "pinjaman", amount: 9000 }), TX({ tx_date: "2027-01-02" }), TX({ tx_date: "2026-08-01" })], TODAY);
  assert.deepEqual(u, { monthly: 200, months: 2 });
});
await t("the typed balance moves on with the payments after it", () => {
  assert.equal(startBalance({}, [], TODAY), null);
  const s = startBalance({ balance: 1000, as_of: "2027-01-08" }, [TX({ tx_date: "2027-01-09", amount: 50 }), TX({ tx_date: "2027-01-09", direction: "in", amount: 500 }), TX({ tx_date: "2027-01-09", direction: "in", amount: 70, needs_check: true }), TX({ tx_date: "2027-01-09", direction: "transfer", amount: 400 }), TX({ tx_date: "2027-01-08", amount: 10 })], TODAY);
  assert.deepEqual([s.now, s.moved, s.age], [1450, 450, 2]);
});
await t("the forecast adds up, day by day", () => {
  const f = forecast({ today: TODAY, days: 90, cash: { balance: 1000, as_of: TODAY, living: 0, salary: 500, salary_day: 31, extras: [{ id: "e", title: "Sewa", amount: 50, direction: "out", date: "2027-01-12", repeat: "monthly" }] }, subs: [SUB({ next_payment: "2027-01-05" })], renewals: [R()] });
  assert.equal(f.days.length, 91);
  assert.equal(f.days[0].balance, 900, "a late bill is still owed, so it is paid today");
  assert.deepEqual(f.items.filter((x) => x.kind === "salary").map((x) => x.date), ["2027-01-31", "2027-02-28", "2027-03-31"]);
  const sum = f.items.reduce((s, x) => s + x.amount, 0);
  assert.equal(f.at[90], 1000 + sum); assert.equal(f.totals.in, 1500); assert.equal(f.low.balance, Math.min(...f.days.map((d) => d.balance)));
});
await t("money that may not come is listed, never counted", () => {
  const inv = (o) => ({ id: o.number, kind: "invoice", status: "issued", total: 1000, currency: "MYR", due_date: "2027-01-20", client: {}, payment: {}, ...o });
  const f = forecast({ today: TODAY, cash: { balance: 0, as_of: TODAY, living: 0 }, docs: [inv({ number: "A" }), inv({ number: "B", due_date: "2027-01-01" }), inv({ number: "C", payment: { on_completion: true, parts: [{ amount: 400 }] } }), inv({ number: "D", kind: "quotation" })], subs: [SUB({ id: "f", currency: "USD", amount_myr: null })], renewals: [R({ client_id: "c", title: "Klien" })] });
  assert.ok(!f.left.some((x) => x.kind === "renewal"), "a client pays for their own");
  assert.equal(f.at[90], 1000, "only the invoice with a date still ahead");
  assert.deepEqual(f.left.filter((x) => x.kind === "invoice").map((x) => [x.why, x.amount]), [["late", 1000], ["completion", 600]]);
  assert.ok(f.left.some((x) => x.why === "price"));
});
await t("one missed bill is owed once, and an automatic charge that went quiet is asked about", () => {
  const cash = { balance: 0, as_of: TODAY, living: 0 };
  assert.equal(forecast({ today: TODAY, days: 5, cash, subs: [SUB({ next_payment: "2026-10-20" })] }).at[30], -100, "not three months of arrears");
  const f = forecast({ today: TODAY, days: 60, cash, subs: [SUB({ id: "q", auto_pay: true, next_payment: "2026-10-20" }), SUB({ id: "z", amount: 0 })] });
  assert.equal(f.items.length, 0); assert.deepEqual(f.left.map((x) => x.why), ["quiet", "price"], "each named once");
});
await t("the report warns on a Monday, or when it is a week away, and never without a typed balance", () => {
  const cash = { balance: 500, as_of: TODAY, living: 0, floor: 450 }, far = [SUB({ next_payment: "2027-01-28" })], near = [SUB({ next_payment: "2027-01-14" })];
  assert.equal(cashLine({ today: TODAY, cash, subs: far }), ""); assert.match(cashLine({ today: "2027-01-11", cash: { ...cash, as_of: "2027-01-11" }, subs: far }), /RM400.*RM450.*28\/01/);
  assert.match(cashLine({ today: TODAY, cash, subs: near, lang: "en" }), /under your RM450 from 14\/01/);
  assert.equal(cashLine({ today: TODAY, cash: { floor: 450 }, subs: near }), "");
});
console.log(`${n} renewals and cash checks passed`);
