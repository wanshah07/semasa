/* The API page's own list: order, on/off, remove (Wan, 28 Dec 2026). `npm test`. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DEFAULT_ORDER, apiRows, arranged, lastWriter, moved, offOf, onRows, plainWhy, removedRows, withOrder, withPutBack, withRemoved, withSwitch } from "./src/lib/apiList.js";
import { teamCards } from "./src/lib/aiTeam.js";
import { ROBOT_PRIORITY, assembleTeam, hostOff, pickAuto, resolveChoice, teamLists } from "../supabase/functions/semasa-chat/logic.js";

const NOW = Date.parse("2026-12-28T06:00:00Z"), at = "2026-12-28T05:58:00Z";
const row = (slug, extra = {}) => ({ slug, name: slug, base_url: `https://${slug}.test/v1`, key_set: true, key_ok: true, reachable: true, chat_ok: true, chat_ms: 900, checked_at: at, model: "m", models: ["m"], ...extra });
const down = (slug, error) => row(slug, { chat_ok: false, error });
const provs = [{ id: "claude", name: "Claude", dialect: "anthropic", base_url: "https://api.anthropic.com", model: "c", enabled: true, created_at: "2026-11-01" },
  { id: "extra", name: "Extra", dialect: "openai", base_url: "https://extra.test/v1", model: "x", enabled: false, created_at: "2026-12-01" }];
const status = [row("rootsys"), down("mireld", "429 Token quota exhausted."), row("kiosapi", { model: "gpt-image-2" }), row("claude"), row("extra")];
const rows = (team, over = {}) => apiRows({ statusRows: status, providers: provs, team, now: NOW, ...over });
const slugs = (team) => rows(team).map((r) => r.slug);

// ---- the order: the workers' own until Wan arranges it, and one name for it in all three places
assert.deepEqual(DEFAULT_ORDER, ROBOT_PRIORITY, "the page shows the order the chat uses");
assert.match(readFileSync(new URL("../backend/semasa/ai_team.py", import.meta.url), "utf8"), new RegExp(`PRIORITY = \\(${DEFAULT_ORDER.map((s) => `"${s}"`).join(", ")}\\)`));
assert.deepEqual(slugs(null), ["rootsys", "mireld", "kiosapi", "claude", "extra"]);
assert.deepEqual(slugs({ prefer: "claude" })[0], "claude", "the robot he uses for everything is shown first, because it is asked first");
assert.deepEqual(slugs({ order: ["extra", "mireld"] }), ["extra", "mireld", "rootsys", "kiosapi", "claude"], "one not arranged yet comes after");
assert.deepEqual(moved(["a", "b", "c"], "c", 0), ["c", "a", "b"]);
assert.deepEqual(moved(["a", "b", "c"], "a", 9), ["b", "c", "a"]);
assert.deepEqual(moved(["a"], "z", 0), ["a"]);
const t0 = { prefer: "claude", pins: { reader: { gateway: "claude", model: "" }, image_gen: { gateway: "chatgpt" } }, models: { mireld: "x" } };
assert.equal(withOrder(t0, ["rootsys", "claude"]).prefer, null, "putting another first ends 'use Claude for everything'");
assert.equal(withOrder(t0, ["claude", "rootsys"]).prefer, "claude");
assert.deepEqual(withOrder(t0, ["a"]).models, t0.models, "nothing else is touched");
assert.ok(withOrder(t0, ["a"], new Date(NOW)).changed_at === new Date(NOW).toISOString(), "and the workers are woken");

// ---- on, off, removed, put back
const off = withSwitch({}, "mireld", false);
assert.deepEqual([off.off, withSwitch(off, "mireld", false).off, withSwitch(off, "mireld", true).off], [["mireld"], ["mireld"], []]);
assert.equal(rows(off).find((r) => r.slug === "mireld").group, "off");
assert.equal(rows(null).find((r) => r.slug === "extra").group, "off", "a provider's switch is its own row's");
const gone = withRemoved(t0, "claude");
assert.deepEqual([gone.removed, gone.pins.reader, gone.pins.image_gen.gateway, gone.prefer], [["claude"], null, "chatgpt", null]);
const m = withRemoved(off, "mireld");
assert.ok(!slugs(m).includes("mireld") && offOf(m).includes("mireld"));
assert.deepEqual(removedRows(m, [row("mireld", { name: "Mireld" })]), [{ slug: "mireld", name: "Mireld", second: "Wanshah 2" }]);
const named = rows(null, { statusRows: [row("kiosapi", { name: "KiosAPI (Wanshah 3)" }), row("claude")] });
assert.deepEqual(["kiosapi", "claude", "rootsys"].map((s) => { const r = named.find((x) => x.slug === s); return [r.name, r.second]; }), [["KiosAPI", "Wanshah 3"], ["Claude", ""], ["Wanshah 1", ""]]);
assert.deepEqual([withPutBack(m, "mireld").removed, offOf(withPutBack(m, "mireld"))], [[], []], "put back means on");
assert.deepEqual(onRows(status, m).map((r) => r.slug), ["rootsys", "kiosapi", "claude", "extra"]);
assert.ok(!teamCards(status, [], NOW, provs, m).some((c) => ["mireld", "extra"].includes(c.slug)), "the team cards leave them out");

// ---- Semasa is never left without a writer
assert.ok(!lastWriter(rows(null), "rootsys"), "Claude still writes");
const one = rows(withSwitch({}, "rootsys", false));
assert.ok(lastWriter(one, "claude"), "KiosAPI draws only, Mireld is down, Extra is off");
assert.ok(!lastWriter(one, "mireld"), "one that is not working may always go");

// ---- the reason, in plain words
const why = (e) => plainWhy(e)[1];
assert.equal(why("400 Your credit balance is too low to access the Anthropic API."), "Out of credit: top it up");
assert.equal(why('402 "Your prepayment credits are depleted."'), "Out of credit: top it up");
assert.equal(why("429 Token quota exhausted."), "Quota used up");
assert.equal(why('ChatGPT answered 429: {"error":{"type":"usage_limit_reached","resets_at":1800089202}}'), "Account limit used up, back on 16/01/2027");
assert.equal(why('401 {"error":"Invalid or expired API key"}'), "Key refused: it needs a new key");
assert.equal(why("403 No permission to access group"), "This key is not allowed that model");
assert.equal(why("something new"), "something new");
assert.equal(rows(null, { statusRows: [] })[0].why[1], "No key");

// ---- the chat, the pulse and Telegram's quick answer build their team from the same list
const input = (team) => ({ now: NOW, serviceRole: true, team, env: { AI_API_KEY: "k", AI_BASE_URL: "https://rootsys.cloud/v1", AI_MODEL: "a", MIRELD_API_KEY: "m", MIRELD_MODEL: "b" },
  status: [row("rootsys"), row("mireld")], chatgpt: { row: { auth: { tokens: { refresh_token: "r" } }, checked_at: at } } });
const auto = (team) => pickAuto(assembleTeam(input(team)).robots).map((c) => c.slug);
assert.deepEqual(auto(null), ["rootsys", "mireld", "chatgpt"]);
assert.deepEqual(auto({ order: ["mireld", "rootsys"] }), ["mireld", "rootsys", "chatgpt"]);
const chat = assembleTeam(input({ off: ["rootsys"], removed: ["chatgpt"] }));
assert.deepEqual([Object.keys(chat.gates), chat.robots.some((r) => r.slug === "chatgpt")], [["mireld"], false], "no key is handed out for one that is off");
assert.match(chat.robots.find((r) => r.slug === "rootsys").why, /switched off/);
assert.equal(resolveChoice(chat.robots, { robot: "rootsys", model: "a" }).slug, "mireld", "a chat that had picked it moves on");
assert.ok(hostOff(chat, "https://rootsys.cloud/v1") && !hostOff(chat, "https://api.mireld.my/v1") && !hostOff(null, "https://rootsys.cloud/v1"));
assert.deepEqual(teamLists({ off: "x", removed: [1, "ok"], order: ["A b", "z"] }), { removed: ["ok"], off: ["ok"], order: ["z"] });
const fn = readFileSync(new URL("../supabase/functions/semasa-chat/index.ts", import.meta.url), "utf8");
assert.equal((fn.match(/hostOff\(/g) || []).length, 3, "the reader, its backup and the summary all look before using the function's own key");
assert.match(readFileSync(new URL("../supabase/functions/semasa-pulse/index.ts", import.meta.url), "utf8"), /assembleTeam\(\{[^\n]*team: setting\("ai_team"\)/);

console.log("apiList: ok");
