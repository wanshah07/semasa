/* THE HOUSE POSTER (Wan, 23 Dec 2026: "do not use poster design as attached anymore, create poster that adapt logo and footer like
 * carousel, more aesthetic - have table comparison, numbering listing or flow (either one)").
 *
 * One 4:5 picture in the carousel's own frame: the logo top left over a thin rule, the teal letter-spaced label, the italic serif
 * title, and the teal footer band. Its body is exactly ONE of three things, named in the slide's `layout`:
 *   table  points: the head row "Perkara | col | col", then one row per point, 2 or 3 columns beside the item
 *   list   points: "Heading | detail", numbered in the order given (the detail is optional)
 *   flow   points: "Step | detail" joined by arrows; when every point asks a question ("Ada meja? | Skim premis") each is a
 *          question with its answer
 *
 * This file builds the page as HTML and nothing else: backend/semasa/house_poster.py draws it in the worker's Chrome. `fit` runs
 * inside that page: it makes the type as large as the words allow and says so when they cannot fit, never cutting a word. */

export const LAYOUTS = ["table", "list", "flow"];
export const SIZE = [1080, 1350];
export const THEMES = {
  teal: { ink: "#064329", accent: "#008080", deep: "#064329", soft: "#E3EFEE" },
  green: { ink: "#1F3D2B", accent: "#2F6B4A", deep: "#1F3D2B", soft: "#E5EEE7" },
  black: { ink: "#171717", accent: "#008080", deep: "#171717", soft: "#E8E8EA" },
};
const OK = /^(✓|✔|ya\b|yes\b|boleh|dibenarkan|allowed|patuh|lulus|wajib|required)/i;
const BAD = /^(✗|✘|x\b|tidak|tak\b|dilarang|banned|prohibited|not allowed|gagal|haram|no\b)/i;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const one = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
/** Words with `*key word*` shown in the accent; the asterisks are never printed. */
const rich = (s) => esc(one(s)).replace(/\*([^*]+)\*/g, "<em>$1</em>").replace(/\*/g, "");
const cells = (p) => String(p ?? "").split("|").map(one);
/** "Heading | detail", or the heading alone. A "1." the writer typed is dropped: the poster prints its own numbers. */
const pair = (p) => { const [a, ...b] = cells(p); return [a.replace(/^\d{1,2}[.)]\s+/, ""), b.join(" ").trim()]; };

/** The body a poster gets: the one its writer named when its points can carry it, else the one its points are shaped like. */
export function layoutOf(s) {
  const pts = (Array.isArray(s?.points) ? s.points : []).map(cells);
  const cols = pts[0]?.length || 0;
  const table = pts.length >= 3 && cols >= 2 && cols <= 4 && pts.every((r) => r.length === cols && r[0]);
  const want = LAYOUTS.includes(s?.layout) ? s.layout : "";
  if (table && (want === "table" || (!want && cols >= 3))) return "table";
  return want === "flow" && pts.length >= 2 ? "flow" : "list";
}

const mark = (t) => (BAD.test(t) ? "bad" : OK.test(t) ? "ok" : "");
const TICK = '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const CROSS = '<svg viewBox="0 0 24 24"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>';
const DOWN = '<svg viewBox="0 0 24 24"><path d="M12 3v17M5.5 13.5L12 20l6.5-6.5"/></svg>';
const RIGHT = '<svg viewBox="0 0 24 24"><path d="M3 12h17M13.5 5.5L20 12l-6.5 6.5"/></svg>';

function tableHtml(points) {
  const [head, ...rows] = points.map(cells);
  const n = head.length - 1;
  const cell = (t) => {
    const k = mark(t);
    return `<td class="${k}"><span>${k ? `<i>${k === "ok" ? TICK : CROSS}</i>` : ""}<b>${rich(t)}</b></span></td>`;
  };
  return `<table class="c${n}"><thead><tr><th>${rich(head[0])}</th>${head.slice(1).map((h) => `<th>${rich(h)}</th>`).join("")}</tr></thead>`
    + `<tbody>${rows.map((r) => `<tr><th>${rich(r[0])}</th>${r.slice(1).map(cell).join("")}</tr>`).join("")}</tbody></table>`;
}

function listHtml(points) {
  return `<ol>${points.map((p, i) => {
    const [a, b] = pair(p);
    return `<li><span class="n">${String(i + 1).padStart(2, "0")}</span><div><h2>${rich(a)}</h2>${b ? `<p>${rich(b)}</p>` : ""}</div></li>`;
  }).join("")}</ol>`;
}

