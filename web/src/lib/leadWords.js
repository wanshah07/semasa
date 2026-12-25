/* What the lead finder looks for (Wan, 25 Dec 2026: "scrape prospect do every 30 mins and allow me to key points or you can add
   auto"). `lead_words` is his row, written here and by /prospek in Telegram; `leads` is the worker's record, read only. The same
   rules as backend/semasa/lead_words.py. */
export const MAX_OWN = 30;
export const MAX_WORD = 40;
export const MAX_POINTS = 800;
const WORD = /^[\p{L}\p{N}_][\p{L}\p{N}_ &'/+-]*$/u;

/** One word or phrase as it is kept and searched; "" when it is not one. */
export function cleanWord(word) {
  const w = String(word ?? "").replace(/#/g, " ").split(/\s+/).filter(Boolean).join(" ").toLowerCase().replace(/^[ .,;:"']+|[ .,;:"']+$/g, "");
  return w.length >= 2 && w.length <= MAX_WORD && WORD.test(w) ? w : "";
}
const many = (list) => [...new Set((Array.isArray(list) ? list : []).map(cleanWord).filter(Boolean))];

export function leadConfig(value) {
  const v = value && typeof value === "object" ? value : {};
  return { words: many(v.words).slice(0, MAX_OWN), off: many(v.off), points: String(v.points || "").slice(0, MAX_POINTS), reply: String(v.reply || "").slice(0, MAX_POINTS), auto: v.auto !== false };
}

/** Every word in force with whose it is and what it brought. A word added a moment ago is there before the worker has read it. */
export function wordRows(value, state) {
  const cfg = leadConfig(value);
  const stats = state?.stats || {};
  const from = new Map();
  for (const w of cfg.words) from.set(w, "own");
  for (const x of Array.isArray(state?.words) ? state.words : []) {
    const w = cleanWord(x?.w);
    if (w && x.from !== "own" && !from.has(w)) from.set(w, x.from === "auto" ? "auto" : "first");
  }
  return [...from].filter(([w, f]) => !cfg.off.includes(w) && (f !== "auto" || cfg.auto))
    .map(([w, f]) => ({ w, from: f, judged: Number(stats[w]?.judged) || 0, leads: Number(stats[w]?.leads) || 0, read: Boolean(stats[w]?.opens) }));
}

/** {value, added, refused}: the typed words, split at commas and lines. A word he took out before comes back. */
export function addWords(value, state, typed) {
  const cfg = leadConfig(value);
  const parts = String(typed || "").split(/[,\n]/).map((s) => s.trim()).filter(Boolean);
  const asked = many(parts);
  const next = { ...cfg, off: cfg.off.filter((w) => !asked.includes(w)) };
  const known = new Set(wordRows(next, state).map((r) => r.w));
  const added = asked.filter((w) => !known.has(w)).slice(0, MAX_OWN - cfg.words.length);
  const back = asked.filter((w) => cfg.off.includes(w) && !added.includes(w));
  return { value: { ...next, words: [...cfg.words, ...added] }, added: [...added, ...back], refused: parts.filter((p) => !cleanWord(p)) };
}

export function removeWord(value, word) {
  const cfg = leadConfig(value);
  return { ...cfg, words: cfg.words.filter((w) => w !== word), off: many([...cfg.off, word]) };
}
