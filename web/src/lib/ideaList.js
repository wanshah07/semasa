/* The ideas page as a short list (Wan, 24 Dec 2026: "shorten Bank idea"). It drew every idea as a full card, about 800 of them, and nearly
   all were already drafts. Now it is grouped by what is left to do, a few rows at a time. Plain functions (web/ideaList.test.mjs). */
export const FIRST = { error: 8, waiting: 12, drafted: 8, rejected: 20 };
export const MORE = 20;
const KEY = { new: "waiting", working: "waiting", error: "error", drafted: "drafted", rejected: "rejected" };
/** Which group an idea is in; a status this page does not know waits with the others rather than disappearing. */
export const groupOf = (r) => KEY[r.status] || "waiting";

/** [{ key, rows, total }]: failed first (they need Wan), then waiting, then the ones that are drafts already. The order inside a group is
    the list's own. A group on its own (one filter chosen) starts at a full page. `limits` holds how many rows a group was opened to. */
export function groupIdeas(ideas, limits = {}) {
  const by = { error: [], waiting: [], drafted: [], rejected: [] };
  for (const r of ideas) by[groupOf(r)].push(r);
  const keys = Object.keys(by).filter((k) => by[k].length);
  return keys.map((key) => ({ key, total: by[key].length, rows: by[key].slice(0, limits[key] || (keys.length === 1 ? MORE : FIRST[key])) }));
}

/** The idea to open when this one leaves the list: the one below it, else the one above. */
export function nextAfter(rows, id) {
  const i = rows.findIndex((r) => r.id === id);
  return i < 0 ? null : (rows[i + 1] || rows[i - 1])?.id || null;
}

/** Why the worker did not write an idea, in plain words. It stores its own English sentence; the three it writes most are said here in the
    page's language, and any other is shown as it is. The full reason after "no fit" is the writer's own and is kept. */
export function whyFailed(error, t) {
  const e = String(error || "").trim();
  const fit = /^the writer judged this headline no fit for \w+:\s*([\s\S]+)$/.exec(e);
  if (fit) return t("Tak cukup bahan untuk satu post. {why}", "Not enough in it for a post. {why}", { why: fit[1] });
  if (/^the writer did not build the hook/.test(e)) return t("Ayat pembuka tak menjadi selepas dua percubaan. Tekan Cuba lagi.", "The opening line did not work after two tries. Press Try again.");
  const same = /^the same event is already written up for this stream \(([\s\S]+)\), so it is not written again/.exec(e);
  if (same) return t("Berita ini sudah ada post: {p}. Kalau mahu susulan, tambah nota dahulu.", "This news already has a post: {p}. For a follow-up, add a note first.", { p: same[1] });
  return e;
}
