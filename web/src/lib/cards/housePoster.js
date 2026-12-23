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
/* The three house themes (Wan, 23 Dec 2026: "create 3 design theme same like carousel"): the veil over the front photo is each Canva
   template's own (teal #00585C, green #064329, charcoal #12211C), the inside stays the carousels' pale paper. */
export const THEMES = {
  teal: { veil: "0,88,92", ink: "#064329", accent: "#008080", deep: "#00585C", soft: "#E3EFEE" },
  green: { veil: "6,67,41", ink: "#064329", accent: "#0A6B45", deep: "#064329", soft: "#E4EEE7" },
  black: { veil: "18,33,28", ink: "#12211C", accent: "#008080", deep: "#12211C", soft: "#E6E9E8" },
};
const GOLD = "#F6CEA0";
const BAND = "#008080";
/** Whose artwork it is. LinkedIn is Wan's own byline as a chemist (Wan, 23 Dec 2026: "footer have my identity Ts.ChM Muhammad Ridzuan
 *  with linkedn logo only"): his name and the LinkedIn mark, never a ws.regulab logo, handle or website. */
export const LINKEDIN_NAME = "Ts.ChM Muhammad Ridzuan";
const LINKEDIN_MARK = '<svg class="in" viewBox="0 0 24 24"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/></svg>';
const OK = /^(✓|✔|ya\b|yes\b|boleh|dibenarkan|allowed|permitted|patuh|lulus|wajib|required)/i;
const BAD = /^(✗|✘|x\b|tidak|tak\b|dilarang|banned|prohibited|not allowed|gagal|haram|no\b(?!\.))/i;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const one = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
/** Words with `*key word*` shown in the accent; the asterisks are never printed. */
const rich = (s) => esc(one(s)).replace(/\*([^*]+)\*/g, "<em>$1</em>").replace(/\*/g, "")
  .replace(/(^|[\s>(])((?:[^\s<>-]{1,9}-){1,2}[^\s<>-]{1,9})(?=$|[\s<).,:;?!])/g, '$1<span class="nb">$2</span>');       // "ke-343" stays whole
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

/** Bullets for a carousel page: its facts in no order, so no numbers. */
const dotsHtml = (points) => `<ul>${points.map((p) => { const [a, b] = pair(p); return `<li>${b ? `<h2>${rich(a)}</h2><p>${rich(b)}</p>` : `<p class="lone">${rich(a)}</p>`}</li>`; }).join("")}</ul>`;