function flowHtml(points) {
  const rows = points.map(pair);
  if (rows.every(([a, b]) => a.endsWith("?") && b)) {
    return `<div class="ask">${rows.map(([a, b], i) => `<div class="q"><h2>${rich(a)}</h2></div><div class="arrow">${RIGHT}</div>`
      + `<div class="a t${i % 3}"><h2>${rich(b)}</h2></div>`).join("")}</div>`;
  }
  return `<div class="steps">${rows.map(([a, b], i) => `${i ? `<div class="arrow">${DOWN}</div>` : ""}<div class="step${i === rows.length - 1 ? " last" : ""}">`
    + `<span class="n">${i + 1}</span><div><h2>${rich(a)}</h2>${b ? `<p>${rich(b)}</p>` : ""}</div></div>`).join("")}</div>`;
}

/** The whole page. `assets` is where /cards (fonts, logo) and `footer` where the footer band are served from. */
export function posterHtml(slide, { theme = "teal", stream = "regulab", eyebrow = "", source = "", assets = "/cards/", footer = "/house-footer.png",
  sourceWord = "Sumber" } = {}) {
  const T = THEMES[theme] || THEMES.teal, reg = stream !== "linkedin", s = slide || {};
  const points = (Array.isArray(s.points) ? s.points : []).map(one).filter(Boolean);
  const layout = layoutOf({ ...s, points });
  const body = layout === "table" ? tableHtml(points) : layout === "flow" ? flowHtml(points) : listHtml(points);
  const font = (family, file, weight = "400", style = "normal") => `@font-face{font-family:"${family}";src:url("${assets}fonts/${file}") format("woff2");`
    + `font-weight:${weight};font-style:${style};font-display:block}`;
  const css = `${font("Pf", "PlayfairDisplay-italic-latin.woff2", "400 900", "italic")}${font("Mo", "Montserrat-latin.woff2", "100 900")}`
    + `${font("In", "InstrumentSans-latin-f587e727.woff2", "400 700")}
*{box-sizing:border-box;margin:0;padding:0}
html{--k:1}
body{width:${SIZE[0]}px;height:${SIZE[1]}px;overflow:hidden;background:#F2F2F4;color:#1B2320;font-family:In,Mo,sans-serif;position:relative}
.logo{position:absolute;left:60px;top:52px;width:282px;height:auto}
.mark{position:absolute;right:-74px;top:176px;width:440px;opacity:.04}
.rule{position:absolute;left:60px;right:60px;top:150px;height:2px;background:#C9CDCC}
main{position:absolute;left:60px;right:60px;top:${reg ? 184 : 84}px;bottom:${57 + 30}px;display:flex;flex-direction:column}
.eb{font:700 26px/1.2 Mo;letter-spacing:.24em;text-transform:uppercase;color:${T.accent}}
h1{font:italic 500 calc(78px*var(--t,1))/1.1 Pf;letter-spacing:-.01em;color:${T.ink};margin-top:14px;text-wrap:balance}
h1 em{color:${T.accent};font-style:italic}
.dash{width:78px;height:3px;background:${T.accent};margin:24px 0 0}
.lead{font:400 calc(31px*var(--k))/1.36 In;color:#3C4743;margin-top:20px;text-wrap:pretty}
#body{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;padding:30px 0 26px}
em{font-style:normal;color:${T.accent}}
h2{font:700 calc(32px*var(--k))/1.24 In;color:${T.ink};text-wrap:balance}
p{font:400 calc(28px*var(--k))/1.36 In;color:#3C4743;margin-top:6px;text-wrap:pretty}
svg{display:block;fill:none;stroke:currentColor;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}
table{width:100%;border-collapse:separate;border-spacing:0;border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 0 0 2px ${T.deep}}
thead th{background:${T.deep};color:#fff;font:700 calc(27px*var(--k))/1.2 In;padding:calc(24px*var(--k)) 22px;text-align:left}
thead th em{color:#fff}
tbody th{font:700 calc(28px*var(--k))/1.24 In;color:${T.ink};text-align:left;padding:calc(26px*var(--k)) 22px;width:32%;background:${T.soft}}
td{font-size:calc(28px*var(--k));line-height:1.28;padding:calc(26px*var(--k)) 22px;border-left:2px solid #E3E6E5;vertical-align:middle}
tbody tr+tr>*{border-top:2px solid #DDE2E0}
td span{display:flex;align-items:center;gap:14px}td b{font-weight:500}td.ok b,td.bad b{font-weight:700}
td i{flex:none;width:calc(38px*var(--k));height:calc(38px*var(--k));border-radius:50%;padding:7px;color:#fff;background:#008080}
td i svg{stroke-width:4}td.bad i{background:#C0392B}td.ok b{color:#005E5E}td.bad b{color:#A32B1E}
ol{list-style:none;display:flex;flex-direction:column}
li{display:grid;grid-template-columns:calc(118px*var(--k)) 1fr;gap:28px;align-items:center;padding:calc(24px*var(--k)) 0;border-top:2px solid #D3D8D6}
li:first-child{border-top:0}
li .n{font:italic 500 calc(92px*var(--k))/1 Pf;color:${T.accent};font-feature-settings:"lnum"}
.steps{display:flex;flex-direction:column;align-items:stretch}
.step{display:grid;grid-template-columns:calc(66px*var(--k)) 1fr;gap:26px;align-items:center;background:#fff;border:2.5px solid ${T.deep};border-radius:18px;padding:calc(22px*var(--k)) 28px}
.step .n{width:calc(66px*var(--k));height:calc(66px*var(--k));border-radius:50%;background:${T.accent};color:#fff;display:grid;place-items:center;font:700 calc(32px*var(--k))/1 Mo}
.step.last{background:${T.deep}}.step.last h2,.step.last p,.step.last em{color:#fff}
.steps .arrow{width:calc(38px*var(--k));height:calc(44px*var(--k));margin:3px auto;color:${T.deep}}
.ask{display:grid;grid-template-columns:1fr calc(56px*var(--k)) 1fr;row-gap:calc(22px*var(--k));column-gap:14px;align-items:stretch}
.ask .q,.ask .a{border-radius:18px;padding:calc(28px*var(--k)) 28px;display:flex;align-items:center;min-height:calc(132px*var(--k))}
.ask .q{background:#fff;border:2.5px solid ${T.deep}}
.ask .a h2,.ask .a em{color:#fff}.ask .a{background:#008080}.ask .t1{background:#E9AE27}.ask .t1 h2,.ask .t1 em{color:#1C1917}.ask .t2{background:${T.deep}}
.ask .arrow{align-self:center;color:${T.deep}}
.foot{border-top:2px solid #C9CDCC;padding-top:18px;display:flex;flex-direction:column;gap:8px}
.foot div{font:400 21px/1.36 In;color:#56625D}
.foot b{color:${T.ink};font-weight:700}
.band{position:absolute;left:0;bottom:0;width:${SIZE[0]}px;height:57px;background:#008080}`;
  const def = one(s.foot), dm = def.match(/^([^:]{3,14}):\s*(.+)$/);
  const feet = [def ? `<div>${dm ? `<b>${esc(dm[1])}:</b> ${rich(dm[2])}` : rich(def)}</div>` : "",
    one(source) ? `<div class="src"><b>${esc(sourceWord)}:</b> ${esc(one(source))}</div>` : ""].filter(Boolean).join("");
  return `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body data-layout="${layout}">`
    + (reg ? `<img class="logo" src="${assets}logo-line.png" alt=""><div class="rule"></div><img class="mark" src="${assets}logo-mark.png" alt="">` : "")
    + `<main><div class="head">${one(eyebrow || s.eyebrow) ? `<div class="eb">${rich(eyebrow || s.eyebrow)}</div>` : ""}<h1>${rich(s.title)}</h1><div class="dash"></div>`
    + `${one(s.lead) ? `<div class="lead">${rich(s.lead)}</div>` : ""}</div><div id="body">${body}</div>${feet ? `<div class="foot">${feet}</div>` : ""}</main>`
    + (reg ? `<img class="band" src="${footer}" alt="">` : '<div class="band"></div>') + "</body></html>";
}

/** Runs INSIDE the page once its fonts are in: the title down to at most 3 lines, the source line to 2, then the body as large as
 *  the room allows. Returns {ok, scale, why}. */
export function fit() {
  const root = document.documentElement, q = (s) => document.querySelector(s);
  const h1 = q("h1"), body = q("#body"), inner = body.firstElementChild;
  const lines = (el) => Math.round(el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight));
  const wide = () => [...document.querySelectorAll("h1,h2,p,td b,th,.lead,.eb")].some((el) => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline")
    || inner.scrollWidth > body.clientWidth + 1;
  let t = 1;
  for (; t > 0.62 && (lines(h1) > (t > 0.8 ? 2 : 3)); t -= 0.04) root.style.setProperty("--t", t.toFixed(2));
  const pad = 56;
  let ok = false, k = 1.34;
  for (; k >= 0.7; k -= 0.02) {
    root.style.setProperty("--k", k.toFixed(2));
    if (inner.getBoundingClientRect().height <= body.clientHeight - pad && !wide()) { ok = true; break; }
  }
  return { ok, scale: Number(k.toFixed(2)), why: ok ? "" : "the poster has more words than it can hold" };
}
