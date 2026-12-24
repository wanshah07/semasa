import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { build } from "esbuild";

// compliance.js imports the rules as plain JSON, which Vite reads and Node does not: bundled in memory by Vite's own esbuild
const out = await build({ entryPoints: [new URL("./src/lib/postReview.js", import.meta.url).pathname], bundle: true, write: false, format: "esm", logLevel: "error" });
const { approvalPatch, approveBy, checkList, dayQueue, liveSlots, restorePosition, reviewPost, reviewQueue } = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);

const t = (bm, en, v) => String(bm).replace(/\{(\w+)\}/g, (m, k) => (v && k in v ? String(v[k]) : m));
let n = 0;
const it = (name, f) => { f(); n++; };
const myt = (s) => Date.parse(`${s}:00+08:00`);
const NOW = myt("2026-12-23T23:00");
const hhmm = (ms) => new Date(ms + 8 * 3600_000).toISOString().slice(0, 16).replace("T", " ");
const brand = { regulab: { slots: ["08:00", "13:00", "21:00"] } };
const post = (o = {}) => ({ id: "p1", stream: "regulab", status: "draft", date: "2026-12-24", slot: "08:00", hook: "Satu", text: { bm: { facebook: "x" } }, decisions: [], ...o });
const review = (o = {}) => { const p = o.post || post(); return reviewPost({ post: p, date: p.date, slot: p.slot, posts: [], flags: [], dups: [], brand, t, now: NOW, ...o }); };

