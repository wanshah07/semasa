/* The search box and the short ideas list (Wan, 24 Dec 2026: "Build the search box and shorten Bank idea"). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { build } from "esbuild";

const load = async (f) => {
  const out = await build({ entryPoints: [new URL(`./src/lib/${f}`, import.meta.url).pathname], bundle: true, write: false, format: "esm", logLevel: "error", external: ["lucide-react"] });
  return import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
};
const read = (f) => readFileSync(new URL(`./src/${f}`, import.meta.url), "utf8");
const { MAX, PAGE_WORDS, fold, ideaItem, pageItem, postItem, search } = await load("quickSearch.js");
const { FIRST, MORE, groupIdeas, nextAfter, whyFailed } = await load("ideaList.js");
let n = 0;
const it = (name, f) => { try { f(); n++; } catch (e) { e.message = `${name}: ${e.message}`; throw e; } };

const post = (id, o = {}) => ({ id, stream: "regulab", status: "draft", hook: "", lang: "bm", date: "2026-12-27", slot: "21:00", text: { bm: { facebook: o.words || "" } }, channels: ["facebook"], ...o });
const pages = [["bil-valorith", "Bil Valorith", "Bil Valorith Valorith billing"], ["bil", "Bil & Resit", "Bil & Resit Billing"], ["post", "Bank post", "Bank post Post bank"], ["prestasi", "Prestasi", "Prestasi Performance"], ["crm", "CRM", "CRM CRM"]].map(([id, label, both]) => pageItem({ id, label }, both));
const ids = (groups, kind) => (groups.find((g) => g.kind === kind)?.items || []).map((i) => i.id);

it("words are compared without case, accents or signs", () => {
  assert.equal(fold("Bil & Resit"), "bil resit");
  assert.equal(fold("Pênûh  NOTIFIKASI!"), "penuh notifikasi");
  assert.equal(fold(null), "");
});
it("a page is found by its name in either language and by the word for what it does", () => {
  for (const q of ["resit", "invois", "INVOICE"]) assert.deepEqual(ids(search(pages, q), "page").slice(0, 1), ["bil"], q);
  assert.deepEqual(ids(search(pages, "performance"), "page"), ["prestasi"]);
  assert.deepEqual(ids(search(pages, "pelanggan"), "page"), ["crm"]);
});
it("every word typed must be there, in any order", () => {
  const items = [postItem(post("a", { hook: "Stok lama dan stok baharu" })), postItem(post("b", { hook: "Stok lama" }))];
  assert.deepEqual(ids(search(items, "baharu stok"), "post"), ["a"]);
  assert.deepEqual(search(items, "stok halal"), []);
});
it("the title beats the caption, and the work beats what has gone out", () => {
  const items = [postItem(post("cap", { hook: "Lain", words: "cerita tentang serum" })), postItem(post("out", { hook: "Serum lama", status: "posted" })), postItem(post("work", { hook: "Serum baharu" }))];
  assert.deepEqual(ids(search(items, "serum"), "post"), ["work", "out", "cap"]);
});
it("equal answers put the slot nearest to now first", () => {
  const now = Date.parse("2026-12-24T12:00:00+08:00");
  const items = [["far", "2027-01-11"], ["near", "2026-12-25"], ["mid", "2026-12-30"], ["none", null]].map(([id, date]) => postItem(post(id, { hook: "Serum", date })));
  assert.deepEqual(ids(search(items, "serum", { now }), "post"), ["near", "mid", "far", "none"]);
});
it("the kind with the best answer comes first, a page on a tie", () => {
  const isu = pageItem({ id: "isu", label: "Isu semasa" }, "Isu semasa Current issues");
  assert.deepEqual(search([isu, postItem(post("a", { hook: "Halal pada menu" }))], "halal").map((g) => g.kind), ["post", "page"]);
  assert.deepEqual(search([isu, postItem(post("a", { hook: "Isu label" }))], "isu").map((g) => g.kind), ["page", "post"]);
});
it("a post is found by its date, its slot, its status, its domain and the start of its id", () => {
  const p = postItem(post("ce4222fe-0000", { hook: "FEFO", domain: "halal_my" }));
  for (const q of ["27/12", "2026-12-27", "21:00", "draf", "halal", "ce4222fe", "regulab"]) assert.deepEqual(ids(search([p], q), "post"), [p.id], q);
});
it("an idea is found by its title, its source and its state", () => {
  const r = ideaItem({ id: "i", status: "error", source_title: "Had vitamin A", source_name: "NPRA", note: "" });
  for (const q of ["vitamin", "npra", "gagal", "failed"]) assert.deepEqual(ids(search([r], q), "idea"), ["i"], q);
});
it("one letter finds pages only; nothing typed finds nothing", () => {
  const items = [...pages, postItem(post("a", { hook: "Bila perlu" }))];
  assert.deepEqual(search(items, "b").map((g) => g.kind), ["page"]);
  assert.deepEqual(search(items, "   "), []);
  assert.deepEqual(search(items, "&"), []);
});
it("a long list is cut, and says how many there were", () => {
  const g = search(Array.from({ length: 40 }, (_, k) => postItem(post(`p${k}`, { hook: "Serum" }))), "serum")[0];
  assert.equal(g.items.length, MAX.post); assert.equal(g.total, 40);
});
it("a post with nothing written yet, or no date, does not break the box", () => {
  assert.deepEqual(ids(search([postItem({ id: "x", stream: "linkedin", status: "draft", text: null })], "linkedin"), "post"), ["x"]);
});
it("every page id with extra words is a real page", () => {
  const tabs = read("lib/tabs.js");
  for (const id of Object.keys(PAGE_WORDS)) assert.ok(tabs.includes(`{ id: "${id}"`), id);
});
it("the box opens from the top bar on both sizes and by the keyboard, never over an open dialog", () => {
  const app = read("App.jsx"), head = read("components/Header.jsx"), box = read("components/QuickSearch.jsx");
  assert.equal(head.match(/data-search-open/g).length, 2);
  assert.match(app, /document\.querySelector\('\[role="dialog"\]'\)\) return;\s*e\.preventDefault\(\); setSearching\(true\)/);
  assert.ok(app.indexOf("window.addEventListener(\"keydown\", onKey)") < app.indexOf("if (pubToken && configured) return"), "a hook never sits after an early return");
  assert.match(read("components/PostEditor.jsx"), /data-unsaved=\{dirty \|\| undefined\}/);
  assert.match(box, /querySelector\("\[data-unsaved\]"\) && !window\.confirm/, "unsaved words are never dropped without asking");
  assert.ok(!/supabase/i.test(box.replace(/\/\*[\s\S]*?\*\//g, "")), "it reads the lists the page has and asks the database nothing");
});

const idea = (id, status) => ({ id, status });
it("the ideas list puts the failed ones first and shows a few of each", () => {
  const all = [...Array.from({ length: 761 }, (_, k) => idea(`d${k}`, "drafted")), ...Array.from({ length: 38 }, (_, k) => idea(`e${k}`, "error")), idea("w", "working"), idea("n", "new")];
  const g = groupIdeas(all);
  assert.deepEqual(g.map((x) => [x.key, x.rows.length, x.total]), [["error", FIRST.error, 38], ["waiting", 2, 2], ["drafted", FIRST.drafted, 761]]);
  assert.equal(groupIdeas(all, { drafted: 28 })[2].rows.length, 28);
  assert.equal(groupIdeas(all.filter((r) => r.status === "drafted"))[0].rows.length, MORE, "one group alone starts at a full page");
  assert.deepEqual(groupIdeas([]), []);
  assert.equal(groupIdeas([idea("z", "later")])[0].key, "waiting", "a status nobody taught this page still shows");
});
it("when an idea leaves the list, the next one opens", () => {
  const rows = [idea("a"), idea("b"), idea("c")];
  assert.equal(nextAfter(rows, "a"), "b"); assert.equal(nextAfter(rows, "c"), "b"); assert.equal(nextAfter(rows, "x"), null); assert.equal(nextAfter([idea("a")], "a"), null);
});
it("why an idea failed is said in plain words, and an unknown reason is kept", () => {
  const t = (bm, en, v) => String(bm).replace(/\{(\w+)\}/g, (m, k) => (v && k in v ? v[k] : m));
  assert.equal(whyFailed("the writer judged this headline no fit for regulab: Sumber hanya memberi tajuk", t), "Tak cukup bahan untuk satu post. Sumber hanya memberi tajuk");
  assert.match(whyFailed("the writer did not build the hook on one of the 25 hook shapes (asked twice): press Cuba lagi", t), /^Ayat pembuka tak menjadi/);
  assert.match(whyFailed("the same event is already written up for this stream (Boleh (atau tidak) masuk?), so it is not written again. For a follow-up, add a note", t), /sudah ada post: Boleh \(atau tidak\) masuk\?\./);
  assert.equal(whyFailed("timeout 504", t), "timeout 504"); assert.equal(whyFailed(null, t), "");
});
it("nothing that could be done to an idea was lost", () => {
  const tab = read("pages/IdeasTab.jsx");
  for (const s of ["Buka draf", "Cuba lagi", "NoteRetry r=", "IdeaEdit r=", 'status: "rejected"', "data-idea-delete", "data-idea-motion-make", "Bahasa video", "data-ideas-motion-all"]) assert.ok(tab.includes(s), s);
  assert.match(tab, /const motionable = \(\) => listed\.filter/, "the films button takes the ideas on the screen, not the hundreds behind them");
  assert.ok(!/Vault \(004/.test(tab));
});
console.log(`quickSearch: ${n} ok`);
