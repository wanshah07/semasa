/* Pre-publish checks, ported from ws.regulab Studio's scanInner. The patterns are in
   rules/compliance.json, shared with backend/semasa/compliance.py, so the badge shown here
   before Approve and the check the publisher runs before it sends are the same rules.
   rules/cases.json is run by both test suites (npm test / pytest). */
import RULES from "../../../rules/compliance.json";
import { definedIn, definedInCaption, stripDefinisi, used as glossaryUsed } from "./glossary.js";

const rx = (r) => new RegExp(r.re, (r.flags || "").includes("i") ? "i" : "");
// A call to action is a WARNING, never a block (Wan, 23 Nov 2026: "remove blocker"); see CTA below.
const HARD = RULES.hard.map((r) => [rx(r), r.label]);
const CTA = RULES.cta.map((r) => [rx(r), r.label]);
const SOFT = RULES.soft.map((r) => [rx(r), r.label]);
const SOCIAL_SRC = rx(RULES.social_src);
const AGGREGATOR = rx(RULES.aggregator);
const ANY_URL = rx(RULES.any_url);
const NOT_ENGLISH = rx(RULES.not_english);
const VAGUE = RULES.vague.phrases.map(rx);
const VAGUE_ANCHOR = rx(RULES.vague.anchor);
const VAGUE_AHEAD = Number(RULES.vague.ahead);
const VAGUE_FROM = String(RULES.vague.from);
const VAGUE_FIX = "Say exactly which, how many or from when: put the figure, the date or the entry number";
/** A caption as sentences: a full stop, ! ? or … followed by a space ends one, and so does a line break ("2.0%" does not).
    Mirrored exactly by sentences in backend/semasa/compliance.py. */
export const sentences = (text) => String(text ?? "").replace(/([.!?…])\s+/g, "$1\n").split("\n").map((s) => s.trim()).filter(Boolean);
/** The vague phrases in `units` (a caption's sentences, or a deck's slides) that nothing pins down: no figure, date, entry number
    or Annex in the same unit or the next VAGUE_AHEAD. One phrase per unit, each named once, in order. Wan, 16 Nov 2026: "make sure
    no vague content post". Mirrored exactly by vague_hits in backend/semasa/compliance.py. */
export function vagueHits(units) {
  const out = [];
  units.forEach((unit, i) => {
    for (const re of VAGUE) {
      const m = re.exec(unit);
      if (!m) continue;
      if (!VAGUE_ANCHOR.test(units.slice(i, i + 1 + VAGUE_AHEAD).join("\n"))) {
        const phrase = m[0].replace(/\s+/g, " ").trim().toLowerCase();
        if (!out.includes(phrase)) out.push(phrase);
      }
      break;
    }
  });
  return out;
}
/** A vague phrase blocks a post written on or after the day the rule arrived (rules/compliance.json vague.from) and only warns on
    an older one, so nothing approved before the rule is stopped by it. A post with no date yet is new. */
export function vagueBlocks(post) {
  return false;   // Wan, 21 Nov 2026: no word blocker; a vague phrase is a note on every platform
}
/** True when `text` reads as Bahasa Malaysia (a LinkedIn caption must not: rules/compliance.json `not_english`). */
export const readsMalay = (text) => NOT_ENGLISH.test(String(text || ""));
const DOW = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export const PLATFORMS = RULES.platforms;
export const BUILT_IN_INDO = RULES.indo;
export const LIMITS = RULES.limits;
export const DEFAULT_BRAND = RULES.brand;

function brandUrlRe(brand) {
  const parts = [RULES.brand_url_always];
  const host = String(brand.website || "").replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/.*$/, "").trim();
  if (host && !/kkmhalalconsultant/i.test(host)) parts.push(esc(host));
  return new RegExp("(" + parts.join("|") + ")", "i");
}

function brandMarkRe(brand) {
  const bits = ["website", "name", "handle", "tagline"].map((k) => brand[k])
    .filter((x) => typeof x === "string" && x.trim().length > 2)
    .map((x) => esc(x.trim().replace(/^www\./i, "")));
  return bits.length ? new RegExp("(?:www\\.)?(?:" + bits.join("|") + ")", "i") : null;
}