it("a post must be approved before the last publisher run at or before its slot", () => {
  assert.equal(hhmm(approveBy("2026-12-24", "08:00", NOW)), "2026-12-24 06:20");
  assert.equal(hhmm(approveBy("2026-12-24", "13:00", NOW)), "2026-12-24 11:20");
  assert.equal(hhmm(approveBy("2026-12-24", "21:00", NOW)), "2026-12-24 19:20");
  assert.equal(hhmm(approveBy("2026-12-24", "06:20", NOW)), "2026-12-24 06:20", "a slot on the run itself");
  assert.equal(hhmm(approveBy("2026-12-25", "06:00", NOW)), "2026-12-24 19:20", "before the first run of the day: the evening before");
});
it("after that run, only a run inside the 45 minutes of grace still counts", () => {
  assert.equal(hhmm(approveBy("2026-12-24", "11:00", myt("2026-12-24T10:00"))), "2026-12-24 11:20", "sent 20 minutes late");
  assert.equal(approveBy("2026-12-24", "08:00", myt("2026-12-24T07:00")), null, "the next run is 11:20, too late for 08:00");
  assert.equal(approveBy("", "08:00", NOW), null); assert.equal(approveBy("2026-12-24", "", NOW), null); assert.equal(approveBy("2026-12-24", "xx", NOW), null);
});
it("the queue: nearest run first, then the missed, then the ones with no slot; every draft is in it once", () => {
  const ps = [post({ id: "z", date: null, slot: null }), post({ id: "e", slot: "21:00" }), post({ id: "old", date: "2026-12-20" }), post({ id: "a" }),
    post({ id: "m2", slot: "13:00" }), post({ id: "m1", slot: "11:45" }), post({ id: "next", date: "2026-12-25" })];
  const q = reviewQueue(ps, NOW);
  assert.deepEqual(q.map((g) => g.posts.map((p) => p.id)), [["a"], ["m1", "m2"], ["e"], ["next"], ["old"], ["z"]]);
  assert.deepEqual(q.slice(-2).map((g) => g.key), ["missed", "none"]);
  assert.deepEqual(reviewQueue([], NOW), []);
});
it("nothing in the way: Approve is open and stays on its slot", () => {
  const r = review();
  assert.equal(r.blocking, 0); assert.deepEqual(r.shown, []); assert.equal(r.willGo.moved, false);
});
it("a rule, the same words and artwork still being drawn each block; an Unsplash search does not", () => {
  const hard = [{ hard: true, where: "Caption", msg: "m" }];
  assert.equal(review({ flags: hard }).blocking, 1);
  assert.equal(review({ dups: [post({ id: "p2" })] }).blocking, 1);
  const rows = [{ id: "m", post_id: "p1", status: "processing" }, { id: "s", post_id: "p1", status: "pending", search: true }, { id: "o", post_id: "p9", status: "pending" }];
  const r = review({ mediaRows: rows, isSearch: (m) => m.search });
  assert.equal(r.blocking, 1); assert.equal(r.drawing.length, 1);
  assert.equal(review({ flags: hard, dups: [post({ id: "p2" })], mediaRows: rows, isSearch: (m) => m.search }).blocking, 3);
});
it("a deleted or failed picture and a held slot are notes, never blocks", () => {
  const r = review({ mediaIds: ["a", "b", "c"], state: { checked: true, rows: [{ id: "a", status: "done", generated_media_url: "u" }, { id: "b", status: "error" }] },
    posts: [post({ id: "p2", status: "approved" })] });
  assert.equal(r.blocking, 0); assert.deepEqual(r.gone, ["c"]); assert.equal(r.failedPics.length, 1); assert.equal(r.clash.length, 1);
  assert.equal(r.willGo.moved, true); assert.match(r.shown.map((f) => f.msg).join(" "), /slot kosong seterusnya/);
  assert.deepEqual(review({ mediaIds: ["c"] }).gone, [], "before the database has answered nothing is called deleted");
});
it("approve with risk is offered only when the fact checker is the one thing in the way", () => {
  const risk = [{ hard: true, risk: true, fact: "Had 3%", where: "Fact check", msg: "m" }];
  assert.deepEqual(review({ flags: risk }).riskFacts, ["Had 3%"]);
  assert.deepEqual(review({ flags: risk, dups: [post({ id: "p2" })] }).riskFacts, []);
  assert.deepEqual(review({ flags: [...risk, { hard: true, where: "Caption", msg: "m" }] }).riskFacts, []);
});
it("what Approve writes: the status, the position and the record; a move says why", () => {
  const p = post();
  const stay = approvalPatch({ post: p, pos: { date: p.date, slot: p.slot, moved: false }, content: { flags: [] }, current: p, reg: {}, now: NOW });
  assert.equal(stay.status, "approved"); assert.equal(stay.slot, "08:00"); assert.equal(stay.decisions.at(-1).action, "approved"); assert.ok(!("fact_check" in stay));
  const moved = approvalPatch({ post: p, pos: { date: "2026-12-25", slot: "13:00", moved: true, why: "taken", from: { date: p.date, slot: p.slot } }, content: {}, current: p, reg: {}, now: NOW });
  assert.match(moved.decisions.at(-1).note, /moved from 2026-12-24 08:00 to 2026-12-25 13:00: its slot was held/);
  assert.equal(approvalPatch({ post: p, pos: null, content: {}, current: p, reg: {} }), null);
  const { decisions, ...before021 } = p; assert.ok(decisions);
  assert.ok(!("decisions" in approvalPatch({ post: before021, pos: { date: "d", slot: "s" }, content: {}, current: p, reg: {} })));
});
it("the check list never ticks what was not checked", () => {
  const by = (o) => Object.fromEntries(checkList({ post: post(o.post), review: review({ ...o, post: post(o.post) }), flags: o.flags || [], dups: o.dups || [], pages: o.pages ?? 0, checked: o.checked, date: "24 Dis", slot: "08:00", t }).map((c) => [c.key, c.state]));
  assert.deepEqual(by({}), { rules: "ok", facts: "note", source: "note", pictures: "note", slot: "ok" });
  assert.deepEqual(by({ post: { citation: "NPRA", fact_check: { key: "k", read: "page", checked: 4 } }, pages: 8 }), { rules: "ok", facts: "ok", source: "ok", pictures: "ok", slot: "ok" });
  assert.equal(by({ post: { fact_check: { key: "k", read: "none" } } }).facts, "note");
  assert.equal(by({ pages: 8, checked: false }).pictures, "note");
  assert.equal(by({ flags: [{ hard: true, risk: true, fact: "x" }] }).facts, "stop");
  assert.equal(by({ flags: [{ hard: true, risk: true, fact: "x" }] }).rules, "ok");
  assert.equal(by({ dups: [post({ id: "p2" })] }).dup, "stop");
});
it("the live slots are read for this stream from today, rejected ones left out", () => {
  const calls = []; const q = new Proxy({}, { get: (_, k) => (...a) => { calls.push([k, ...a]); return q; } });
  liveSlots(q, "posts", post({ stream: undefined }), myt("2026-12-24T00:30"));
  assert.deepEqual(calls, [["from", "posts"], ["select", "id,stream,status,date,slot"], ["eq", "stream", "regulab"], ["neq", "status", "rejected"], ["gte", "date", "2026-12-24"]]);
});
it("the desk and the editor read the same rules, and the desk's Approve is pinned to the post on screen", () => {
  const read = (f) => readFileSync(new URL(f, import.meta.url), "utf8");
  const desk = read("./src/components/ReviewDesk.jsx"), ed = read("./src/components/PostEditor.jsx"), tab = read("./src/pages/PostsTab.jsx");
  for (const f of [desk, ed]) { assert.match(f, /reviewPost\(\{ post/); assert.match(f, /approvalPatch\(\{ post, pos/); assert.ok(!/status: "approved"/.test(f), "one place writes the approval"); }
  assert.match(desk, /\.eq\("status", "draft"\)\.eq\("updated_at", post\.updated_at\)/);
  assert.match(desk, /state\.checked && !review\.blocking && !busy && !revising/);
  assert.match(tab, /useView\("post\.draft", "desk"\)/);
  assert.match(tab, /<ReviewDesk key=\{status\} status=\{status\} drafts=\{shown\} posts=\{posts\.rows\}/);
  // the decision bar sticks over the checks when they are longer than the screen: with no background, Approve prints on the red words
  const bar = desk.match(/<div className=\{`([^`]*)`\}\s+style=\{\{ bottom: "var\(--tabbar-h, 0px\)" \}\} data-desk-actions>/);
  assert.ok(bar, "the decision bar was not found");
  assert.match(bar[1], /\bsticky\b/);
  assert.match(bar[1], /\bxl:bg-surface\b/);
  assert.doesNotMatch(bar[1], /bg-transparent/);
  for (const f of [desk, read("./src/lib/postReview.js")]) assert.ok(!f.includes("\u2014"));
});
it("the other tabs queue by day: what goes out next first, what went out last first, no slot at the end", () => {
  const rows = [post({ id: "b", date: "2026-12-25", slot: "13:00" }), post({ id: "a", date: "2026-12-25", slot: "08:00" }), post({ id: "c", date: "2026-12-24", slot: "21:00" }), post({ id: "n", date: null, slot: null })];
  const ids = (st) => dayQueue(rows, st).map((g) => [g.key, g.posts.map((p) => p.id).join("")]);
  for (const st of ["approved", "scheduled"]) assert.deepEqual(ids(st), [["2026-12-24", "c"], ["2026-12-25", "ab"], ["none", "n"]]);
  for (const st of ["posted", "archived", "rejected"]) assert.deepEqual(ids(st), [["2026-12-25", "ba"], ["2026-12-24", "c"], ["none", "n"]]);
});
it("a rejected post goes back to its own slot while it is free and ahead, else to the next free one", () => {
  const r = post({ status: "rejected", date: "2026-12-25", slot: "13:00" });
  assert.deepEqual(restorePosition({ post: r, posts: [], brand, now: NOW }), { date: "2026-12-25", slot: "13:00", moved: false });
  const taken = restorePosition({ post: r, posts: [post({ id: "x", status: "approved", date: "2026-12-25", slot: "13:00" })], brand, now: NOW });
  assert.ok(taken.moved); assert.notDeepEqual([taken.date, taken.slot], ["2026-12-25", "13:00"]);
  const gone = restorePosition({ post: { ...r, date: "2026-12-20" }, posts: [], brand, now: NOW });
  assert.ok(gone.moved && gone.date >= "2026-12-24", "never in the past");
});
it("the checks of an approved post speak of its slot, not of a move that has not happened; a rejected one has none", () => {
  const slotOf = (status) => { const p = post({ status }); return checkList({ post: p, review: review({ post: p }), flags: [], dups: [], pages: 1, date: "24 Dis", slot: "08:00", t }).find((c) => c.key === "slot"); };
  assert.equal(slotOf("approved").state, "ok");
  assert.equal(slotOf("rejected"), undefined);
});
it("every tab opens on the desk, the week is above them, and only a draft can be approved there", () => {
  const read = (f) => readFileSync(new URL(f, import.meta.url), "utf8");
  const desk = read("./src/components/ReviewDesk.jsx"), tab = read("./src/pages/PostsTab.jsx");
  assert.match(tab, /const desk = status !== "slotcheck" && view === "desk"/);
  assert.ok(tab.indexOf("<ScheduleView") > 0 && tab.indexOf("<ScheduleView") < tab.indexOf("<ReviewDesk"), "the week is drawn first");
  assert.doesNotMatch(tab, /\["schedule", t\(/);
  assert.match(desk, /const can = isDraft && state\.checked/);
  assert.match(desk, /\.eq\("status", from\)\.eq\("updated_at", post\.updated_at\)/);
  assert.match(desk, /if \(status === "approved" && !held\)/, "a post the scheduler holds is only opened");
});
console.log(`post review: ${n} checks passed`);
