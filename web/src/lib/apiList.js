/* The API page's own list (Wan, 28 Dec 2026: "let me remove, off/on, and organize the API interface"). settings.ai_team carries
   three lists of slugs the workers, the chat, the 5-minute pulse and Telegram all read (backend ai_team.read_off / read_order,
   semasa-chat/logic.js teamLists): `order` (who is asked first), `off` (switched off) and `removed` (off, and gone from the page).
   A provider Wan added has its own switch and is deleted for real, so only the built-in robots ever stand in `off` or `removed`.
   Pure functions, tested in apiList.test.mjs. */
import { ORDER, ROBOTS, fmtMs, robotOf, robotsWith, stateOf } from "./aiTeam.js";

/** Who is asked first until Wan arranges the list himself (backend ai_team.PRIORITY). */
export const DEFAULT_ORDER = ["rootsys", "mireld", "kiosapi", "chatgpt", "gemini"];
const IMAGE_RE = /image|dall-?e|flux|imagen|imagine|seedream|sora/i;
const list = (v) => (Array.isArray(v) ? [...new Set(v.filter((x) => typeof x === "string" && x))] : []);

export const removedOf = (team) => list(team?.removed);
export const offOf = (team) => [...new Set([...list(team?.off), ...removedOf(team)])];

/** `slugs` in the order the workers ask them: Wan's own order, or the usual one with the robot he prefers for everything first. */
export function arranged(slugs, team) {
  const own = list(team?.order);
  const base = own.length ? own : DEFAULT_ORDER;
  const all = [...base.filter((s) => slugs.includes(s)), ...slugs.filter((s) => !base.includes(s))];
  const first = team?.prefer;
  return first && all.includes(first) ? [first, ...all.filter((s) => s !== first)] : all;
}

const stamp = (team, patch, now) => ({ ...(team || {}), ...patch, changed_at: now.toISOString() });

/** A new order. "Use this robot for everything" (ai_team.prefer) stands only while that robot is still first. */
export function withOrder(team, order, now = new Date()) {
  const o = list(order);
  return stamp(team, { order: o, prefer: team?.prefer && team.prefer === o[0] ? team.prefer : null }, now);
}

export function withSwitch(team, slug, on, now = new Date()) {
  const off = list(team?.off).filter((s) => s !== slug);
  return stamp(team, { off: on ? off : [...off, slug] }, now);
}

/** A built-in robot taken off the page: off everywhere, and no job stays pinned to it. Its key stays where it is saved. */
export function withRemoved(team, slug, now = new Date()) {
  const pins = Object.fromEntries(Object.entries(team?.pins || {}).map(([job, p]) => [job, p?.gateway === slug ? null : p]));
  return stamp(team, { removed: [...removedOf(team).filter((s) => s !== slug), slug], off: list(team?.off).filter((s) => s !== slug),
    pins, prefer: team?.prefer === slug ? null : team?.prefer ?? null }, now);
}

/** Put back on the page, and on. */
export function withPutBack(team, slug, now = new Date()) {
  return stamp(team, { removed: removedOf(team).filter((s) => s !== slug), off: list(team?.off).filter((s) => s !== slug) }, now);
}

/** The gateway's own error in a few plain words: [Bahasa Malaysia, English]. */
export function plainWhy(error) {
  const e = String(error || "");
  if (!e) return ["", ""];
  if (/usage_limit_reached|usage limit/i.test(e)) {
    const at = Number(/"?resets_at"?\s*:\s*(\d{9,11})/.exec(e)?.[1]);
    const day = at ? new Date(at * 1000 + 8 * 3600_000).toISOString().slice(0, 10).split("-").reverse().join("/") : "";
    return day ? [`Had akaun habis, pulih ${day}`, `Account limit used up, back on ${day}`] : ["Had akaun habis", "Account limit used up"];
  }
  if (/credit balance is too low|prepayment credits|insufficient (credit|balance|funds)|credits? (are|is) depleted|\b402\b/i.test(e)) return ["Kredit habis: tambah nilai", "Out of credit: top it up"];
  if (/quota|rate limit|\b429\b/i.test(e)) return ["Kuota habis", "Quota used up"];
  if (/(invalid|expired|inactive|incorrect)[^"]{0,20}key|key[^"]{0,20}(invalid|expired|inactive)|\b401\b/i.test(e)) return ["Kunci ditolak: perlu kunci baharu", "Key refused: it needs a new key"];
  if (/no permission|\b403\b/i.test(e)) return ["Kunci ini tidak dibenarkan untuk model itu", "This key is not allowed that model"];
  if (/abort|timed? ?out|in time/i.test(e)) return ["Terlalu lambat menjawab", "Too slow to answer"];
  const short = e.replace(/\s+/g, " ").slice(0, 90);
  return [short, short];
}