export function platformsFor(stream) { return RULES.platforms[stream] || RULES.platforms.regulab; }
/** A film goes to Instagram (a Reel), Facebook and TikTok only, never Threads or LinkedIn (Wan, 22 Nov 2026: "Make sure film and
    motion only for ig reel, facebook and tiktok"). TikTok is the per-post tick on top of Instagram. */
export const FILM_PLATFORMS = RULES.film_platforms || ["instagram", "facebook", "tiktok"];
export function filmPlatformsFor(stream) { return platformsFor(stream).filter((p) => FILM_PLATFORMS.includes(p)); }
/** The platforms THIS post goes to: the ones chosen (`channels`, a Motion film queued to some of them), else every platform
    of its stream. A name the stream does not have is ignored, and an empty choice means all. */
export function platformsOf(post) {
  const plats = platformsFor(post.stream || "regulab");
  const picked = Array.isArray(post.channels) ? plats.filter((p) => post.channels.includes(p)) : [];
  return picked.length ? picked : plats;
}
export function langOf(post) { return post.lang || RULES.default_lang[post.stream || "regulab"] || "bm"; }
/** Language is the OUTER key and platform the inner one: text[lang][plat]. */
export function textOf(post, plat, lang) { return String(((post.text || {})[lang] || {})[plat] || ""); }

export function dowOf(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!m) return null;
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).getUTCDay();
}

/** Wan's own list of Indonesian words to avoid (semasa_settings.bahasa.indo, edited in Tetapan):
    [[indo, bm]], lowercase, deduped, minus the built-in list. Mirrors tabung() in compliance.py. */
export function tabung(raw) {
  const out = [];
  const seen = new Set(RULES.indo);
  for (const e of Array.isArray(raw) ? raw : []) {
    const isObj = e && typeof e === "object";
    const indo = String((isObj ? e.indo : e) ?? "").replace(/\s+/g, " ").trim().toLowerCase();
    const bm = String((isObj ? e.bm : "") ?? "").trim();
    if (indo && !seen.has(indo)) { seen.add(indo); out.push([indo, bm]); }
  }
  return out;
}

const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Messages for every Indonesian word in `text`: the built-in list, then the tabung. */
export function indoHits(text, extra) {
  const low = String(text).toLowerCase();
  const words = low.match(/[a-z]+/g) || [];
  const msgs = RULES.indo.filter((w) => words.includes(w)).map((w) => `Bahasa Indonesia word "${w}"`);
  for (const [indo, bm] of extra) {
    const hit = /^[a-z]+$/.test(indo) ? words.includes(indo) : new RegExp(`(?<![a-z])${escRe(indo)}(?![a-z])`).test(low);
    if (hit) msgs.push(`Bahasa Indonesia word "${indo}" (tabung${bm ? `: write "${bm}")` : ")"}`);
  }
  return msgs;
}

export const MAX_PICTURES = RULES.max_pictures;       // what Facebook and Threads take on one post, every page counted
const MAX_POINTS = 5;                 // points on ONE slide; the number of slides has no limit (Wan, 9 Nov 2026)

/** [{title, points[]}]: the one shape the writer, this page, the renderer and the scan use.
    Mirrors normalise_slides in backend/semasa/compliance.py exactly. */
/** Length and cut in characters as Python counts them (code points): an emoji is one, never two. */
export const charLen = (t) => [...String(t ?? "")].length;

/** A Threads caption as its posts (Wan, 10 Nov 2026: a thread, not one post): the pieces between lines holding only `sep`. */
export const threadParts = (text, sep = "---") => String(text ?? "").split(new RegExp(`^[ \\t]*${sep.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}[ \\t]*$`, "m"))
  .map((p) => p.trim()).filter(Boolean);
const cut = (t, n) => { const a = [...t]; return a.length > n ? a.slice(0, n).join("") : t; };

