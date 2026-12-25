import assert from "node:assert/strict";
import { MAX_OWN, addWords, cleanWord, leadConfig, removeWord, wordRows } from "./src/lib/leadWords.js";

assert.equal(cleanWord("  #Sijil   Halal, "), "sijil halal");
assert.equal(cleanWord("bad;word"), "");
assert.equal(cleanWord("x"), "");
assert.equal(cleanWord("a".repeat(41)), "");
assert.deepEqual(leadConfig(undefined), { words: [], off: [], points: "", reply: "", auto: true });

const state = { words: [{ w: "sijil halal", from: "first" }, { w: "npra", from: "first" }, { w: "lesen kafe", from: "auto" }], stats: { npra: { opens: 3, judged: 9, leads: 1 } } };
const got = addWords({ words: ["sabun"], off: ["npra"] }, state, "Kos Lesen, sijil halal\nnpra, bad;word");
assert.deepEqual(got.value.words, ["sabun", "kos lesen"]);                         // known ones are not doubled
assert.deepEqual(got.value.off, []);                                              // a word taken out before comes back
assert.deepEqual([got.added, got.refused], [["kos lesen", "npra"], ["bad;word"]]);
assert.equal(addWords({}, state, Array.from({ length: 50 }, (_, i) => `kata ${i}`).join(",")).value.words.length, MAX_OWN);

const rows = wordRows(got.value, state);
assert.deepEqual(rows.map((r) => [r.w, r.from]), [["sabun", "own"], ["kos lesen", "own"], ["sijil halal", "first"], ["npra", "first"], ["lesen kafe", "auto"]]);
assert.deepEqual(rows[3], { w: "npra", from: "first", judged: 9, leads: 1, read: true });
assert.ok(!wordRows({ auto: false }, state).some((r) => r.from === "auto"));
const less = removeWord(got.value, "kos lesen");
assert.ok(!less.words.includes("kos lesen") && less.off.includes("kos lesen") && !wordRows(less, state).some((r) => r.w === "kos lesen"));
console.log("leadWords ok");
