// Perancang: the calendar every reader shares (supabase/functions/semasa-calendar/planner.js) and the page's own helpers. Made-up data only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CYCLES, markPaid, monthlyEquivalent, nextDate } from "./src/lib/subscriptions.js";
import { DEFAULT_FEED, KINDS, addDays, addMonths, blankPlan, collect, digestLines, feedUrl, monthBars, monthGrid, movedPlan, newToken, occurrences, onDay, planRow, ticked, toIcs, undated, validatePlan, webcal } from "./src/lib/planner.js";
let n = 0;
const t = (name, fn) => { try { fn(); n++; } catch (e) { console.error("FAIL:", name); throw e; } };
const today = "2027-01-10", win = { from: "2026-12-01", to: "2027-03-31", today };
const ids = (list) => list.map((e) => e.id);

t("dates step like Langganan does, and a bill on the 31st goes back to the 31st", () => {
  for (const [d, c] of [["2027-01-31", "monthly"], ["2028-02-29", "yearly"], ["2027-01-31", "weekly"]]) assert.equal(occurrences(d, c, d, "2030-01-01")[1], nextDate(d, c));
  assert.deepEqual(occurrences("2027-01-31", "monthly", "2027-01-01", "2027-04-30"), ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]);
  assert.equal(addMonths("2027-01-31", 1), "2027-02-28"); assert.equal(addDays("2027-02-28", 1), "2027-03-01");
});
t("a plan covers its days, repeats, and a tick is for one day only", () => {
  const list = collect({ ...win, plans: [{ id: "a", kind: "plan", title: "Audit", start_date: "2026-12-28", end_date: "2027-01-03" }, { id: "b", kind: "task", title: "Laporan", start_date: "2027-01-04", repeat: "weekly", done_on: ["2027-01-04"] }] });
  assert.equal(onDay(list, "2027-01-02").length, 1);
  const b = list.filter((e) => e.ref === "b");
  assert.equal(b[0].state, "done"); assert.equal(b[1].date, "2027-01-11"); assert.equal(b[1].state, "open");
  assert.equal(collect({ ...win, from: "2027-01-02", plans: [{ id: "a", kind: "plan", title: "x", start_date: "2026-12-28", end_date: "2027-01-03" }] }).filter((e) => e.kind === "plan").length, 1, "a run begun before the window still shows");
});
t("a task past its day is late, a plan is not", () => {
  const list = collect({ ...win, plans: [{ id: "a", kind: "task", title: "x", start_date: "2027-01-05" }, { id: "b", kind: "plan", title: "y", start_date: "2027-01-05" }] });
  assert.deepEqual(list.filter((e) => e.own).map((e) => e.state).sort(), ["late", "open"]);
});
t("a bill shows what is owed now, then its later dates; paused, ended and one-off ones do not repeat", () => {
  const sub = { id: "s", vendor: "Telco", name: "Fiber", amount: 139, currency: "MYR", cycle: "monthly", next_payment: "2027-01-08", status: "active", category: "telco" };
  const list = collect({ ...win, subs: [sub, { ...sub, id: "p", status: "paused" }, { ...sub, id: "o", cycle: "one_time", next_payment: "2027-01-20" }, { ...sub, id: "u", currency: "USD", next_payment: "2027-01-12" }, { ...sub, id: "k", auto_pay: true }] }).filter((e) => e.kind === "bill");
  const mine = list.filter((e) => e.ref === "s");
  assert.deepEqual(mine.map((e) => [e.date, e.state, e.later]), [["2027-01-08", "late", false], ["2027-02-08", "open", true], ["2027-03-08", "open", true]]);
  assert.equal(list.filter((e) => e.ref === "p").length, 0); assert.equal(list.filter((e) => e.ref === "o").length, 1);
  assert.equal(list.find((e) => e.ref === "u").amount, null, "a foreign bill is never converted by guess");
  assert.equal(list.find((e) => e.ref === "k").state, "open", "a card pays it by itself: not late work");
});
t("an open invoice is due for what is still unpaid; a paid one and an expired quotation are gone", () => {
  const inv = { id: "i", kind: "invoice", status: "sent", number: "INV-1", due_date: "2027-01-05", total: 1000, client: { name: "Klien Contoh" }, payment: { parts: [{ amount: 400 }] } };
  const list = collect({ ...win, docs: [inv, { ...inv, id: "p", status: "paid" }, { ...inv, id: "q", kind: "quotation" }, { ...inv, id: "d", status: "draft" }] }).filter((e) => e.kind === "invoice");
  assert.deepEqual(ids(list), ["doc-i"]); assert.equal(list[0].amount, 600); assert.equal(list[0].state, "late");
  const rest = collect({ ...win, docs: [{ ...inv, payment: { on_completion: true, parts: [{ amount: 400 }] } }] });
  assert.ok(!rest.some((e) => e.kind === "invoice"), "a balance due when the job is done has no date to be late on (first real report, 26 Dec 2026)");
});
t("LHDN: Form B's dates, never Form BE's; CP500 only once a payment was typed; expected dates say so", () => {
  const list = collect({ today, from: "2027-01-01", to: "2027-12-31" }).filter((e) => e.kind === "tax");
  assert.ok(list.some((e) => e.date === "2027-06-30")); assert.ok(!list.some((e) => e.date === "2027-04-30"));
  assert.ok(list.find((e) => e.date === "2027-06-30").expected); assert.ok(!list.find((e) => e.date === "2027-12-31").expected);
  assert.ok(collect({ today, from: "2027-01-01", to: "2027-12-31", taxYears: [{ year: 2027, data: { cp500: 500 } }] }).some((e) => e.date === "2027-05-01"));
  assert.equal(new Set(ids(list)).size, list.length);
});
t("a rejected post is not on the calendar, a posted one is done", () => {
  const list = collect({ ...win, posts: [{ id: "1", date: today, slot: "16:00", status: "rejected", hook: "a" }, { id: "2", date: today, slot: "16:00", status: "posted", hook: "b", stream: "linkedin" }] }).filter((e) => e.kind === "post");
  assert.deepEqual(list.map((e) => [e.state, e.tab]), [["done", "li-post"]]);
});

