/* The top of Papan and the week schedule (Wan, 24 Dec 2026: "build both A"). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { build } from "esbuild";

const out = await build({ entryPoints: [new URL("./src/lib/today.js", import.meta.url).pathname], bundle: true, write: false, format: "esm", logLevel: "error" });
const { approvalLine, attention, dueFirst, headline, leftWords, standing, todayRows } = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
const read = (f) => readFileSync(new URL(`./src/${f}`, import.meta.url), "utf8");
const t = (bm, en, v) => String(bm).replace(/\{(\w+)\}/g, (m, k) => (v && k in v ? String(v[k]) : m));
let n = 0;
const it = (name, f) => { f(); n++; };
const at = (s) => Date.parse(`${s}:00+08:00`);
const NOW = at("2026-12-24T11:32");
const brand = { regulab: { slots: ["08:00", "13:00", "21:00"] }, linkedin: { slots: ["06:00", "19:00"] } };
const caption = (s) => ({ facebook: s, instagram: s, threads: s });
const post = (o = {}) => ({ id: "p1", stream: "regulab", status: "draft", date: "2026-12-24", slot: "21:00", hook: "Satu", lang: "bm", domain: "makanan", text: { bm: caption("Satu ayat contoh.") }, media_ids: [], ...o });

it("the nearest run is shown whole, later runs only until the list is long enough, and nothing goes uncounted", () => {
  const six = Array.from({ length: 6 }, (_, i) => post({ id: `a${i}` }));
  const later = [post({ id: "b", date: "2026-12-25", slot: "08:00" }), post({ id: "c", date: "2026-12-25", slot: "13:00" })];
  const r = dueFirst([...later, ...six], NOW);
  assert.deepEqual(r.groups.map((g) => g.posts.length), [6], "six posts wait for 19:20: none of them may be hidden"); assert.equal(r.more, 2);
  const few = dueFirst([post(), ...later, post({ id: "d", date: "2026-12-26" }), post({ id: "e", date: "2026-12-27" })], NOW);
  assert.equal(few.shown, 4); assert.equal(few.more, 1);
  assert.deepEqual(few.groups.map((g) => g.posts[0].id), ["p1", "b", "c", "d"]);
});
it("a draft whose run has gone, or with no slot, is counted and never listed as due", () => {
  const r = dueFirst([post({ id: "old", date: "2026-12-20" }), post({ id: "none", date: null, slot: null })], NOW);
  assert.deepEqual(r.groups, []); assert.equal(r.more, 2); assert.equal(r.missed, 1);
  assert.deepEqual(dueFirst([], NOW), { groups: [], shown: 0, more: 0, missed: 0 });
});
it("the line under a draft: what blocks it first, then what was not checked, then all passed", () => {
  const line = (p, o = {}) => approvalLine({ post: p, posts: [p, ...(o.others || [])], byId: o.byId || {}, mediaRows: o.mediaRows || [], brand, t, now: NOW });
  const words = "Label makanan import perlu nama dan alamat pengimport pada bungkusannya.";
  const same = { text: { bm: caption(words) } };
  const dup = line(post(same), { others: [post({ id: "p2", status: "approved", date: "2026-12-26", ...same })] });
  assert.equal(dup.state, "stop"); assert.match(dup.text, /^\d+ perkara menyekat$/);
  assert.equal(line(post({ media_ids: ["m"] }), { byId: { m: { id: "m", status: "done", generated_media_url: "u" } }, mediaRows: [{ id: "x", post_id: "p1", status: "processing" }] }).state, "stop", "artwork still being drawn");
  const unread = line(post({ citation: "Peraturan Makanan 1985" }));
  assert.equal(unread.state, "note"); assert.match(unread.text, /Semakan fakta/);
});
it("a picture the page has not loaded is not called missing", () => {
  const p = post({ media_ids: ["m"], citation: "Contoh", fact_check: { key: "k", read: "page", checked: 3 } });
  assert.doesNotMatch(approvalLine({ post: p, posts: [p], byId: {}, brand, t, now: NOW }).text, /Gambar/);
});
it("a refused channel and a missed slot are said, whatever the status says", () => {
  const failed = post({ status: "scheduled", date: "2026-12-23", slot: "19:00", published: { facebook: { status: "error", route: "zernio", dueAt: "2026-12-23T11:00:00.000Z" }, instagram: { status: "sent" } } });
  assert.equal(standing(failed, NOW), "failed");
  assert.equal(standing({ ...failed, date: "2026-12-25" }, NOW), "scheduled", "moved since: its failed channel goes again");
  assert.equal(standing(post({ date: "2026-12-23" }), NOW), "missed"); assert.equal(standing(post(), NOW), "draft");
  assert.equal(standing(post({ slot: "13:00" }), NOW), "missed", "11:32: the 11:20 run has gone, so nothing can send a 13:00 draft on time");
  assert.equal(standing(post({ slot: "13:00", status: "scheduled" }), NOW), "scheduled");
  assert.equal(standing(post({ status: "posted", date: "2026-12-23" }), NOW), "posted");
});
it("today: both streams in time order; an empty slot still to come is shown, one gone by is not", () => {
  const rows = todayRows({ posts: [post(), post({ id: "x", status: "posted", slot: "09:30" })], brand, now: NOW });
  assert.deepEqual(rows.map((r) => `${r.slot} ${r.stream} ${r.state}`), ["09:30 regulab posted", "13:00 regulab empty", "19:00 linkedin empty", "21:00 regulab draft"]);
});
it("needs a look: nothing when nothing is wrong, and each trouble once with its number", () => {
  const full = ["2026-12-24", "2026-12-25", "2026-12-26"].flatMap((date) => [...brand.regulab.slots.map((slot) => ({ stream: "regulab", date, slot })), ...brand.linkedin.slots.map((slot) => ({ stream: "linkedin", date, slot }))])
    .filter((s) => at(`${s.date}T${s.slot}`) > NOW).map((s, i) => post({ ...s, id: `f${i}`, status: "scheduled" }));
  const lights = { at: new Date(NOW).toISOString(), lights: { threads: { light: "red", why: "x" }, reddit: { light: "orange" } } };
  assert.deepEqual(attention({ posts: full, brand, now: NOW }), []);
  const bad = attention({ posts: [...full.slice(1), post({ id: "late", date: "2026-12-22" }),
    post({ id: "err", status: "scheduled", date: "2026-12-23", slot: "19:00", published: { threads: { status: "error", route: "zernio", dueAt: "2026-12-23T11:00:00Z" } } }),
    post({ id: "ancient", status: "scheduled", date: "2026-11-01", published: { threads: { status: "error", route: "zernio", dueAt: "2026-11-01T13:00:00Z" } } })], brand, lights, now: NOW });
  assert.deepEqual(bad.map((a) => [a.key, a.n]), [["failed", 1], ["missed", 1], ["source", 1], ["gap", 1]]);
  assert.deepEqual(bad[2].names, [["Threads", "Threads"]]); assert.equal(`${bad[3].date} ${bad[3].slot}`, "2026-12-24 13:00");
});
it("time left in words, never 60 minutes", () => {
  assert.equal(leftWords(at("2026-12-24T19:20") - NOW, t), "7 jam 48 minit"); assert.equal(leftWords(5 * 3600_000 + 59 * 60_000 + 59_000, t), "5 jam 59 minit");
  assert.equal(leftWords(26 * 3600_000, t), "1 hari"); assert.equal(leftWords(-5, t), "0 minit");
});
it("a post with no hook is named by the first line of its caption", () => assert.equal(headline(post({ hook: "" })), "Satu ayat contoh."));

it("Papan opens on the day's work; the figures and the sources come after it, and nothing on it approves", () => {
  const home = read("pages/HomeTab.jsx"), top = read("components/PapanToday.jsx"), app1 = read("components/ui/app-1.tsx");
  assert.ok(home.indexOf("<PapanToday ") < home.indexOf("<App1"), "it is part of the header"); assert.match(home, /underStats=\{shows\("sources"\) && <SourceStatus /);
  assert.ok(app1.indexOf("{header}") < app1.indexOf("data-stat-strip") && app1.indexOf("data-stat-strip") < app1.indexOf("{underStats}"));
  assert.doesNotMatch(top, /supabase|\.update\(|approvalPatch/, "approval is on the review desk only");
});
it("the schedule is one week with titles, and clearing every slot is in the menu behind a question", () => {
  const map = read("components/ScheduleMap.jsx"), view = read("components/ScheduleView.jsx");
  assert.match(map, /days: WEEK, from: week \* WEEK/); assert.match(map, /line-clamp-2[^>]*>\{headline\(p\)/);
  assert.match(view, /<DropdownMenuItem[^>]*onSelect=\{\(\) => setClearing\(s\)\} data-clear-slots/);
  assert.doesNotMatch(view, /window\.confirm/); assert.match(view, /onClick=\{\(\) => clearAll\(clearing\)\} data-clear-confirm/);
  assert.equal((view.match(/releaseSlots\(/g) || []).length, 1, "only the confirmed button releases");
});
console.log(`today: ${n} checks passed`);