export function normaliseSlides(raw) {
  const out = [];
  if (!Array.isArray(raw)) return out;
  for (let s of raw) {
    if (typeof s === "string") s = { title: s };
    if (!s || typeof s !== "object" || Array.isArray(s)) continue;
    const title = cut(String(s.title ?? "").trim(), 240);
    let pts = s.points;
    if (typeof pts === "string") pts = pts.split("\n");
    // a point is one line: the editor edits points as lines, so "a\nb" stored as one point reads as two there
    let points = (Array.isArray(pts) ? pts : []).flatMap((p) => String(p ?? "").split("\n")).map((p) => p.trim()).filter(Boolean)
      .map((p) => cut(p, 400)).slice(0, MAX_POINTS);
    const body = String(s.body ?? "").trim();
    if (body && !points.length) points = [cut(body, 400)];
    const extra = slideExtras(s);
    if (title || points.length || SLIDE_WORD_KEYS.some((k) => extra[k]) || extra.ayat) out.push({ title, points, ...extra });
  }
  return out;
}

/* A slide's own design (Studio's per-slide editor, brought over 27 Sep 2026): the words each design draws besides the
   headline and the points, and how it is drawn. Kept only when set, in this order, so a slide written before these
   existed compares equal to itself. Mirrored exactly by slide_extras in backend/semasa/compliance.py. */