const rows = collect({ ...win, plans: [{ id: "a", kind: "plan", title: "Mesyuarat, bilik 2; pagi", start_date: "2027-01-12", at_time: "09:30" }, { id: "b", kind: "plan", title: "Rahsia besar", start_date: "2027-01-13", end_date: "2027-01-14", is_private: true }, { id: "c", kind: "task", title: "Siap", start_date: today, done_on: [today] }],
  subs: [{ id: "s", vendor: "Telco", name: "Akaun peribadi", amount: 987.65, currency: "MYR", cycle: "monthly", next_payment: "2027-01-15", status: "active" }],
  docs: [{ id: "i", kind: "invoice", status: "sent", number: "INV-7", due_date: "2027-01-20", total: 4321, client: { name: "Klien Rahsia" } }], projects: [{ id: "p", name: "Projek Rahsia", status: "active", end_date: "2027-02-01" }],
  contacts: [{ id: "c", name: "Orang Rahsia", next_action: "telefon", next_action_at: "2027-01-21" }], posts: [{ id: "z", date: "2027-01-16", slot: "16:00", status: "approved", hook: "Hook" }, { id: "y", date: "2027-01-16", slot: "19:00", status: "draft", hook: "Belum lulus" }] });
t("the phone never sees an amount, a client, a project or a private title", () => {
  const ics = toIcs(rows, { kinds: Object.keys(KINDS), now: new Date("2027-01-10T00:00:00Z") });
  assert.ok(!/987|4321|Rahsia|telefon|Akaun peribadi|Belum lulus/.test(ics.replace(/\r\n /g, ""))); assert.match(ics, /SUMMARY:Sibuk/); assert.match(ics, /INV-7/);
});
t("the calendar file is what a phone reads: CRLF, short lines, escaped text, Malaysia's hour in UTC, the last day not counted twice", () => {
  const ics = toIcs(rows, { now: new Date("2027-01-10T00:00:00Z") });
  assert.ok(ics.startsWith("BEGIN:VCALENDAR\r\n") && ics.endsWith("END:VCALENDAR\r\n")); assert.ok(!/[^\r]\n/.test(ics));
  assert.ok(ics.split("\r\n").every((l) => Buffer.byteLength(l) <= 75));
  assert.match(ics, /SUMMARY:Mesyuarat\\, bilik 2\\; pagi/); assert.match(ics, /DTSTART:20270112T013000Z\r\nDTEND:20270112T023000Z/);
  assert.match(ics, /DTSTART;VALUE=DATE:20270113\r\nDTEND;VALUE=DATE:20270115/);
  assert.ok(!DEFAULT_FEED.includes("post") && !/Post: /.test(ics), "posts are off until asked for"); assert.ok(!/Siap/.test(ics), "a finished task is gone");
  assert.equal((ics.match(/BEGIN:VEVENT/g) || []).length, (ics.match(/END:VEVENT/g) || []).length);
  const uid = [...ics.matchAll(/UID:(.*)/g)].map((m) => m[1]); assert.equal(new Set(uid).size, uid.length);
});
t("the morning report: late first, then today, then the week; no posts; nothing to say says nothing", () => {
  const list = collect({ ...win, plans: [{ id: "l", kind: "task", title: "Lama", start_date: "2027-01-02" }, { id: "h", kind: "plan", title: "Hari ini", start_date: today }], subs: [{ id: "s", vendor: "Telco", amount: 139, currency: "MYR", cycle: "monthly", next_payment: "2027-01-15", status: "active" }], posts: [{ id: "z", date: today, slot: "16:00", status: "approved", hook: "Hook" }] });
  const out = digestLines({ events: list, tasks: [{}], today }).join("\n");
  assert.ok(out.indexOf("Lewat (1)") < out.indexOf("Hari ini:") && out.indexOf("Hari ini:") < out.indexOf("7 hari")); assert.match(out, /15\/01 Bayar Telco · RM139\.00/); assert.ok(!/Hook/.test(out));
  assert.deepEqual(digestLines({ events: [], today }), []);
});