function styles(T, assets) {
  const font = (family, file, weight = "400", style = "normal") => `@font-face{font-family:"${family}";src:url("${assets}fonts/${file}") format("woff2");`
    + `font-weight:${weight};font-style:${style};font-display:block}`;
  return `${font("Pf", "PlayfairDisplay-italic-latin.woff2", "400 900", "italic")}${font("Mo", "Montserrat-latin.woff2", "100 900")}`
    + `${font("In", "InstrumentSans-latin-f587e727.woff2", "400 700")}
*{box-sizing:border-box;margin:0;padding:0}
html{--k:1;--t:1}
body{width:${SIZE[0]}px;height:${SIZE[1]}px;overflow:hidden;background:#F2F2F4;color:#1B2320;font-family:In,Mo,sans-serif;position:relative}
.sheet{position:absolute;inset:0 0 57px;display:flex;flex-direction:column}
.top{display:flex;justify-content:space-between;align-items:flex-start;padding:52px 60px 0;min-height:98px}
.logo{width:282px;height:auto}
.pg{font:500 19px/1.2 Mo;letter-spacing:.18em;color:#4A5652;margin-left:auto;padding-top:14px}
.rule{height:2px;background:#C9CDCC;margin:0 60px}
.eb{font:700 26px/1.25 Mo;letter-spacing:.22em;text-transform:uppercase;color:${T.accent}}
h1{font:italic 500 calc(78px*var(--t))/1.12 Pf;letter-spacing:-.01em;color:${T.ink};margin-top:14px;text-wrap:balance}
h1 em{color:${T.accent};font-style:italic}
.dash{width:78px;height:3px;background:${T.accent};margin-top:24px}
.lead{font:400 calc(31px*var(--k))/1.36 In;color:#3C4743;margin-top:20px;text-wrap:pretty}
/* a front: the photograph under the theme's veil, white words */
.front{position:relative;color:#fff;background:rgb(${T.veil});overflow:hidden;isolation:isolate}
.front .ph{position:absolute;inset:0;z-index:-1;background-size:cover;background-position:center;filter:saturate(.85)}
.front .ph:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(${T.veil},.84),rgba(${T.veil},.92))}
.front .logo{filter:brightness(0) invert(1)}
.front h1,.front .lead{color:#fff}.front .lead{opacity:.94}.front h1 em{color:${GOLD}}
.front .eb,.front .pg{color:#DCEFEC}.front .dash{background:rgba(255,255,255,.85)}
.head{padding:0 60px 40px}
.front .head{padding-top:14px}.front .logo+.pg{padding-top:10px}.front .head.lg{padding-top:42px}
.whole{flex:1;display:flex;flex-direction:column}
.whole .mid{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:0 84px 60px}
.whole h1{font-size:calc(116px*var(--t));margin-top:30px}.whole .dash{margin-top:44px}.whole .lead{font-size:36px;margin-top:36px}
.whole .cite{padding:0 60px 40px;font:400 21px/1.4 In;color:#DCEFEC;text-align:center}.whole .cite b{color:#fff}
.inner{flex:1;min-height:0;display:flex;flex-direction:column;padding:0 60px}
.page .inner{padding-top:34px}
.num{font:italic 500 150px/1 Pf;color:${T.accent};font-feature-settings:"lnum";margin-bottom:26px}
#body{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;padding:28px 0 26px}
.page #body.plain{justify-content:flex-start;padding-top:44px}
em{font-style:normal;color:${T.accent}}.nb{white-space:nowrap}
h2{font:700 calc(32px*var(--k))/1.24 In;color:${T.ink};text-wrap:balance}
p{font:400 calc(28px*var(--k))/1.36 In;color:#3C4743;margin-top:6px;text-wrap:pretty}
svg{display:block;fill:none;stroke:currentColor;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}
table{width:100%;border-collapse:separate;border-spacing:0;border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 0 0 2px ${T.deep}}
thead th{background:${T.deep};color:#fff;font:700 calc(27px*var(--k))/1.2 In;padding:calc(24px*var(--k)) 22px;text-align:left}
thead th em{color:#fff}
tbody th{font:700 calc(28px*var(--k))/1.24 In;color:${T.ink};text-align:left;padding:calc(26px*var(--k)) 22px;width:32%;background:${T.soft}}
td{font-size:calc(28px*var(--k));line-height:1.28;padding:calc(26px*var(--k)) 22px;border-left:2px solid #E3E6E5;vertical-align:middle}
tbody tr+tr>*{border-top:2px solid #DDE2E0}
td span{display:flex;align-items:center;gap:14px}td span.nb{display:inline}td b{font-weight:500}td.ok b,td.bad b{font-weight:700}
td i{flex:none;width:calc(38px*var(--k));height:calc(38px*var(--k));border-radius:50%;padding:7px;color:#fff;background:#008080}
td i svg{stroke-width:4}td.bad i{background:#C0392B}td.ok b{color:#005E5E}td.bad b{color:#A32B1E}
ol,ul{list-style:none;display:flex;flex-direction:column}
ol li{display:grid;grid-template-columns:calc(118px*var(--k)) 1fr;gap:28px;align-items:center;padding:calc(24px*var(--k)) 0;border-top:2px solid #D3D8D6}
ol li:first-child{border-top:0}
li .n{font:italic 500 calc(92px*var(--k))/1 Pf;color:${T.accent};font-feature-settings:"lnum"}
ul{gap:calc(26px*var(--k))}
ul li{padding-left:44px;position:relative}ul li:before{content:"";position:absolute;left:0;top:calc(19px*var(--k));width:26px;height:4px;border-radius:2px;background:${T.accent}}
ul p.lone{margin:0;font-size:calc(31px*var(--k));color:#1F2A26}
.steps{display:flex;flex-direction:column;align-items:stretch}
.step{display:grid;grid-template-columns:calc(66px*var(--k)) 1fr;gap:26px;align-items:center;background:#fff;border:2.5px solid ${T.deep};border-radius:18px;padding:calc(22px*var(--k)) 28px}
.step .n{width:calc(66px*var(--k));height:calc(66px*var(--k));border-radius:50%;background:${T.accent};color:#fff;display:grid;place-items:center;font:700 calc(32px*var(--k))/1 Mo}
.step.last{background:${T.deep}}.step.last h2,.step.last p,.step.last em{color:#fff}
.steps .arrow{width:calc(38px*var(--k));height:calc(44px*var(--k));margin:3px auto;color:${T.deep}}
.ask{display:grid;grid-template-columns:1fr calc(56px*var(--k)) 1fr;row-gap:calc(22px*var(--k));column-gap:14px;align-items:stretch}
.ask .q,.ask .a{border-radius:18px;padding:calc(28px*var(--k)) 28px;display:flex;align-items:center;min-height:calc(132px*var(--k))}
.ask .q{background:#fff;border:2.5px solid ${T.deep}}
.ask .a h2,.ask .a em{color:#fff}.ask .a{background:#008080}.ask .t1{background:#E9AE27}.ask .t1 h2,.ask .t1 em{color:#1C1917}.ask .t2{background:${T.ink}}
.ask .arrow{align-self:center;color:${T.deep}}
.foot{border-top:2px solid #C9CDCC;padding:18px 0 28px;display:flex;flex-direction:column;gap:8px}
.foot div{font:400 21px/1.36 In;color:#56625D}
.foot b{color:${T.ink};font-weight:700}
.band{position:absolute;left:0;bottom:0;width:${SIZE[0]}px;height:57px;background:${BAND}}
.me{display:flex;align-items:center;justify-content:center;gap:15px;color:#fff;font:700 26px/1 Mo;letter-spacing:.01em}
.me .in{width:31px;height:31px;fill:#fff;stroke:none}`;
}