// `foot` is the small definition note under the words ("Definisi: PIF = ..."; glossary.js), `footnote` the source line.
export const SLIDE_WORDS = { lead: 400, eyebrow: 80, chip: 60, note: 240, footnote: 300, foot: 300 };
const SLIDE_WORD_KEYS = Object.keys(SLIDE_WORDS);
const SLIDE_STYLE = {
  // one letter per card family: grid, era, photo, image, hand, and the four poster looks (marker, torn, block, neon)
  template: /^[gepihmtbndklswfx]_[a-z]{2,8}$/,
  scrim: /^(none|light|medium|heavy)$/,
  bg: /^(none|post_image|lib:g_[a-z0-9]{2,30}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/,
  mascot: /^(none|[a-z]{2,20})$/,
  // typography and the character's placement (Wan, 3 Oct 2026); 100% is the default and is never stored
  type_size: /^(60|70|80|90|110|120)$/,
  font: /^(sans|round|hand)$/,
  mascot_pos: /^(bl|bc|br)$/,
  mascot_size: /^(60|80|130|160)$/,
  layout: /^(table|list|flow)$/,          // the body of the house poster (cards/housePoster.js, 23 Dec 2026)
};
/** Speaker photos for the event poster (Wan, 4 Oct 2026): up to six, comma-joined in the order of the slide's points, each a file
    uploaded to the reference bucket as "ref:<user id>/<file>" or empty. Mirrored exactly by photo_tokens in compliance.py. */
const PHOTO_TOKEN = /^ref:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\/[\w.-]{1,120}$/;
export const MAX_PHOTOS = 6;
export function photoTokens(raw) {
  const parts = (Array.isArray(raw) ? raw : String(raw ?? "").split(",")).map((x) => String(x ?? "").trim()).slice(0, MAX_PHOTOS);
  const toks = parts.map((x) => (PHOTO_TOKEN.test(x) ? x : ""));
  while (toks.length && !toks[toks.length - 1]) toks.pop();
  return toks;
}
export function slideExtras(s) {
  const out = {};
  for (const [k, cap] of Object.entries(SLIDE_WORDS)) {
    const v = cut(String(s[k] ?? "").trim(), cap);
    if (v) out[k] = v;
  }
  for (const [k, rx] of Object.entries(SLIDE_STYLE)) {
    const v = String(s[k] ?? "").trim();
    if (v && rx.test(v)) out[k] = v;
  }
  const toks = photoTokens(s.photos);
  if (toks.some(Boolean)) out.photos = toks.join(",");
  Object.assign(out, ayatExtras(s));
  return out;
}

/* AYAT AL-QURAN ON A SLIDE (Wan, 16 Nov 2026). A slide names a verse by surah:ayat in `ayat`; the Arabic (`ayat_ar`), the
   translation (`ayat_tr`) and the translation's edition and source (`ayat_ed`) are fetched from a published source by
   src/lib/quran.js or backend/semasa/quran.py, never typed; `ayat_ok` is Wan's tick that he checked the verse fits (a warning only since 4 Dec 2026, no longer a block).
   `ayat_label` ("Al-Baqarah 2:168") is never taken from what was stored: it is worked out here from the reference, so the
   name on the card cannot disagree with the verse. Mirrors ayat_ref / ayat_label / ayat_extras in compliance.py exactly. */
export const QURAN = RULES.quran;
const AYAT_REF = /^(\d{1,3}):(\d{1,3})(?:-(\d{1,3}))?$/;
const AYAT_ED = /^[a-z]{2}\.[a-z]{2,20}@(alquran\.cloud|quran\.com)$/;
const AYAT_TEXT_CAP = 6000;
export const SAHKAN = /\[\s*SAHKAN\b[^\]\n]{0,200}\]?/i;       // an unresolved "to be verified" marker, in any field
export const ARABIC = /[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFC]/;
/** [surah, first ayat, last ayat] of a reference to ayat that exist, at most QURAN.max_span of them; else null. */
export function ayatRef(ref) {
  const m = AYAT_REF.exec(String(ref ?? "").trim());
  if (!m) return null;
  const surah = Number(m[1]), first = Number(m[2]), last = m[3] ? Number(m[3]) : first;
  if (!(surah >= 1 && surah <= QURAN.surahs.length)) return null;
  if (!(first >= 1 && first <= last && last <= QURAN.surahs[surah - 1][1]) || last - first + 1 > QURAN.max_span) return null;
  return [surah, first, last];
}
export function ayatLabel(ref) {
  const p = ayatRef(ref);
  if (!p) return "";
  const [surah, first, last] = p;
  return `${QURAN.surahs[surah - 1][0]} ${surah}:${first}` + (last !== first ? `-${last}` : "");
}
export const ayatEdition = (stream) => QURAN.editions[stream === "linkedin" ? "linkedin" : "regulab"];
export function ayatExtras(s) {
  const ref = String(s.ayat ?? "").trim();
  if (!AYAT_REF.test(ref)) return {};
  const out = { ayat: ref };
  for (const k of ["ayat_ar", "ayat_tr"]) {
    const v = cut(String(s[k] ?? "").trim(), AYAT_TEXT_CAP);
    if (v) out[k] = v;
  }
  const ed = String(s.ayat_ed ?? "").trim();
  if (AYAT_ED.test(ed)) out.ayat_ed = ed;
  if (String(s.ayat_ok ?? "").trim() === "1") out.ayat_ok = "1";
  const lab = ayatLabel(ref);
  if (lab) out.ayat_label = lab;
  return out;
}
/** Every word a slide can put on the picture, for the scan. */
export const slideText = (sl) => [sl.title || "", ...(sl.points || []), ...SLIDE_WORD_KEYS.map((k) => sl[k] || "")].join("\n");
/** The words a slide SAYS, without its definition note: what the glossary check reads for the terms the slide uses. */
export const slideBody = (sl) => [sl.title || "", ...(sl.points || []), ...SLIDE_WORD_KEYS.filter((k) => k !== "foot").map((k) => sl[k] || "")].join("\n");

export const EXPLAIN = (written) => `explain "${written}": add a footnote (Nota kaki)`;
/** The glossary terms `body` uses (as written) that nothing in `defined` explains. A warning only, never a block (Wan, 22 Nov 2026).
    Mirrors unexplained in backend/semasa/compliance.py. */
export const unexplained = (body, defined) => glossaryUsed(body).filter(([e]) => !defined.has(e.id)).map(([, w]) => w);

/** The words a drawn set was drawn from, without the hook slide the renderer puts in front (backend compliance.drawn_words). */
export const drawnWords = (raw) => (Array.isArray(raw) ? raw.filter((s) => !(s && typeof s === "object" && s.front_cover)) : []);

/** Comparable form of a slide list: equal keys mean the same words. */
export const slidesKey = (raw) => JSON.stringify(normaliseSlides(raw));

