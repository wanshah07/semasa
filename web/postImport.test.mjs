// The post intake (Wan, 22 Dec 2026: "can you make hermes post same like semasa?"): an outside agent sends facts and an official
// address, and one ordinary idea is made. Run: node postImport.test.mjs
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import ts from "typescript";

const here = new URL("./", import.meta.url);
const dir = new URL("../supabase/functions/semasa-import-post/", here);
const P = await import(new URL("logic.js", dir).href);
const V = await import(new URL("../semasa-import-video/logic.js", dir).href);

const FACTS = ["NPRA membatalkan notifikasi produk Contoh pada 21 Disember 2026.", "Produk didapati mengandungi hidrokuinon, racun berjadual.",
  "Pemegang notifikasi mesti menarik balik produk daripada pasaran.", "Pengguna dinasihatkan berhenti menggunakan produk ini dan mendapatkan nasihat."];
const GOOD = { title: "NPRA batalkan notifikasi satu produk kosmetik", issuer: "NPRA", source_url: "https://www.npra.gov.my/index.php/my/notis-1", facts: FACTS,
  domain: "kosmetik", idempotency_key: "hermes-npra-1" };
const code = (o) => P.parsePost({ ...GOOD, ...o }).code;

// ---- the address: an authority's own, never a look-alike, never news or social
for (const u of ["https://www.npra.gov.my/a.pdf", "https://gov.uk/x", "https://www.fda.gov/x", "https://www.hsa.gov.sg/x", "https://eur-lex.europa.eu/x", "https://www.mhlw.go.jp/x",
  "https://doi.org/10.1/x", "https://pubmed.ncbi.nlm.nih.gov/1/", "https://sites.google.com/islam.gov.my/skkbph/isu", "https://www.medsafe.govt.nz/x"]) assert.ok(P.officialUrl(u), u);
for (const u of ["http://www.npra.gov.my/a", "https://npra.gov.my.evil.com/a", "https://notgov.my/a", "https://www.bharian.com.my/a", "https://www.facebook.com/npra", "https://fakegov.com",
  "https://sites.google.com/view/islam.gov.my/", "https://medium.com/x", "https://xdoi.org/1", "https://user@npra.gov.my/", "https://go.my/x", "javascript:alert(1)", "", null]) assert.equal(P.officialUrl(u), null, String(u));

// ---- the request
const ok = P.parsePost(GOOD);
assert.equal(ok.ok, true); assert.equal(ok.post.format, "carousel"); assert.equal(ok.post.announcement, true); assert.match(ok.post.facts, /^1\. NPRA .*\n2\. /);
for (const k of ["caption", "slides", "image", "images", "media_urls", "poster"]) assert.equal(code({ [k]: "x" }), "facts_only", k);
assert.equal(code({ facts: "Terlalu pendek." }), "facts_too_short"); assert.equal(code({ facts: "x".repeat(P.MAX_FACTS + 1) }), "facts_too_long"); assert.equal(code({ facts: undefined }), "facts_too_short");
assert.equal(code({ title: "pendek" }), "bad_title"); assert.equal(code({ issuer: "" }), "bad_issuer"); assert.equal(code({ source_url: "https://www.thestar.com.my/x" }), "not_official");
assert.equal(code({ domain: "politik" }), "bad_domain"); assert.equal(code({ format: "video" }), "bad_format"); assert.equal(code({ stream: "linkedin" }), "bad_stream");
assert.equal(code({ published: "2026-02-31" }), "bad_date"); assert.equal(code({ date: "2026-12-24" }), "bad_slot"); assert.equal(code({ date: "2026-12-24", slot: "25:00" }), "bad_slot");
assert.equal(code({ idempotency_key: undefined }), "bad_key"); assert.equal(code({ idempotency_key: "a b" }), "bad_key");
for (const b of [null, [], "x", 5]) assert.equal(P.parsePost(b).ok, false);
assert.equal(P.limits(undefined).hour, 6); assert.equal(P.limits({ max_per_hour: 0, max_per_day: 5000 }).day, 12); assert.equal(P.limits({ enabled: false }).on, false);
const brand = JSON.parse(readFileSync(new URL("../rules/compliance.json", here), "utf8"));
assert.ok(brand && P.DOMAINS.length === 7);
const maxSummary = Number(/^SUMMARY_MAX = ([\d_]+)/m.exec(readFileSync(new URL("../backend/semasa/autofill.py", here), "utf8"))[1].replaceAll("_", ""));

