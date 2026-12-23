/* The recommendations from the AI experts' posts (src/lib/expertAdvice.js). Run: node expertAdvice.test.mjs */
import assert from "node:assert/strict";
import { adviceOf, safeUrl, shownAdvice, withStatus } from "./src/lib/expertAdvice.js";

const row = { at: "2026-12-23T01:00:00Z", read_to: "x", items: [
  { id: "a", title: "A", what: "w", status: "later" }, { id: "b", title: "B", what: "w", status: "want" },
  { id: "c", title: "C", what: "w", status: "zzz" }, { id: "d", title: "", what: "w" }, null] };
assert.deepEqual(adviceOf(row).map((x) => [x.id, x.status]), [["a", "later"], ["b", "want"], ["c", "new"]], "half-written items are never shown");
assert.deepEqual(adviceOf(undefined), []);
assert.deepEqual(shownAdvice(adviceOf(row)).map((x) => x.id), ["c", "b"], "unanswered first, set aside hidden");
assert.deepEqual(shownAdvice(adviceOf(row), true).map((x) => x.id), ["c", "b", "a"]);
const next = withStatus(row, "c", "want", "now");
assert.equal(next.items[2].status, "want");
assert.equal(next.read_to, "x", "nothing else in the worker's row is changed");
assert.equal(row.items[2].status, "zzz", "the row held by the page is not mutated");
assert.equal(withStatus(row, "gone", "want", "now"), null);
assert.equal(withStatus(row, "a", "approved", "now"), null);
assert.equal(safeUrl("javascript:alert(1)"), "");
assert.equal(safeUrl("https://www.threads.com/@a/post/b"), "https://www.threads.com/@a/post/b");
console.log("expert advice: 11 passed");