t("the month grid starts on Monday and holds the whole month", () => {
  const w = monthGrid("2027-02"); assert.equal(w[0][0].date, "2027-02-01"); assert.equal(w.length, 4);
  const j = monthGrid("2027-01"); assert.equal(j[0][0].date, "2026-12-28"); assert.equal(j.flat().filter((d) => d.inMonth).length, 31);
});
t("overlapping plans get their own lines, and a plan is cut at the month's edge", () => {
  const ev = (id, date, end) => ({ id, kind: "plan", date, end });
  const { bars, lines } = monthBars([ev("a", "2027-01-20", "2027-02-10"), ev("b", "2027-02-05", "2027-02-08"), ev("c", "2027-02-12", "")], "2027-02");
  assert.equal(lines, 2); assert.deepEqual(bars.map((b) => [b.e.id, b.from, b.to, b.line]), [["a", 1, 10, 0], ["b", 5, 8, 1], ["c", 12, 12, 0]]);
});
t("the form: what is missing is named, a moved plan keeps its length, a tick can be taken back", () => {
  assert.equal(validatePlan(blankPlan()).length, 2); assert.deepEqual(validatePlan(blankPlan("", { kind: "task", title: "x" })), []);
  assert.equal(validatePlan(blankPlan("2027-01-05", { title: "x", end_date: "2027-01-01" })).length, 1);
  assert.deepEqual(movedPlan({ start_date: "2027-01-05", end_date: "2027-01-08" }, "2027-01-30"), { start_date: "2027-01-30", end_date: "2027-02-02" });
  assert.equal(planRow(blankPlan("2027-01-05", { title: " x ", end_date: "2027-01-05" })).end_date, null);
  assert.equal(validatePlan(blankPlan("2027-01-05", { kind: "task", title: "x", remind: true })).length, 1, "a reminder needs an hour");
  const r = planRow(blankPlan("2027-01-05", { kind: "task", title: "x", remind: true, at_time: "09:00" }));
  assert.deepEqual([r.remind, r.reminded_on], [true, null]);
  assert.equal(planRow({ ...r, kind: "plan" }).remind, false); assert.equal("remind" in planRow({ kind: "task", title: "x" }), false);
  const p = { start_date: "2027-01-05", done_on: [] }; assert.deepEqual(ticked(p, "2027-01-05", today), ["2027-01-05"]); assert.deepEqual(ticked({ ...p, done_on: ["2027-01-05"] }, "2027-01-05", today), []);
  assert.deepEqual(ticked({ start_date: null, done_on: [] }, "", today), [today]); assert.equal(undated([{ kind: "task", done_on: [] }, { kind: "task", done_on: [today] }]).length, 1);
});
t("the link: 192 random bits, and the function takes exactly that shape", () => {
  const a = newToken((k) => new Uint8Array(k).fill(171)); assert.match(a, /^[a-f0-9]{48}$/);
  const url = feedUrl("https://x.supabase.co/", a); assert.equal(url, `https://x.supabase.co/functions/v1/semasa-calendar/${a}.ics`); assert.ok(webcal(url).startsWith("webcal://"));
  const fn = readFileSync(new URL("../supabase/functions/semasa-calendar/index.ts", import.meta.url), "utf8");
  assert.ok(new RegExp(/\/\\\/\(\[a-f0-9\]\{48\}\)/).test(fn)); assert.ok(!/console\.(log|error)\([^)]*(token|feed|req\.url)/.test(fn), "the token is never logged");
  const wf = readFileSync(new URL("../.github/workflows/functions.yml", import.meta.url), "utf8"); assert.match(wf, /semasa-calendar\) extra="--no-verify-jwt"/);
});
{ // a bill every three months: the same dates on Langganan, in the calendar and in backend/semasa/bills.py
  assert.ok(CYCLES.includes("quarterly")); assert.equal(monthlyEquivalent(150, "quarterly"), 50);
  assert.deepEqual(occurrences("2026-11-30", "quarterly", "2026-11-01", "2027-06-30"), ["2026-11-30", "2027-02-28", "2027-05-30"]);
  assert.equal(markPaid({ cycle: "quarterly", next_payment: "2026-11-30" }, "2026-12-02").next_payment, "2027-02-28");
  for (const c of CYCLES.filter((x) => x !== "one_time")) assert.equal(occurrences("2026-01-05", c, "2026-01-06", "2027-12-31")[0], nextDate("2026-01-05", c), c);
}
console.log(`planner: ${n} checks passed`);