/** What the scan needs of one attached media row: its alt text and, for a drawn slide set, the words
    it was drawn from (the publisher builds the same entry: backend/semasa/publisher.py scan_entry). */
export const scanMedia = (m) => (m.mode === "slides"
  ? { alt: m.meta?.alt || "", pictures: (m.meta?.slide_urls || []).filter(Boolean).length, [m.meta?.design ? "artwork" : "slides"]: m.meta?.slides || [],
      ...(m.meta?.undrawn && !m.meta?.design ? { undrawn: true } : {}) }
  : { alt: m.meta?.alt || "", pictures: m.type !== "video" && m.generated_media_url ? 1 : 0 });

/** -> [{hard, where, msg}]. Any hard flag blocks Approve and blocks the send. */
/** Words only, one space between: how a checked statement is looked for in the post as it is now. */
export const factPlain = (t) => String(t ?? "").toLowerCase().replace(/[^\p{L}\p{N}\p{M}_]+/gu, " ").trim();

/** What the fact checker found (backend/semasa/fact_check.py), for the statements whose words are STILL in the post: rewriting the
 *  sentence clears it at once. A `risk` item stops the approval unless Wan accepted that very statement ("approve with risk",
 *  23 Dec 2026). Mirrors fact_flags in backend/semasa/compliance.py exactly. */
export function factFlags(post) {
  const fc = post.fact_check;
  const items = fc && typeof fc === "object" && Array.isArray(fc.items) ? fc.items : [];
  if (!items.length) return [];
  const lang = langOf(post);
  const said = [String(post.hook || ""), ...platformsFor(post.stream || "regulab").map((p) => textOf(post, p, lang)), ...normaliseSlides(post.slides).map(slideText),
    ...(post.media || []).filter((m) => m && typeof m === "object" && "artwork" in m).flatMap((m) => normaliseSlides(m.artwork).map(slideText))];
  const body = ` ${factPlain(said.join("\n"))} `;
  const accepted = new Set((Array.isArray(fc.accepted) ? fc.accepted : []).filter((a) => a && typeof a === "object").map((a) => factPlain(a.words)));
  const out = [];
  for (const it of items) {
    const words = it && typeof it === "object" && typeof it.words === "string" ? it.words : "";
    const key = factPlain(words);
    if (!key || !body.includes(` ${key} `)) continue;
    const risk = it.level === "risk", taken = accepted.has(key);
    let msg = `"${words}": ${(typeof it.why === "string" && it.why) || "not found in the source"}`;
    if (typeof it.quote === "string" && it.quote) msg += ` The source says: "${it.quote}"`;
    if (risk && taken) msg += " (approved with risk by you)";
    out.push({ hard: risk && !taken, where: "Fact check", msg, ...(risk && !taken ? { risk: true, fact: words } : {}) });
  }
  return out;
}

/** The statements Wan may approve with risk, when they are ALL that stops the approval; [] when anything else does. */
export function risksOf(flags) {
  const hard = (flags || []).filter((f) => f.hard);
  return hard.length && hard.every((f) => f.risk) ? hard.map((f) => f.fact) : [];
}

/** The check with these statements accepted: what the page saves with an approval "with risk" (fact_check.accept in the worker). */
export function acceptRisk(fc, words, by, at) {
  const kept = (Array.isArray(fc?.accepted) ? fc.accepted : []).filter((a) => a && typeof a === "object" && !words.includes(a.words));
  return { ...(fc || {}), accepted: [...kept, ...words.map((w) => ({ words: w, by, at }))].slice(-40) };
}