/** One picture of the house set as a whole HTML page. `kind`:
 *    poster  a front block (photo, veil, title, lead) over its table, list or flow: the single picture of a post
 *    cover   a front, whole: the eyebrow and the title
 *    page    an inside page: `n` its number, then the title, the lead and the body
 *    last    a front, whole: the takeaway, with the source under it
 *  `ground` is the photograph as a data address ("" = the flat veil). `assets` and `footer` are where the files are served from. */
export function pageHtml(slide, { kind = "poster", theme = "teal", stream = "regulab", eyebrow = "", source = "", ground = "", n = 0, pager = null,
  assets = "/cards/", footer = "/house-footer.png", sourceWord = "Sumber" } = {}) {
  const T = THEMES[theme] || THEMES.teal, reg = stream !== "linkedin", s = slide || {};
  const points = (Array.isArray(s.points) ? s.points : []).map(one).filter(Boolean);
  const named = LAYOUTS.includes(s.layout), layout = kind === "page" && !named ? "" : layoutOf({ ...s, points });
  const body = !points.length ? "" : layout === "table" ? tableHtml(points) : layout === "flow" ? flowHtml(points) : layout ? listHtml(points) : dotsHtml(points);
  const label = one(eyebrow || s.eyebrow), eb = label ? `<div class="eb">${rich(label)}</div>` : "";
  const pg = pager && pager[1] > 1 ? `<div class="pg">${pager.map((x) => String(x).padStart(2, "0")).join(" / ")}</div>` : "";
  const logo = reg ? `<img class="logo" src="${assets}logo-line.png" alt="">` : "";
  const lead = one(s.lead) ? `<div class="lead">${rich(s.lead)}</div>` : "";
  const def = one(s.foot), dm = def.match(/^([^:]{3,14}):\s*(.+)$/);
  const cite = one(source) ? `<b>${esc(sourceWord)}:</b> ${esc(one(source))}` : "";
  const feet = [def ? `<div>${dm ? `<b>${esc(dm[1])}:</b> ${rich(dm[2])}` : rich(def)}</div>` : "", cite && kind !== "cover" ? `<div class="src">${cite}</div>` : ""].filter(Boolean).join("");
  const photo = /^data:image\//.test(ground) ? `<div class="ph" style="background-image:url('${ground}')"></div>` : "";
  const title = `<h1>${rich(s.title)}</h1><div class="dash"></div>`;
  let sheet;
  if (kind === "cover" || kind === "last") {
    sheet = `<div class="front whole">${photo}<div class="top">${logo}${pg}</div><div class="mid">${eb}${title}${lead}${kind === "last" && !lead && points[0] ? `<div class="lead">${rich(points[0])}</div>` : ""}</div>`
      + `${kind === "last" && cite ? `<div class="cite">${cite}</div>` : ""}</div>`;
  } else if (kind === "page") {
    sheet = `<div class="page inner-wrap" style="display:contents"><div class="top">${logo || eb}${pg}</div><div class="rule"></div><div class="inner" style="padding-top:34px">`
      + `<div>${logo ? eb : ""}${n && !layout ? `<div class="num">${String(n).padStart(2, "0")}</div>` : ""}${title}${lead}</div><div id="body" class="${layout ? "" : "plain"}" ${layout ? "" : 'style="justify-content:flex-start;padding-top:44px"'}>${body}</div>`
      + `${feet ? `<div class="foot">${feet}</div>` : ""}</div></div>`;
  } else {
    sheet = `<div class="front">${photo}<div class="top">${logo || eb}${pg}</div><div class="head${logo ? " lg" : ""}">${logo ? eb : ""}${title}${lead}</div></div>`
      + `<div class="inner"><div id="body">${body}</div>${feet ? `<div class="foot">${feet}</div>` : ""}</div>`;
  }
  const band = reg ? `<img class="band" src="${footer}" alt="">` : `<div class="band me">${LINKEDIN_MARK}<span>${esc(LINKEDIN_NAME)}</span></div>`;
  return `<!doctype html><html><head><meta charset="utf-8"><style>${styles(T, assets)}</style></head><body data-kind="${kind}" data-layout="${layout}"><div class="sheet">${sheet}</div>${band}</body></html>`;
}

