import assert from "node:assert/strict";
import { readRows } from "./src/lib/readRows.js";

/** A stand-in for the API: it gives at most 1,000 rows per request and says nothing about the rest, as the real one does. */
const api = (rows, log, failAt = -1) => () => {
  const orders = [];
  const run = (from, to) => {
    log.push([from, to]);
    if (log.length - 1 === failAt) return Promise.resolve({ data: null, error: { message: "down" } });
    const sorted = [...rows].sort((a, b) => { for (const [c, asc] of orders) if (a[c] !== b[c]) return (a[c] < b[c] ? -1 : 1) * (asc ? 1 : -1); return 0; });
    return Promise.resolve({ data: sorted.slice(from, Math.min(to + 1, from + 1000)), error: null });
  };
  const q = { order: (c, { ascending }) => { orders.push([c, ascending]); return q; }, limit: (n) => run(0, n - 1), range: run };
  return q;
};
const rows = Array.from({ length: 2345 }, (_, i) => ({ id: String(i).padStart(5, "0"), d: `2026-01-0${1 + (i % 3)}` }));

let log = [];
let r = await readRows(api(rows, log), { order: "d", limit: 3000 });
assert.equal(r.data.length, 2345, "every row, not the first thousand");
assert.equal(new Set(r.data.map((x) => x.id)).size, 2345);
assert.deepEqual(log, [[0, 999], [1000, 1999], [2000, 2999]]);
assert.ok(r.data.every((x, i) => !i || r.data[i - 1].d >= x.d), "newest first across the pages");

log = []; r = await readRows(api(rows.slice(0, 829), log), { order: "d", limit: 3000 });
assert.deepEqual([r.data.length, log.length], [829, 1], "a short list costs one request");

log = []; r = await readRows(api(rows, log), { order: "d", limit: 1500 });
assert.deepEqual([r.data.length, log.at(-1)], [1500, [1000, 1499]], "never more than asked for");

log = []; r = await readRows(api(rows, log), { order: "d", limit: 200 });
assert.deepEqual([r.data.length, log], [200, [[0, 199]]]);

log = []; r = await readRows(api(rows, log, 1), { order: "d", limit: 3000 });
assert.deepEqual([r.data, r.error.message], [null, "down"], "half a list is an error, not a total");
console.log("5 readRows checks passed");