export function scan(post, brandIn = null, schedule = null, indoExtra = null) {
  const brand = { ...RULES.brand, ...(brandIn || {}) };
  const stream = post.stream || "regulab";
  const flags = [];
  const add = (hard, where, msg) => flags.push({ hard, where, msg });
  const extra = tabung(indoExtra);
  const lang = langOf(post);
  const burl = brandUrlRe(brand);
  const limits = RULES.limits[stream] || {};
  const vagueHard = vagueBlocks(post);

  for (const p of platformsOf(post)) {
    const where = `Caption (${p})`;
    const t = textOf(post, p, lang);
    if (!t) { add(true, where, "empty"); continue; }
    const lim = limits[p];
    if (lim && lim.parts) {
      // a thread: every post has the limit, and there are at most `parts` of them
      const posts = threadParts(t, lim.separator || "---");
      if (posts.length > lim.parts) add(true, where, `${posts.length} posts in the thread, over the ${lim.parts} limit`);
      posts.forEach((part, n) => { if (charLen(part) > lim.max) add(true, where, `post ${n + 1} of the thread is ${charLen(part)} chars, over the ${lim.max} limit`); });
    } else if (lim && charLen(t) > lim.max) add(true, where, `${charLen(t)} chars, over the ${lim.max} limit`);
    for (const [re, label] of HARD) if (re.test(t)) add(true, where, label);
    for (const [re, label] of CTA) if (re.test(t)) add(false, where, label);
    for (const [re, label] of SOFT) if (re.test(t)) add(false, where, label);
    if (SOCIAL_SRC.test(t)) add(true, where, "names a social source. Never say the idea came from Reddit, YouTube, a forum or a post.");
    for (const phrase of vagueHits(sentences(t))) add(vagueHard, where, `vague: "${phrase}". ${VAGUE_FIX} in that sentence or the two after it.`);
    const words = t.toLowerCase().match(/[a-z]+/g) || [];
    for (const msg of indoHits(t, extra)) add(true, where, msg);
    for (const [w, why] of RULES.indo_soft) if (words.includes(w)) add(false, where, why);
    if (burl.test(t)) add(true, where, "the ws.regulab website. The artwork footer already carries it.");
    else if (ANY_URL.test(t)) add(false, where, "a link. Naming the instrument usually reads better than pasting a URL.");
    if (/kepada\s+bapak/i.test(t)) add(false, where, "\"kepada bapak\" reads as Bahasa Indonesia");
    if (ARABIC.test(t)) add(false, where, "Arabic script in the caption. Semasa does not check it. Name a verse by surah and ayat (Al-Baqarah 2:168); the verse itself is drawn on its slide.");
    const tags = (t.match(/#\w+/g) || []).length;
    if (lim && tags > lim.hashtags) add(false, where, `${tags} hashtags, over the ${lim.hashtags} limit`);
    if (p === "linkedin" && t.trim().endsWith("?")) add(false, where, "ends with a question");
    for (const written of unexplained(stripDefinisi(t), definedInCaption(t))) add(false, where, EXPLAIN(written));
    if (stream === "linkedin") {
      const hit = t.match(AGGREGATOR);
      if (hit) add(true, where, `cites "${hit[0]}", a blog or news aggregator. On LinkedIn cite the instrument, not where you read it.`);
      const mark = brandMarkRe(brand);
      if (mark && mark.test(t)) add(true, where, "a ws.regulab mark on LinkedIn. That stream is Wan's own byline.");
      if (NOT_ENGLISH.test(t)) add(true, where, "reads as Bahasa Malaysia. The LinkedIn stream is English: write the caption in English.");
    }
  }

  const other = lang === "bm" ? "en" : "bm";
  for (const p of platformsOf(post)) {
    const t = textOf(post, p, other);
    if (!t) continue;
    const tag = other === "bm" ? "BM" : "EN";
    for (const [re, label] of [...HARD, ...CTA]) if (re.test(t)) add(false, `${tag} variant (${p})`, label);
    for (const msg of indoHits(t, extra)) add(false, `${tag} variant (${p})`, msg);
    for (const phrase of vagueHits(sentences(t))) add(false, `${tag} variant (${p})`, `vague: "${phrase}". ${VAGUE_FIX} in that sentence or the two after it.`);
  }

  // An unresolved [SAHKAN: ...] blocks wherever it sits (5 Dec 2026; mirrors compliance.py): six posts were scheduled with it
  // as their source line because nothing looked for it.
  const marked = [["Source", String(post.citation || "")]];
  for (const [lng, per] of Object.entries(post.text || {})) {
    if (per && typeof per === "object") for (const [p, v] of Object.entries(per)) if (["instagram", "facebook", "threads", "linkedin", "tiktok"].includes(p)) marked.push([`${p} caption (${lng})`, String(v || "")]);
  }
  normaliseSlides(post.slides).forEach((sl, i) => marked.push([`Slide ${i + 1}`, slideText(sl)]));
  for (const [where, t] of marked) {
    const m = t.match(SAHKAN);
    if (m) add(true, where, `unresolved marker "${m[0].slice(0, 80)}": supply what it asks for, or remove it`);
  }
  const cit = String(post.citation || "");
  const alts = (post.media || []).filter((m) => m && typeof m === "object").map((m) => String(m.alt || ""));
  for (const [where, t] of [["Source", cit], ...alts.map((a, i) => [`Picture ${i + 1} alt text`, a])]) {
    if (!t) continue;
    for (const [re, label] of CTA) if (re.test(t)) add(false, where, label);
    if (burl.test(t)) add(true, where, "the ws.regulab website");
    if (SOCIAL_SRC.test(t)) add(true, where, "names a social source. A post stands on the instrument, never on where the idea was spotted.");
    if (stream === "linkedin") {
      const hit = t.match(AGGREGATOR);
      if (hit) add(true, where, `cites "${hit[0]}", a blog or news aggregator. Cite the instrument.`);
      const mark = brandMarkRe(brand);
      if (mark && mark.test(t)) add(true, where, "a ws.regulab mark on LinkedIn");
    }
  }

  // Slides are artwork: judged like a caption, and what is DRAWN must be what is written.
  const captionDefined = new Set();
  for (const p of platformsOf(post)) for (const id of definedInCaption(textOf(post, p, lang))) captionDefined.add(id);
  const artwork = (items, label, explain = false) => items.forEach((sl, i) => {
    const where = `${label} ${i + 1}`;
    const t = slideText(sl);
    // a term the slide uses is explained by its own footnote or by the caption's Definisi line (a cover and a closing slide carry no
    // footnote, so the caption is where theirs goes)
    if (explain) for (const written of unexplained(slideBody(sl), new Set([...definedIn(sl.foot || ""), ...captionDefined]))) add(false, where, EXPLAIN(written));
    for (const [re, lab] of HARD) if (re.test(t)) add(true, where, lab);
    for (const [re, lab] of CTA) if (re.test(t)) add(false, where, lab);
    if (SOCIAL_SRC.test(t)) add(true, where, "names a social source. A post stands on the instrument, never on where the idea was spotted.");
    for (const msg of indoHits(t, extra)) add(true, where, msg);
    if (burl.test(t)) add(true, where, "the ws.regulab website. Only the artwork footer carries it.");
    if (stream === "linkedin") {
      const hit = t.match(AGGREGATOR);
      if (hit) add(true, where, `cites "${hit[0]}", a blog or news aggregator. Cite the instrument.`);
      const mark = brandMarkRe(brand);
      if (mark && mark.test(t)) add(true, where, "a ws.regulab mark on LinkedIn");
    }
    if (ARABIC.test(t)) add(false, where, "Arabic script typed on the slide. Semasa does not check it. Ayat al-Quran goes in the slide's Ayat field, which fetches the verse.");
    if (sl.ayat) {
      const lab = sl.ayat_label, want = ayatEdition(stream).id;
      if (!lab) add(true, where, `ayat "${sl.ayat}" does not exist (surah:ayat, at most ${QURAN.max_span} ayat). Correct the reference.`);
      else if (!(sl.ayat_ar && sl.ayat_tr && sl.ayat_ed)) add(true, where, `the words of ${lab} have not been fetched. Press Ambil ayat: a verse is never typed.`);
      else if (!String(sl.ayat_ed).startsWith(want + "@")) add(true, where, `${lab} carries another stream's translation. Press Ambil ayat again.`);
      else if (!sl.ayat_ok) add(false, where, `check ${lab}: read the verse and its translation, then tick that it fits this post.`);   // a warning, not a block (Wan, 4 Dec 2026)
    }
  });
  const slides = normaliseSlides(post.slides);
  artwork(slides, "Slide", true);
  // a vague line on a slide is pinned down on that slide or the next two (a cover may tease what slide 2 states exactly)
  for (const phrase of vagueHits(slides.map(slideText))) add(vagueHard, "Slides", `vague: "${phrase}". ${VAGUE_FIX} on that slide or the two after it.`);
  // A carousel has as many slides as its story needs: no minimum and no maximum (Wan, 9 Nov 2026: "make sure no limit or min
  // carousel slide"). What stays is the closing line. One slide is a single card and is not a carousel.
  if (slides.length > 1) {
    const last = slides[slides.length - 1];
    if (!(last.title || last.lead)) add(true, "Carousel", "write the closing line: one statement that leaves them curious. Not a question, not an ask.");
  }
  // A poster, card or carousel from the Design tab carries its own words: the same rules, but it is not a drawing
  // of this post's slides, so it is never compared with them.
  (post.media || []).forEach((m, k) => {
    if (m && typeof m === "object" && "artwork" in m) artwork(normaliseSlides(m.artwork), `Design ${k + 1}, slide`);
  });
  const drawn = (post.media || []).filter((m) => m && typeof m === "object" && "slides" in m);
  const key = slidesKey(slides);
  if (drawn.some((m) => m.undrawn || slidesKey(drawnWords(m.slides)) !== key))
    add(true, "Slides", "the slide pictures carry different words from the slides written here. Draw them again (Jana slaid) so what is sent is what was checked.");
  else if (slides.length && !drawn.length) add(false, "Slides", "written but not drawn yet. Only drawn slides are sent.");
  const pictures = (post.media || []).reduce((n, m) => n + (Number(m?.pictures) || 0), 0);
  if (stream !== "linkedin" && pictures > MAX_PICTURES)
    add(false, "Pictures", `${pictures} pictures, and Facebook and Threads take ${MAX_PICTURES} at most. Take a slide out and draw them again (Jana slaid).`);

  flags.push(...factFlags(post));
  if (stream === "regulab" && post.domain === "fatwa") {
    const body = textOf(post, "facebook", lang) + textOf(post, "instagram", lang);
    if (!/diwartakan/i.test(body)) add(true, "Post", "fatwa: gazette warning missing (diwartakan)");
  }
  if (stream === "regulab" && platformsOf(post).includes("instagram") && !(post.media || []).length)
    add(false, "Post", "instagram needs an image");
  if (stream === "regulab" && schedule && post.date && post.domain) {
    const dow = dowOf(post.date);
    const allow = dow === null ? null : schedule[String(dow)];
    if (allow && allow.length && !allow.includes(post.domain) && !(RULES.rota_any_day || []).includes(post.domain))
      add(false, "Rota", `${DOW[dow]} carries ${allow.join(" and ")}, and this is ${post.domain}. A note, not a block.`);
  }
  return flags;
}

export const hardCount = (flags) => flags.filter((f) => f.hard).length;

/** A sentence that asks for something or carries the ws.regulab website: never built onto the artwork. */
export function isPromo(sentence, brand = null) {
  const t = String(sentence || "");
  return brandUrlRe(brand || RULES.brand).test(t) || CTA.some(([re]) => re.test(t));
}

/** One click for Studio's "strip the ask": every sentence that asks for something or carries the ws.regulab website
    comes out of a caption; everything else, line breaks included, stays exactly as written. A regulator's link is
    only a warning, so it stays. Returns {text, removed: [sentences]}. */
export function stripPromo(caption, brand = null) {
  const removed = [];
  const lines = String(caption || "").split("\n").map((line) => {
    if (!isPromo(line, brand)) return line;
    const kept = line.split(/(?<=[.!?])\s+/).filter((s) => {
      if (isPromo(s, brand)) { removed.push(s.trim()); return false; }
      return true;
    });
    return kept.join(" ");
  });
  const text = lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  return { text, removed };
}