/** The name Wan knows an API by, then its robot: "KiosAPI (Wanshah 3)" -> ["KiosAPI", "Wanshah 3"]; a provider he named himself has
    no second name. */
const namesOf = (r, row, provider) => {
  const own = String(row?.name || "").replace(/\s*\((Wanshah \d+)\)\s*$/, "").trim();
  return provider ? [provider.name || r.name, ""] : own && own !== r.name ? [own, r.name] : [r.name, ""];
};

/** One row per API, in order: { slug, robot, name, second, host, model, added, provider, group: "ok" | "bad" | "off", why, writes }.
    Removed ones are left out; `removedRows` names them. */
export function apiRows({ statusRows = [], usageRows = [], providers = [], team = null, now = Date.now() } = {}) {
  const status = Object.fromEntries((statusRows || []).map((r) => [r.slug, r]));
  const table = robotsWith(providers);
  const gone = removedOf(team), off = offOf(team);
  const slugs = [...new Set([...ORDER, ...Object.keys(ROBOTS).filter((s) => status[s]), ...Object.keys(status), ...Object.keys(table).filter((s) => table[s].added)])]
    .filter((s) => !gone.includes(s));
  return arranged(slugs, team).map((slug) => {
    const row = status[slug] || null, r = robotOf(slug, row, providers);
    const provider = (providers || []).find((p) => p.id === slug) || null;
    const isOff = provider ? provider.enabled === false : off.includes(slug);
    const state = stateOf(row, usageRows, now);
    const model = provider?.model || row?.model || "";
    const group = isOff ? "off" : state === "offline" ? "bad" : "ok";
    const why = isOff ? ["Dimatikan: tiada kerja menggunakannya", "Off: nothing uses it"]
      : !row && !provider ? ["Tiada kunci", "No key"] : !row ? ["Belum disemak", "Not checked yet"] : !row.key_set ? ["Tiada kunci", "No key"]
      : group === "bad" ? (row.error ? plainWhy(row.error) : ["Tidak menjawab semakan terakhir", "Did not answer the last check"])
      : [row.chat_ms != null ? `Menjawab dalam ${fmtMs(row.chat_ms)}` : "Menjawab", row.chat_ms != null ? `Answers in ${fmtMs(row.chat_ms)}` : "Answers"];
    const [name, second] = namesOf(r, row, provider);
    return { slug, robot: r.robot, name, second, tone: r.tone, added: !!provider, provider, row, state, group, why, model,
      host: (provider?.base_url || row?.base_url || "").replace(/^https?:\/\//, "").split("/")[0],
      writes: r.does.includes("write") && !IMAGE_RE.test(model) };
  });
}

export function removedRows(team, statusRows = []) {
  return removedOf(team).map((slug) => {
    const row = (statusRows || []).find((r) => r.slug === slug);
    const [name, second] = namesOf(robotOf(slug, row), row, null);
    return { slug, name, second };
  });
}

/** True when this is the only robot that can still write: Semasa would stop writing without it, so it is not switched off or
    removed. A robot that is not working anyway may always go. */
export function lastWriter(rows, slug) {
  const works = (r) => r.group === "ok" && r.writes;
  return rows.some((r) => r.slug === slug && works(r)) && !rows.some((r) => r.slug !== slug && works(r));
}

/** The list with one API moved: `to` is its new place, counted from 0. */
export function moved(slugs, slug, to) {
  const rest = slugs.filter((s) => s !== slug);
  const at = Math.max(0, Math.min(rest.length, to));
  return slugs.includes(slug) ? [...rest.slice(0, at), slug, ...rest.slice(at)] : slugs;
}

/** The status rows of the APIs that are on (for the pages that only show the team). */
export const onRows = (statusRows, team) => { const off = offOf(team); return off.length ? (statusRows || []).filter((r) => !off.includes(r.slug)) : statusRows || []; };

