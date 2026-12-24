/* Approve with risk on the page (src/lib/complianceBm.js words, src/lib/compliance.js risksOf / acceptRisk). The flags themselves are the
   cases both scanners run (rules/cases.json). Run: node factCheck.test.mjs */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { flagWords } from "./src/lib/complianceBm.js";

const src = readFileSync(new URL("./src/lib/compliance.js", import.meta.url), "utf8");
const pick = (name) => { const i = src.indexOf(`export function ${name}(`); return src.slice(i, src.indexOf("\n}\n", i) + 2).replace("export ", ""); };
const { risksOf, acceptRisk } = new Function(`${pick("risksOf")}\n${pick("acceptRisk")}\nreturn { risksOf, acceptRisk };`)();

assert.deepEqual(risksOf([{ hard: false }, { hard: true, risk: true, fact: "Had 3%" }]), ["Had 3%"]);
assert.deepEqual(risksOf([{ hard: true, risk: true, fact: "Had 3%" }, { hard: true }]), [], "any other blocker still stops the approval");
assert.deepEqual(risksOf([]), []);
const old = { key: "k", items: [1], accepted: [{ words: "a", by: "page", at: "1" }] };
const got = acceptRisk(old, ["a", "b"], "page", "2");
assert.deepEqual(got.accepted.map((x) => [x.words, x.at]), [["a", "2"], ["b", "2"]]);
assert.equal(got.key, "k"); assert.equal(old.accepted.length, 1, "the row the page holds is not changed");
const bm = flagWords({ where: "Fact check", msg: '"Had 3%": Sumber kata 2%. The source says: "maximum 2%" (approved with risk by you)' }, "bm");
assert.deepEqual(bm, { where: "Semakan fakta", msg: '"Had 3%": Sumber kata 2%. Sumber kata: "maximum 2%" (anda luluskan dengan risiko)' });
const ed = readFileSync(new URL("./src/components/PostEditor.jsx", import.meta.url), "utf8");
const rv = readFileSync(new URL("./src/lib/postReview.js", import.meta.url), "utf8");
assert.ok(/data-approve-risk-yes/.test(ed) && /approve\(true\)/.test(ed) && /blocking === hard \? risksOf\(flags\) : \[\]/.test(rv), "two presses, and only when nothing else blocks");
console.log("fact check: 9 passed");
