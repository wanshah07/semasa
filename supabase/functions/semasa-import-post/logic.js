/* semasa-import-post: the pure half of the post intake (index.ts does the reading and the writing). Node runs this file in
   web/postImport.test.mjs, so nothing here touches Deno, fetch or a database.

   Wan, 22 Dec 2026: "make sure hermes nous poster will deliver same like yours" / "can you make hermes post same like semasa?".
   An outside agent (Nous Hermes) sends the FACTS and the official address they came from. Semasa does the rest exactly as for its
   own posts: its writer, the house format in Canva, the compliance check, the Telegram card, Wan's Approve. So the agent sends no
   caption and no picture: a post it wrote or drew itself is the thing that did not match. */
import { fail, publicHttpsUrl } from "../semasa-import-video/logic.js";

export const DOMAINS = ["kosmetik", "sains_kosmetik", "farmaseutikal", "makanan", "halal_my", "fatwa", "kajian_kes"];
export const FORMATS = ["carousel", "poster", "comic"];
export const MIN_FACTS = 200;                          // below this there is nothing to write a carousel from
export const MAX_FACTS = 3600;                         // what an idea can carry with its reference line (autofill.SUMMARY_MAX is 4,000)
export const PER_HOUR = 6, PER_DAY = 12;               // every accepted idea is a paid write and a draft for Wan to read
export const MAX_BODY = 65_536;
const KEY_RE = /^[A-Za-z0-9._:-]{1,128}$/;
const SLOT_RE = /^([01]\d|2[0-3]):[0-5]\d$/;
const FINISHED = ["caption", "captions", "text", "slides", "image", "images", "image_url", "media", "media_urls", "poster"];

/** An authority's own site, or a paper's DOI: government domains in any country, the EU, WHO, FAO and Codex, ASEAN, WTO, ISO, and
    JAKIM's halal pages on Google Sites. A news site, a blog and a social post are refused: a fact only they report is not one. */
export function officialUrl(value) {
  const url = publicHttpsUrl(value);
  if (!url) return null;
  const u = new URL(url), h = u.hostname.toLowerCase();
  const under = (d) => h === d || h.endsWith(`.${d}`);
  if (/(^|\.)gov(\.[a-z]{2})?$/.test(h) || /(^|\.)(gouv\.fr|go\.(jp|kr|th|id)|gob\.[a-z]{2}|govt\.nz)$/.test(h)) return url;
  if (["europa.eu", "who.int", "fao.org", "codexalimentarius.org", "asean.org", "wto.org", "iso.org", "doi.org"].some(under)) return url;
  if (h === "sites.google.com" && u.pathname.startsWith("/islam.gov.my/")) return url;
  return null;
}

const line = (v, max) => (typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, max) : "");
/** A real calendar date, YYYY-MM-DD ("2026-02-31" is not one). */
export function realDate(v) {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
  const d = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
}

/** The facts as one text: a list becomes numbered lines, a string stays as it is. */
export function factsOf(v) {
  if (Array.isArray(v)) return v.filter((x) => typeof x === "string" && x.trim()).map((x, i) => `${i + 1}. ${x.replace(/\s+/g, " ").trim()}`).join("\n");
  return typeof v === "string" ? v.trim() : "";
}

