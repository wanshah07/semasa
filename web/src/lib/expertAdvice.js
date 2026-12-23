/* The recommendations read from the AI experts' posts (Wan, 23 Dec 2026). backend/semasa/expert_advice.py writes the settings row
   `expert_advice` {items, read_to, at}; the page changes ONE thing in it, the `status` of one item: new, want or later. */

export const STATUSES = ["new", "want", "later"];

/** The row's items, newest first, never anything half-written. */
export function adviceOf(row) {
  return (Array.isArray(row?.items) ? row.items : []).filter((x) => x && x.id && x.title && x.what)
    .map((x) => ({ ...x, status: STATUSES.includes(x.status) ? x.status : "new", sources: Array.isArray(x.sources) ? x.sources : [] }));
}

/** What the card shows: the unanswered first, then the ones he wants; "not now" only when asked for. */
export function shownAdvice(items, withLater = false) {
  const rank = { new: 0, want: 1, later: 2 };
  return items.filter((x) => withLater || x.status !== "later").sort((a, b) => rank[a.status] - rank[b.status]);
}

/** The row with one item's answer changed, made from the row as it is NOW; null when that item is no longer there. */
export function withStatus(row, id, status, at) {
  if (!STATUSES.includes(status) || !(row?.items || []).some((x) => x?.id === id)) return null;
  return { ...row, items: row.items.map((x) => (x?.id === id ? { ...x, status, answered_at: at } : x)) };
}

/** A source link is opened only when it is a web address. */
export const safeUrl = (u) => (/^https:\/\//i.test(String(u || "")) ? String(u) : "");