// ---- the entry point, with the database replaced
const TOKEN = "smi_" + "a".repeat(48), OTHER = "smi_" + "b".repeat(48);
const S = { tokens: [], ideas: [], posts: [], settings: [], writes: [], logs: [] };
const TABLES = { semasa_import_tokens: "tokens", semasa_ideas: "ideas", semasa_posts: "posts", semasa_settings: "settings" };
const at = (r, k) => (k === "brief->import->>token_id" ? r.brief?.import?.token_id : r[k]);
class Q {
  constructor(t) { this.t = t; this.f = []; this.op = "select"; }
  select() { return this; } insert(r) { this.op = "insert"; this.row = r; return this; } update(r) { this.op = "update"; this.row = r; return this; }
  eq(k, v) { this.f.push((r) => at(r, k) === v); return this; } gte(k, v) { this.f.push((r) => String(at(r, k)) >= String(v)); return this; } limit(n) { this.n = n; return this; }
  run(single) {
    const t = S[TABLES[this.t]]; if (!t) throw new Error(`the function touched ${this.t}`);
    if (this.op !== "select") S.writes.push(`${this.op} ${this.t}`);
    if (this.op === "insert") { if (t.some((r) => r.id === this.row.id)) return { error: { code: "23505" } }; t.push({ created_at: new Date().toISOString(), error: null, ...structuredClone(this.row) }); return { error: null }; }
    const hit = t.filter((r) => this.f.every((f) => f(r)));
    if (this.op === "update") { hit.forEach((r) => Object.assign(r, this.row)); return { error: null }; }
    const data = hit.slice(0, this.n ?? undefined).map((r) => structuredClone(r));
    return { data: single ? data[0] || null : data, error: null };
  }
  maybeSingle() { return Promise.resolve(this.run(true)); } then(a, b) { return Promise.resolve().then(() => this.run(false)).then(a, b); }
}
let handler;
globalThis.Deno = { env: { get: (k) => ({ SUPABASE_URL: "https://p.supabase.co", SUPABASE_SERVICE_ROLE_KEY: "service" })[k] }, serve: (fn) => { handler = fn; } };
globalThis.__postAdmin = () => ({ from: (t) => new Q(t) });
const entry = new URL("index.ts", dir);
let src = ts.transpileModule(readFileSync(entry, "utf8"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
src = src.replace(/import \{ createClient \} from "npm:@supabase\/supabase-js@2";/, "const createClient = globalThis.__postAdmin;")
  .replace(/from "(\.[^"]+)"/g, (_a, p) => `from ${JSON.stringify(new URL(p, entry).href)}`);
await import("data:text/javascript;base64," + Buffer.from(src).toString("base64"));
const real = { ...console };
for (const k of ["log", "error", "warn", "info"]) console[k] = (...a) => S.logs.push(a.join(" "));

const reset = async () => { Object.assign(S, { ideas: [], posts: [], settings: [], writes: [], tokens: [{ id: "tok1", label: "hermes", token_hash: await V.sha256Hex(TOKEN), revoked_at: null },
  { id: "tok2", label: "other", token_hash: await V.sha256Hex(OTHER), revoked_at: null }] }); };
const req = async (method, body, token = TOKEN, q = "") => { const r = await handler(new Request(`https://f.example/x${q}`, { method, headers: { ...(token ? { authorization: `Bearer ${token}` } : {}), "content-type": "application/json" },
  ...(body === undefined ? {} : { body: typeof body === "string" ? body : JSON.stringify(body) }) })); return { status: r.status, body: await r.json() }; };

await reset();
for (const t of ["", "smi_nope", "smi_" + "c".repeat(48)]) assert.equal((await req("POST", GOOD, t)).status, 401);
S.tokens[0].revoked_at = "2026-12-01"; assert.equal((await req("POST", GOOD)).status, 401); assert.deepEqual(S.writes, []);
await reset();
assert.equal((await req("PUT", GOOD)).status, 405); assert.equal((await req("POST", "{not json")).status, 400); assert.equal((await req("POST", JSON.stringify({ ...GOOD, pad: "x".repeat(P.MAX_BODY) }))).status, 413);
assert.equal((await req("POST", { ...GOOD, caption: "Mine" })).body.error, "facts_only"); assert.deepEqual(S.writes, [], "a refused story writes nothing");

// one story, one idea, in the shape autofill writes, and never past `new`
let r = await req("POST", { ...GOOD, reference: "NPRA.600-1", published: "2026-12-21", date: "2026-12-24", slot: "19:00" });
assert.equal(r.status, 202); assert.equal(r.body.state, "writing"); assert.equal(S.ideas.length, 1);
const idea = S.ideas[0];
assert.match(idea.id, /^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-8[0-9a-f]{3}-[0-9a-f]{12}$/); assert.equal(idea.id, r.body.id);
assert.equal(idea.status, "new"); assert.equal(idea.stream, "regulab"); assert.equal(idea.note, "", "a note is read as Wan's own words"); assert.equal(idea.make_slides, true); assert.equal(idea.created_by, null);
assert.equal(idea.brief.auto, true); assert.equal(idea.brief.announcement, true); assert.deepEqual(idea.brief.position, { date: "2026-12-24", slot: "19:00" }); assert.equal(idea.brief.look, undefined, "the house format decides the look");
assert.match(idea.source_summary, /Pengeluar: NPRA\nRujukan: NPRA\.600-1\nTarikh dikeluarkan: 2026-12-21\n\n1\. /);
assert.deepEqual([...new Set(S.writes)].sort(), ["insert semasa_ideas", "update semasa_import_tokens"], "it writes an idea and the key's last use, nothing else");
const longest = P.ideaRow("i", P.parsePost({ ...GOOD, issuer: "I".repeat(120), reference: "R".repeat(200), published: "2026-12-21", effective: "2026-12-21", facts: "f".repeat(P.MAX_FACTS) }).post, { id: "t" }, "f");
assert.ok(longest.source_summary.length <= maxSummary, `the longest story fits what an idea keeps (${longest.source_summary.length})`);

// again: the same story is the first one; another story on the same key is a conflict; another key's owner is separate
const same = { ...GOOD, reference: "NPRA.600-1", published: "2026-12-21", date: "2026-12-24", slot: "19:00" };
r = await req("POST", same); assert.equal(r.status, 200); assert.equal(r.body.duplicate, true); assert.equal(S.ideas.length, 1);
assert.equal((await req("POST", { ...same, title: "NPRA batalkan notifikasi produk lain" })).status, 409);
assert.equal((await req("POST", same, OTHER)).status, 202); assert.equal(S.ideas.length, 2);
const both = await Promise.all([req("POST", { ...GOOD, idempotency_key: "race" }), req("POST", { ...GOOD, idempotency_key: "race" })]);
assert.deepEqual(both.map((x) => x.status).sort(), [200, 202], "two at once make one"); assert.equal(S.ideas.length, 3);

// what became of it: only to the key that sent it
const q = `?id=${idea.id}`;
assert.equal((await req("GET", undefined, TOKEN, q)).body.state, "writing"); assert.equal((await req("GET", undefined, OTHER, q)).status, 404); assert.equal((await req("GET", undefined, TOKEN, "?id=x")).status, 404);
S.ideas.push({ id: "11111111-1111-4111-8111-111111111111", status: "drafted", brief: { post_id: "p9" } });
assert.equal((await req("GET", undefined, TOKEN, "?id=11111111-1111-4111-8111-111111111111")).status, 404, "Semasa's own idea is not described");
Object.assign(S.ideas[0], { status: "error", error: "the same event is already written up" }); assert.equal((await req("GET", undefined, TOKEN, q)).body.reason, "the same event is already written up");
Object.assign(S.ideas[0], { status: "drafted", brief: { ...S.ideas[0].brief, post_id: "p1" } }); S.posts.push({ id: "p1", status: "draft", date: "2026-12-24", slot: "19:00" });
r = await req("GET", undefined, TOKEN, q); assert.equal(r.body.state, "draft"); assert.equal(r.body.slot, "19:00"); S.posts = []; assert.equal((await req("GET", undefined, TOKEN, q)).body.state, "removed");

// the rate, and the switch
await reset(); S.settings = [{ key: "post_import", value: { max_per_hour: 2 } }];
for (const k of ["a", "b"]) assert.equal((await req("POST", { ...GOOD, idempotency_key: k })).status, 202);
assert.equal((await req("POST", { ...GOOD, idempotency_key: "c" })).status, 429); assert.equal((await req("POST", { ...GOOD, idempotency_key: "a" })).status, 200, "asking again is not a new story");
S.ideas.forEach((x) => { x.created_at = new Date(Date.now() - 7_200_000).toISOString(); }); S.settings[0].value = { max_per_day: 2 };
assert.equal((await req("POST", { ...GOOD, idempotency_key: "d" })).status, 429); S.settings[0].value = { enabled: false }; assert.equal((await req("POST", { ...GOOD, idempotency_key: "e" })).status, 403);
Object.assign(console, real);
assert.ok(!JSON.stringify([S.ideas, S.logs, S.writes]).includes(TOKEN), "the key is in no row and no log line");

// ---- the deploy, the page and the paste message
assert.match(readFileSync(new URL("../.github/workflows/functions.yml", here), "utf8"), /canva-oauth\|semasa-import-post(\|semasa-calendar)?\) extra="--no-verify-jwt"/);
const card = readFileSync(new URL("src/components/VideoImportCard.jsx", here), "utf8");
assert.match(card, /data-post-endpoint/); assert.match(card, /agentMessage\(base\)/);
const tmp = mkdtempSync(join(tmpdir(), "pi-")); writeFileSync(join(tmp, "v.js"), readFileSync(new URL("src/lib/videoImport.js", here), "utf8"));
const L = await import(pathToFileURL(join(tmp, "v.js")).href), msg = L.agentMessage("https://abc.supabase.co/");
assert.match(msg, /https:\/\/abc\.supabase\.co\/functions\/v1\/semasa-import-post/); assert.match(msg, /main\/docs\/HERMES_CONTENT_BRIEF\.md/); assert.ok(!/smi_[0-9a-f]{8}/.test(msg), "no key in the message");
const doc = readFileSync(new URL("../docs/POST-IMPORT.md", here), "utf8");
for (const d of [...P.DOMAINS, ...P.FORMATS]) assert.ok(doc.includes(`\`${d}\``), `the guide names ${d}`);
console.log("postImport: ok");
