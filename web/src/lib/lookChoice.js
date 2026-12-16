/* Which slide design is offered and which is the default (Wan, 8 Nov 2026: "allow to remove slide design", and the new Image look
   as the default). Pure rules with no imports, so web/lookChoice.test.mjs runs them under Node.

   A built-in design can be REMOVED from the picker: it is hidden, never deleted. Its drawing code stays, so a draft that already
   uses it still re-renders, and it comes back with one click. The list lives in semasa_settings.default_design.hidden (an existing
   row, so no SQL). At least one built-in design always stays: the picker is never empty. */
/* Wan, 23 Nov 2026: "jadikan diari test carousel sebagai primary and main": Diari (journal) is the first look in the picker and the
   default for every new CAROUSEL. A lone poster or card cannot take it (it draws a picture on every slide), so those start on the look
   that was the default before (Image) and the picker still lists Diari first. */
/* Wan, 16 Dec 2026: "Template 2 teal" is the house carousel style. Teal is first in the picker and the default for every new carousel;
   Green and Black, the other two house styles, follow it, then Diari. A poster or card still starts on Image. */
export const BUILTIN_LOOKS = ["teal", "green", "black", "journal", "classic", "hand", "marker", "torn", "block", "neon", "deck", "chalk", "metro", "strip", "grid", "era", "photo", "image"];
export const DEFAULT_LOOK = "teal";
export const POSTER_START_LOOK = "teal";   // Wan, 16 Dec 2026: a single card is the Canva fact card in Teal (it was Image)
export const CAROUSEL_ONLY = ["journal"];

export const hiddenOf = (v) => (Array.isArray(v) ? v.filter((k) => BUILTIN_LOOKS.includes(k)) : []);

/** The built-in looks offered, in order: the hidden ones are left out, unless that would leave none. */
export function offered(all, hidden) {
  const h = hiddenOf(hidden), keep = all.filter((l) => !h.includes(l.k));
  return keep.length ? keep : all;
}

/** The hidden list after asking to hide `key`. The last offered design cannot be hidden: the same list comes back. */
export function hide(hidden, key, all = BUILTIN_LOOKS) {
  const h = hiddenOf(hidden);
  if (h.includes(key) || !BUILTIN_LOOKS.includes(key)) return h;
  const left = all.filter((k) => k !== key && !h.includes(k));
  return left.length ? [...h, key] : h;
}
export const restore = (hidden, key) => hiddenOf(hidden).filter((k) => k !== key);

/** The look a new post starts on: the default saved design when there is one, else Teal, the house style (16 Dec 2026),
 *  for a carousel and a single card alike (the Canva fact card), else the first look still offered (never Diari for a card). */
export function startLook({ designs = [], defaultId = "", hidden = [], carousel = true } = {}) {
  if (defaultId && designs.some((d) => d.id === defaultId)) return `d:${defaultId}`;
  const h = hiddenOf(hidden), first = carousel ? DEFAULT_LOOK : POSTER_START_LOOK;
  if (!h.includes(first)) return first;
  return BUILTIN_LOOKS.find((k) => !h.includes(k) && (carousel || !CAROUSEL_ONLY.includes(k))) || first;
}