export const posterHtml = (slide, opts = {}) => pageHtml(slide, { ...opts, kind: "poster" });

/** Runs INSIDE the page once its fonts are in: the title down to a few lines, then the body as large as the room allows.
 *  Returns {ok, scale, why}; never cuts a word. */
export function fit() {
  const root = document.documentElement, q = (s) => document.querySelector(s);
  const h1 = q("h1"), body = q("#body"), inner = body && body.firstElementChild, whole = q(".whole .mid");
  const lines = () => Math.round(h1.getBoundingClientRect().height / parseFloat(getComputedStyle(h1).lineHeight));
  const wide = () => [...document.querySelectorAll("h1,h2,p,td b,th,.lead,.eb")].some((el) => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline")
    || Boolean(inner && inner.scrollWidth > body.clientWidth + 1);
  const why = "the picture has more words than it can hold";
  let t = 1;
  const set = () => root.style.setProperty("--t", t.toFixed(2));
  if (whole) {
    for (; t > 0.5 && (lines() > 4 || wide() || whole.scrollHeight > whole.clientHeight + 1); t -= 0.04) set();
    const ok = !wide() && whole.scrollHeight <= whole.clientHeight + 1;
    return { ok, scale: Number(t.toFixed(2)), why: ok ? "" : why };
  }
  for (; t > 0.62 && lines() > (t > 0.8 ? 2 : 3); t -= 0.04) set();
  if (!inner) return { ok: !wide(), scale: 1, why: wide() ? why : "" };
  const pad = body.classList.contains("plain") ? 60 : 54;
  let ok = false, k = 1.34;
  for (; k >= 0.7; k -= 0.02) {
    root.style.setProperty("--k", k.toFixed(2));
    if (inner.getBoundingClientRect().height <= body.clientHeight - pad && !wide()) { ok = true; break; }
  }
  return { ok, scale: Number(k.toFixed(2)), why: ok ? "" : why };
}
