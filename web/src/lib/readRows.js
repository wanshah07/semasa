/** Read up to `limit` rows of a query. The API gives at most 1,000 rows for one request and says nothing when it cuts the rest,
 *  so a longer list is read page by page; a money total made from a cut list would be wrong without a word.
 *  `build()` returns a fresh query each time (a query runs once). */
export const PAGE_ROWS = 1000;

export async function readRows(build, { order, ascending = false, limit = 200, page = PAGE_ROWS }) {
  if (limit <= page) return build().order(order, { ascending }).limit(limit);
  const seen = new Map();
  for (let from = 0; from < limit; from += page) {
    // id breaks ties: many rows share one date, and without it a row could sit on two pages or on none
    const { data, error } = await build().order(order, { ascending }).order("id", { ascending: true }).range(from, Math.min(from + page, limit) - 1);
    if (error) return { data: null, error };
    (data ?? []).forEach((r) => seen.set(r.id, r));
    if ((data ?? []).length < page) break;
  }
  return { data: [...seen.values()], error: null };
}
