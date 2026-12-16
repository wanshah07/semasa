import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { BUILTIN_LOOKS, DEFAULT_LOOK, POSTER_START_LOOK, hide, hiddenOf, offered, restore, startLook } from "./src/lib/lookChoice.js";
import { LOOKS } from "./src/lib/cards/studio.js";

// the built-in list is the page's own LOOKS, the same names the worker knows
assert.deepEqual(LOOKS.map((l) => l.k), BUILTIN_LOOKS);
assert.equal(DEFAULT_LOOK, "teal", "Teal is the house style (Wan, 16 Dec 2026)"); assert.equal(BUILTIN_LOOKS[0], "teal"); assert.deepEqual(BUILTIN_LOOKS.slice(1, 4), ["green", "black", "journal"]); assert.equal(POSTER_START_LOOK, "teal", "a single card is the Canva fact card (Wan, 16 Dec 2026)");
assert.match(readFileSync(new URL("../backend/semasa/ideas.py", import.meta.url), "utf8"), /DEFAULT_LOOK = "teal"/, "the worker's default is the page's");

// hiding: any built-in can go (Semasa and Grid too), it is only hidden, and it comes back
let h = hide([], "classic"); h = hide(h, "grid");
assert.deepEqual(h, ["classic", "grid"]);
assert.deepEqual(offered(LOOKS, h).map((l) => l.k), ["teal", "green", "black", "journal", "hand", "marker", "torn", "block", "neon", "deck", "chalk", "metro", "strip", "era", "photo", "image"]);
assert.deepEqual(restore(h, "classic"), ["grid"]);
assert.deepEqual(hide(h, "grid"), h, "hiding twice changes nothing");
assert.deepEqual(hide([], "nonsense"), [], "an unknown name is ignored");

// the picker is never empty: the last design left cannot be hidden
let all = []; for (const k of BUILTIN_LOOKS.filter((x) => x !== "teal")) all = hide(all, k);
assert.deepEqual(hide(all, "teal"), all);
assert.equal(offered(LOOKS, BUILTIN_LOOKS).length, LOOKS.length, "a list that hides everything shows everything");

// stored junk is cleaned, not trusted
assert.deepEqual(hiddenOf(["grid", "x", 3, null]), ["grid"]); assert.deepEqual(hiddenOf("grid"), []); assert.deepEqual(hiddenOf(undefined), []);

// a new post starts on: the default saved design, else Image, else the first look still offered
assert.equal(startLook({}), "teal", "a new carousel starts on the teal house style");
assert.equal(startLook({ carousel: false }), "teal", "a poster or card starts on the Canva fact card in Teal (Wan, 16 Dec 2026)");
assert.equal(startLook({ designs: [{ id: "ab12" }], defaultId: "ab12" }), "d:ab12");
assert.equal(startLook({ designs: [{ id: "ab12" }], defaultId: "gone" }), "teal", "a default that no longer exists is ignored");
assert.equal(startLook({ hidden: ["teal"] }), "green", "teal hidden: the next house style");
assert.equal(startLook({ hidden: ["teal", "green", "black", "journal"] }), "classic");
assert.equal(startLook({ hidden: ["teal", "green", "black", "journal", "classic", "grid"] }), "hand");
assert.equal(startLook({ hidden: ["teal"], carousel: false }), "green", "a poster never lands on Diari when Teal is hidden: the next house style");

// the picker offers the remove and restore controls, and the context saves into the existing default_design row (no SQL)
const picker = readFileSync(new URL("./src/components/LookPicker.jsx", import.meta.url), "utf8");
assert.ok(picker.includes("data-remove-look") && picker.includes("data-hidden-looks"));
const app = readFileSync(new URL("./src/App.jsx", import.meta.url), "utf8");
assert.ok(/setHiddenLooks:[^\n]*save\("default_design"/.test(app) && app.includes("delete next.id"), "setDefault keeps the hidden list, hiding keeps the default id");
console.log("lookChoice: ok");
