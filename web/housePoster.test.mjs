/* The house poster's page (src/lib/cards/housePoster.js): which body it draws and what it prints. Run: node housePoster.test.mjs */
import assert from "node:assert/strict";
import { layoutOf, posterHtml } from "./src/lib/cards/housePoster.js";
import { readFileSync } from "node:fs";

let n = 0;
const t = (name, fn) => { fn(); n++; console.log("ok -", name); };
const table = ["Perkara | Krim | Serum", "Boleh dijual | Ya | Tidak", "Had | 2% | 1%"];

t("the writer's layout is kept by the slide shape both sides share", () => {
  const js = readFileSync(new URL("./src/lib/compliance.js", import.meta.url), "utf8"), py = readFileSync(new URL("../backend/semasa/compliance.py", import.meta.url), "utf8");
  for (const src of [js, py]) assert.ok(src.includes("^(table|list|flow)$"));
  assert.ok(readFileSync(new URL("./src/components/SlidesEditor.jsx", import.meta.url), "utf8").includes('"layout"'), "the editor keeps it");
});
t("a table is a table only when every row has the head's columns; otherwise nothing is lost and it is a list", () => {
  assert.equal(layoutOf({ points: table, layout: "table" }), "table");
  assert.equal(layoutOf({ points: [...table, "baris rosak"], layout: "table" }), "list");
  assert.equal(layoutOf({ points: ["Satu", "Dua"], layout: "flow" }), "flow");
  assert.equal(layoutOf({ points: ["Satu", "Dua"] }), "list");
});
t("every word is printed, the marks are not", () => {
  const html = posterHtml({ title: "Boleh *jual* ke?", points: table, layout: "table", foot: "Definisi: Had = paras tertinggi" }, { source: "NPRA & <KKM>" });
  for (const w of ["Boleh <em>jual</em> ke?", "Krim", "Serum", "2%", "<b>Definisi:</b> Had = paras tertinggi",
    "NPRA &amp; &lt;KKM&gt;"]) assert.ok(html.includes(w), w);
  assert.ok(!html.includes("*") || !/\*jual\*/.test(html));
  assert.equal((html.match(/<td class="ok">/g) || []).length, 1);
  assert.equal((html.match(/<td class="bad">/g) || []).length, 1);
});
t("questions with answers are drawn as a decision; ordered steps with arrows between them", () => {
  assert.equal((posterHtml({ title: "a", layout: "flow", points: ["Ada meja? | Premis", "Tiada meja? | Produk"] }).match(/class="q"/g) || []).length, 2);
  const steps = posterHtml({ title: "a", layout: "flow", points: ["1. Beli | dulu", "Hantar", "Bayar"] });
  assert.equal((steps.match(/class="arrow"/g) || []).length, 2);
  assert.ok(steps.includes("<h2>Beli</h2>"), "a typed number is dropped: the poster prints its own");
});
t("LinkedIn carries no ws.regulab identity", () => {
  const html = posterHtml({ title: "a", points: ["b", "c"] }, { stream: "linkedin" });
  assert.ok(!html.includes('class="logo"') && !html.includes("house-footer"));
});
console.log(`${n} passed`);