/** The request, checked. Returns {ok, post} or the refusal; every message says what to change. */
export function parsePost(body) {
  const o = body && typeof body === "object" && !Array.isArray(body) ? body : {};
  const own = FINISHED.filter((k) => o[k] !== undefined);
  if (own.length) return fail(422, "facts_only", `Do not send ${own.join(", ")}. Semasa writes the caption and draws the pages; send title, facts, issuer, source_url and domain.`);
  if (o.stream !== undefined && o.stream !== "regulab") return fail(422, "bad_stream", "Only ws.regulab posts come in here.");
  const title = line(o.title, 300);
  if (title.length < 10) return fail(422, "bad_title", "title: one plain sentence, who announced what.");
  const issuer = line(o.issuer, 120);
  if (issuer.length < 2) return fail(422, "bad_issuer", "issuer: the authority that said it (for example NPRA, JAKIM, KKM).");
  const facts = factsOf(o.facts);
  if (facts.length < MIN_FACTS) return fail(422, "facts_too_short", `facts: at least ${MIN_FACTS} characters from the source itself (dates, numbers, names, what it means).`);
  if (facts.length > MAX_FACTS) return fail(422, "facts_too_long", `facts: ${facts.length} characters; at most ${MAX_FACTS}. Keep the ones that matter; nothing is cut for you.`);
  const url = officialUrl(o.source_url);
  if (!url) return fail(422, "not_official", "source_url must be the authority's own page or PDF (a government, EU, WHO, ASEAN or DOI address), never news, a blog or social media.");
  const domain = line(o.domain, 40).toLowerCase();
  if (!DOMAINS.includes(domain)) return fail(422, "bad_domain", `domain must be one of: ${DOMAINS.join(", ")}.`);
  const format = o.format === undefined || o.format === "" ? "carousel" : String(o.format).toLowerCase();
  if (!FORMATS.includes(format)) return fail(422, "bad_format", `format must be one of: ${FORMATS.join(", ")}.`);
  for (const k of ["published", "effective"]) if (o[k] !== undefined && o[k] !== "" && !realDate(o[k])) return fail(422, "bad_date", `${k} must be a real date, YYYY-MM-DD.`);
  const date = line(o.date, 10), slot = line(o.slot, 5);
  if (!!date !== !!slot) return fail(422, "bad_slot", "send date and slot together, or neither.");
  if (date && !realDate(date)) return fail(422, "bad_date", "date must be a real date, YYYY-MM-DD.");
  if (slot && !SLOT_RE.test(slot)) return fail(422, "bad_slot", "slot must be HH:MM (Malaysia time).");
  const key = line(o.idempotency_key, 200);
  if (!KEY_RE.test(key)) return fail(422, "bad_key", "idempotency_key is required: up to 128 letters, digits and . _ : - (the same story sent again must carry the same key).");
  return { ok: true, post: { title, issuer, facts, url, domain, format, reference: line(o.reference, 200), published: o.published || "", effective: o.effective || "",
    announcement: o.announcement !== false, date, slot, key, source: line(o.source, 60) || "hermes" } };
}

export const fingerprintOf = (p) => JSON.stringify([p.title, p.issuer, p.facts, p.url, p.domain, p.format, p.reference, p.published, p.effective, p.announcement, p.date, p.slot]);

/** The idea's id is made from the key's owner and the story's key, so the same story twice IS the same row: the table's primary key
    refuses the second insert, whatever arrives at the same moment. `hash` is a sha256 in hex. */
export const idFrom = (hash) => `${hash.slice(0, 8)}-${hash.slice(8, 12)}-5${hash.slice(13, 16)}-8${hash.slice(17, 20)}-${hash.slice(20, 32)}`;

/** The idea row: the same shape autofill writes for a regulator's notice, so everything after it is Semasa's own path. `status` is
    `new` and nothing else; the note stays empty (the writer reads a note as Wan's own words). */
export function ideaRow(id, p, token, fingerprint) {
  const facts = [`Pengeluar: ${p.issuer}`, p.reference && `Rujukan: ${p.reference}`, p.published && `Tarikh dikeluarkan: ${p.published}`,
    p.effective && `Berkuat kuasa: ${p.effective}`].filter(Boolean).join("\n");
  return {
    id, source_title: p.title, source_url: p.url, source_name: p.issuer, source_summary: `${facts}\n\n${p.facts}`,
    stream: "regulab", domain: p.domain, angle: null, note: "", make_media: "image", make_slides: p.format === "carousel", status: "new", created_by: null,
    brief: { auto: true, via: "import", format: p.format, source_priority: "official", source_kind: "regulator", announcement: p.announcement,
      ...(p.date ? { position: { date: p.date, slot: p.slot } } : {}),
      import: { token_id: token.id, label: token.label, source: p.source, key: p.key, fingerprint } },
  };
}

/** The setting `post_import`: {enabled, max_per_hour, max_per_day}. On unless it says false. */
export function limits(setting) {
  const num = (v, d) => (Number.isFinite(Number(v)) && Number(v) >= 1 && Number(v) <= 100 ? Math.floor(Number(v)) : d);
  return { on: setting?.enabled !== false, hour: num(setting?.max_per_hour, PER_HOUR), day: num(setting?.max_per_day, PER_DAY) };
}
export function rateOf(rows, lim, now = Date.now()) {
  const hour = (rows || []).filter((r) => now - Date.parse(r.created_at) < 3600_000).length;
  if (hour >= lim.hour) return fail(429, "rate_limited", `At most ${lim.hour} posts an hour from this key.`);
  if ((rows || []).length >= lim.day) return fail(429, "rate_limited", `At most ${lim.day} posts a day from this key.`);
  return { ok: true };
}

/** What became of an idea, in words the agent can act on. It is never said to be approved unless Wan approved it. */
export function stateOf(idea, post) {
  if (post) return { state: post.status, post_id: post.id, date: post.date, slot: post.slot };
  if (idea.status === "error") return { state: "error", reason: idea.error || "the writer gave no reason" };
  return { state: idea.status === "drafted" ? "removed" : idea.status === "rejected" ? "rejected" : "writing" };
}
