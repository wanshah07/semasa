/* Positions: a date AND a slot, for one stream (Studio's coverage / nextFreeSlot / claimSlot / postsOn / offRota,
   brought over 27 Sep 2026). The worker's own rule is backend/semasa/ideas.py next_free_position; this file answers
   the same questions for the page, so the Schedule view, the editor's "next free slot" and the worker agree.
   Plain functions with no imports, so web/slots.test.mjs runs them under Node as they are. */

export const LATE_GRACE_MIN = 45;                  // publisher.py: a slot more than 45 minutes gone is never sent
export const PURGE_HOURS = 72;                     // backend/semasa/archive.py REJECT_PURGE
export const ANY_DAY_DOMAINS = ["kajian_kes"];     // rules/compliance.json rota_any_day: a case study is a format
// the publisher's runs (publish.yml cron, supabase/009 semasa_publish), Malaysia time; backend/semasa/publisher.py PUBLISH_RUNS_MYT
export const PUBLISH_RUNS_MYT = ["06:20", "11:20", "19:20"];
export const LAST_RUN_MYT = PUBLISH_RUNS_MYT[PUBLISH_RUNS_MYT.length - 1];
const DEFAULT_SLOTS = { regulab: ["08:00", "13:00", "21:00"], linkedin: ["06:00"] };
const MYT_MS = 8 * 3600_000;

/** Malaysia's date and clock for a moment: {date: "YYYY-MM-DD", time: "HH:MM", dow: 0..6 (0 = Sunday)}. */
export function myt(now = Date.now()) {
  const d = new Date(+now + MYT_MS);
  const iso = d.toISOString();
  return { date: iso.slice(0, 10), time: iso.slice(11, 16), dow: d.getUTCDay() };
}
export const dowOf = (iso) => new Date(`${iso}T00:00:00Z`).getUTCDay();
export function addDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
/** The moment a position is due, in ms. */
export const dueMs = (date, slot) => Date.parse(`${date}T${slot}:00+08:00`);

export function slotsOf(brand, stream) {
  const s = (brand?.[stream] || {}).slots;
  return [...(Array.isArray(s) && s.length ? s : DEFAULT_SLOTS[stream] || DEFAULT_SLOTS.regulab)].sort();
}

/** The stream's trial (Wan, 25 Dec 2026: "start trial"): `brand.<stream>.trial` {from, to, slots} replaces the everyday slots between
    two dates, both included, or null. backend/semasa/slotplan.py is the same rule for the worker. */
export function trialOf(brand, stream) {
  const x = (brand?.[stream] || {}).trial;
  const day = (s) => /^\d{4}-\d{2}-\d{2}$/.test(String(s || ""));
  if (!x || typeof x !== "object" || !day(x.from) || !day(x.to) || x.from > x.to || !Array.isArray(x.slots)) return null;
  const slots = [...new Set(x.slots.map(String).filter(validClock))].sort();
  return slots.length ? { from: x.from, to: x.to, slots } : null;
}
/** The slots of a stream on one date: the trial's while it runs, else the everyday ones. */
export function slotsOn(brand, stream, iso) {
  const x = trialOf(brand, stream);
  return x && iso && iso >= x.from && iso <= x.to ? x.slots : slotsOf(brand, stream);
}

/** Is this a time outside the stream's fixed slots (Wan, 12 Nov 2026: "tambah satu lagi option untuk waktu selain yang
    ditetapkan")? An empty slot is not custom. */
export function isCustomSlot(slots, slot) {
  return !!slot && !slots.includes(slot);
}

/** A clock a post can be due at: HH:MM, 24 hours, Malaysia time. */
export function validClock(slot) {
  return /^([01]\d|2[0-3]):[0-5]\d$/.test(String(slot || ""));
}

/** The domains the rota gives a weekday (ws.regulab), or null when the rota says nothing about that day. */
export function domainsOn(brand, iso) {
  const allow = ((brand?.regulab || {}).schedule || {})[String(dowOf(iso))];
  if (allow == null) return null;                  // the rota says nothing: posts (ideas.py: allow is None)
  return Array.isArray(allow) ? allow : typeof allow === "string" && allow ? [allow] : [];
}

/** Does this stream post on this date at all? ws.regulab: an empty rota day is a no-posting day. LinkedIn: its
    weekday list, where an empty or missing list means every day (never a stream that has silently stopped). */
export function postsOn(brand, stream, iso) {
  if (stream === "regulab") {
    const allow = domainsOn(brand, iso);
    return allow === null || allow.length > 0;
  }
  const days = (brand?.[stream] || {}).days;
  return !Array.isArray(days) || !days.length || days.includes(dowOf(iso));
}

/** May a ws.regulab post of this domain sit on this date by the rota? (A note, never a block.) */
export function onRota(brand, iso, domain) {
  if (!domain) return true;
  const allow = domainsOn(brand, iso);
  return !allow || !allow.length || allow.includes(domain) || ANY_DAY_DOMAINS.includes(domain);
}

const holds = (p) => p && p.status !== "rejected" && p.date && p.slot;
const keyOf = (date, slot) => `${date} ${slot}`;

/** Every position this stream's posts hold, except `skipId` (the post being moved). */
export function takenSet(posts, stream, skipId = null) {
  return new Set(posts.filter((p) => holds(p) && (p.stream || "regulab") === stream && p.id !== skipId)
    .map((p) => keyOf(p.date, p.slot)));
}

/** The first free position for this stream from `fromDate` (default today), never one due within `leadMin` minutes,
    on a day the stream posts and, for ws.regulab with a domain, a day the rota gives that domain. */
export function nextFreeSlot({ posts, brand, stream, domain = null, skipId = null, fromDate = null, now = Date.now(),
  leadMin = 30, horizon = 60, taken = null }) {
  const t = taken || takenSet(posts, stream, skipId);
  const start = fromDate && fromDate > myt(now).date ? fromDate : myt(now).date;
  for (let i = 0; i < horizon; i++) {
    const date = addDays(start, i);
    if (!postsOn(brand, stream, date)) continue;
    if (stream === "regulab" && !onRota(brand, date, domain)) continue;
    for (const slot of slotsOn(brand, stream, date)) {
      if (dueMs(date, slot) <= +now + leadMin * 60_000) continue;
      if (!t.has(keyOf(date, slot))) return { date, slot };
    }
  }
  return null;
}

/** The calendar: `days` dates from today (or from `from` days after it, negative for the past), each with its slots, who holds them,
    and what is wrong. */
export function coverage({ posts, brand, stream, days = 21, from = 0, now = Date.now() }) {
  const mine = posts.filter((p) => holds(p) && (p.stream || "regulab") === stream);
  const today = myt(now).date;
  const out = [];
  for (let i = 0; i < days; i++) {
    const date = addDays(today, from + i);
    const posting = postsOn(brand, stream, date);
    const at = mine.filter((p) => p.date === date);
    const slots = slotsOn(brand, stream, date);
    const cells = slots.map((slot) => {
      const here = at.filter((p) => p.slot === slot);
      const past = dueMs(date, slot) < +now;
      return { slot, posts: here, past, gap: posting && !past && !here.length, clash: here.length > 1 };
    });
    const extra = at.filter((p) => !slots.includes(p.slot));     // "another time"
    out.push({ date, dow: dowOf(date), posting, domains: stream === "regulab" ? domainsOn(brand, date) : null, cells, extra });
  }
  return out;
}

/** Positions held by more than one post: [{date, slot, stream, posts}]. */
export function clashes(posts) {
  const by = new Map();
  for (const p of posts) {
    if (!holds(p)) continue;
    const k = `${p.stream || "regulab"} ${keyOf(p.date, p.slot)}`;
    by.set(k, [...(by.get(k) || []), p]);
  }
  return [...by.values()].filter((v) => v.length > 1)
    .map((v) => ({ date: v[0].date, slot: v[0].slot, stream: v[0].stream || "regulab", posts: v }));
}

/* ---- Blockers: one post to a slot, and the same words never twice (Wan, 3 Oct 2026: "blocker to avoid duplicate post
   to be posted, and more than 1 post in 1 slot"). Three layers say the same thing: this file (what the page offers and
   refuses), supabase/026_slot_and_duplicate_guard.sql (what the database accepts from a browser) and
   backend/semasa/guard.py (what the publisher sends). The caption key is the same in all three. */

export const DUP_KEY_LEN = 120;                    // letters of a caption that must match
export const DUP_MIN_LEN = 20;                     // a caption shorter than this carries too little to call a copy
export const DUP_WINDOW_DAYS = 90;                 // a repost of the same words months later is not what this stops

/** A caption's fingerprint: its first 120 letters and digits, lower-cased, everything else squeezed out. */
export function captionKey(text) {
  const k = String(text || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "").slice(0, DUP_KEY_LEN);
  return k.length >= DUP_MIN_LEN ? k : "";
}
/** The keys of every caption a post would send (its sent language, each platform), without empties. */
export function captionKeys(post) {
  const lang = post?.lang || (post?.stream === "linkedin" ? "en" : "bm");      // rules/compliance.json default_lang
  const byPlat = ((post?.text || {})[lang]) || {};
  return [...new Set(Object.values(byPlat).map(captionKey).filter(Boolean))];
}
const LIVE = ["approved", "scheduled", "posted"];
const dayGap = (a, b) => Math.abs(Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86_400_000;

/** Other posts of the same stream that already carry the same words: approved, scheduled or posted, within 90 days. */
export function duplicatesOf(post, posts) {
  const mine = captionKeys(post);
  if (!mine.length) return [];
  return posts.filter((p) => p.id !== post.id && LIVE.includes(p.status) && (p.stream || "regulab") === (post.stream || "regulab")
    && (!p.date || !post.date || dayGap(p.date, post.date) <= DUP_WINDOW_DAYS)
    && captionKeys(p).some((k) => mine.includes(k)));
}

/** Who already holds a position (same stream, date and slot, any post that is not rejected), except `skipId`. */
export function holdersOf(posts, stream, date, slot, skipId = null) {
  return posts.filter((p) => holds(p) && p.id !== skipId && (p.stream || "regulab") === stream && p.date === date && p.slot === slot);
}

/* ---- Releasing booked slots (Wan, 26 Oct 2026: "button untuk clear semua book slot, dan dari video motion pun boleh select slot atau
   override slot book"). A draft holds its slot and so does an approved post; both can be released by the page (an approved post goes
   back to draft, the database does that itself when its date or slot changes, and needs Wan's approval again). A post the publisher
   has scheduled or sent is never released from here. */
export const RELEASABLE = ["draft", "approved"];
export const LOCKED = ["scheduled", "posted"];

/** What taking date+slot for a stream would do to its holders: `release` can be let go, `locked` makes the slot untakeable. */
export function overrideCheck({ posts, stream, date, slot }) {
  const held = holdersOf(posts, stream, date, slot);
  const release = held.filter((p) => RELEASABLE.includes(p.status) && !handedOver(p));
  const locked = held.filter((p) => LOCKED.includes(p.status) || handedOver(p));
  return { free: !held.length, release, locked, ok: !locked.length };
}

/** Every position of one stream that the page may release: [{id, status, date, slot, hook}], and how many are locked in. */
export function clearPlan(posts, stream) {
  const mine = posts.filter((p) => holds(p) && (p.stream || "regulab") === stream);
  const release = mine.filter((p) => RELEASABLE.includes(p.status) && !handedOver(p));
  return { release, drafts: release.filter((p) => p.status === "draft").length, approved: release.filter((p) => p.status === "approved").length,
    locked: mine.filter((p) => LOCKED.includes(p.status) || handedOver(p)).length };
}

/** Has the publisher already handed any channel of this post to Buffer or LinkedIn? Then Buffer holds its time and its
    words: its date, slot, pictures, language and sent captions are locked, and it cannot be released, sent back to draft
    or rejected from the page (supabase/072_posts_published_lock.sql refuses the same writes). */
export const handedOver = (p) => !!(p && p.published && typeof p.published === "object" && Object.keys(p.published).length);

/* ---- Sending failed channels again (Wan, 16 Nov 2026: "move to new slot"). A post can be half sent: Instagram went out, TikTok
   and Threads failed when the slot came. A record the network has settled (`sent`, `error`) holds nothing in the scheduler's queue,
   so such a post may move, and the publisher then sends ONLY the failed channels at the new slot (backend/semasa/publisher.py
   stale_failures). While any channel is still queued the lock above holds. supabase/084_resend_failed_channels.sql says the same. */
const SETTLED = ["sent", "error"];
const recordsOf = (p) => Object.entries(p && p.published && typeof p.published === "object" ? p.published : {});
const isRec = (r) => !!r && typeof r === "object";
/** Channels whose hand-over failed: the platform refused it at its slot, or the scheduler no longer holds it. */
export const failedChannels = (p) => recordsOf(p).filter(([, r]) => isRec(r) && r.status === "error").map(([c]) => c);
/** Channels that went out. They are never sent again. */
export const sentChannels = (p) => recordsOf(p).filter(([, r]) => isRec(r) && r.status === "sent").map(([c]) => c);
/** Channels the scheduler still holds (scheduled, sending, unconfirmed): while there is one the post cannot move. */
export const queuedChannels = (p) => recordsOf(p).filter(([, r]) => !isRec(r) || !SETTLED.includes(r.status)).map(([c]) => c);
/** May this post be moved so that its failed channels go again? Every record settled, at least one failed. */
export const canResend = (p) => !!p && ["draft", "approved", "scheduled"].includes(p.status) && failedChannels(p).length > 0
  && queuedChannels(p).length === 0;

const ADOPT_MS = 2 * 60_000;                       // publisher.py ADOPT_WITHIN
/** Channels the publisher will send again: failed for a moment other than the slot the post has now, so a person has moved
    it since (publisher.py stale_failures, the same rule). A failure for the slot it still has is never sent again by itself. */
export function resendChannels(p) {
  if (!p || !p.date || !p.slot) return [];
  const due = dueMs(p.date, p.slot);
  return recordsOf(p).filter(([, r]) => {
    if (!isRec(r) || r.status !== "error" || !/^(buffer|zernio)/.test(String(r.route || ""))) return false;
    const at = Date.parse(r.dueAt || r.at || "");
    if (Number.isNaN(at) || Number.isNaN(due)) return false;
    return r.mode === "shareNow" ? at < due - ADOPT_MS : Math.abs(at - due) > ADOPT_MS;
  }).map(([c]) => c).sort();
}

/** The publisher's next run at or after `now`, in ms (PUBLISH_RUNS_MYT). It hands a post over only at a run. */
export function nextRunMs(now = Date.now()) {
  const today = myt(now).date;
  for (let i = 0; i < 2; i++) {
    for (const run of PUBLISH_RUNS_MYT) {
      const at = dueMs(addDays(today, i), run);
      if (at >= +now) return at;
    }
  }
  return dueMs(addDays(today, 1), PUBLISH_RUNS_MYT[0]);
}
/** Will the publisher still hand a post over for this position? Its next run must come before the slot is 45 minutes gone. */
export const handOverInTime = (date, slot, now = Date.now()) => nextRunMs(now) <= dueMs(date, slot) + LATE_GRACE_MIN * 60_000;

/** May `post` be moved to date+slot? {ok, why?, note?, resend?}. `why` is a refusal; `note` is a warning that does not block
    (the rota is a plan, never a block). `resend` says the move sends the post's failed channels again (canResend). The
    database refuses the same moves, so this is the polite version. */
export function moveCheck({ post, date, slot, posts, brand, now = Date.now(), leadMin = 30 }) {
  const stream = post.stream || "regulab";
  const resend = canResend(post);
  if (!["draft", "approved"].includes(post.status) && !resend) return { ok: false, why: "status" };
  if (handedOver(post) && !resend) return { ok: false, why: "published" };
  if (post.date === date && post.slot === slot) return { ok: false, why: "same" };
  if (!slotsOn(brand, stream, date).includes(slot)) return { ok: false, why: "slot" };
  if (!postsOn(brand, stream, date)) return { ok: false, why: "day" };
  if (dueMs(date, slot) <= +now + leadMin * 60_000) return { ok: false, why: "past" };
  // a scheduled post is not approved again after the move, so nothing later catches a slot the publisher cannot reach
  if (resend && post.status === "scheduled" && !handOverInTime(date, slot, now)) return { ok: false, why: "run", run: myt(nextRunMs(now)).time };
  const held = holdersOf(posts, stream, date, slot, post.id);
  if (held.length) return { ok: false, why: "taken", by: held };
  const note = stream === "regulab" && post.domain && !onRota(brand, date, post.domain) ? "rota" : undefined;
  return { ok: true, ...(note ? { note } : {}), ...(resend ? { resend: true } : {}) };
}

/** Every waiting ws.regulab post from today on whose domain the rota does not give that day (Studio's offRota). */
export function offRota(posts, brand, now = Date.now()) {
  const today = myt(now).date;
  return posts.filter((p) => (p.stream || "regulab") === "regulab" && ["draft", "approved", "scheduled"].includes(p.status)
    && p.date && p.date >= today && p.domain && !onRota(brand, p.date, p.domain));
}

/** The Malaysian day a LinkedIn post may still be sent on (publisher.py li_send_day). LinkedIn has no queue: a post goes at
    the first publisher run at or after its slot. A slot later than the day's last run (19:20 MYT) is therefore sent at the
    first run of the NEXT day (06:20); on any later day it is overdue. */
export const liSendDay = (date, slot) => (slot > LAST_RUN_MYT ? addDays(date, 1) : date);

/** Will the publisher refuse this position as gone by? ws.regulab: more than 45 minutes past its slot. LinkedIn: past the day
    it may still be sent on (liSendDay). The same rule as publisher.py, so the page and the publisher agree. */
export function slotGone(stream, date, slot, now = Date.now()) {
  if (!date || !slot) return false;
  if ((stream || "regulab") === "linkedin") return myt(now).date > liSendDay(date, slot);
  return dueMs(date, slot) < +now - LATE_GRACE_MIN * 60_000;
}

/** Where Approve puts a post (Wan, 22 Nov 2026: "kalau terlepas tarikh dan masa, auto cari next slot"). Its own date and slot
    while they are still usable; else the next free slot of its stream: when it has none (`why` "none"), when the slot is gone
    by the publisher's rule ("past", slotGone) or when another post holds it ("taken"). {date, slot, moved, why?, from?}, or null
    when no slot is free in the horizon. backend/semasa/rollforward.py does the same for Telegram's Approve and the publisher. */
export function approvePosition({ post, date, slot, posts, brand, now = Date.now() }) {
  const stream = post.stream || "regulab";
  const why = !date || !slot ? "none" : slotGone(stream, date, slot, now) ? "past"
    : holdersOf(posts, stream, date, slot, post.id).length ? "taken" : "";
  if (!why) return { date, slot, moved: false };
  const pos = nextFreeSlot({ posts, brand, stream, domain: post.domain, skipId: post.id, now });
  return pos ? { ...pos, moved: true, why, from: { date: date || null, slot: slot || null } } : null;
}

/** A draft or approved post whose slot is gone by the publisher's rule (slotGone): it will never be sent by itself. */
export const isPastDue = (p, now = Date.now()) => ["draft", "approved"].includes(p.status) && !!(p.date && p.slot)
  && slotGone(p.stream, p.date, p.slot, now);

/** LinkedIn slots later than the publisher's last run of the day: they go at the first run of the next day (Settings warns). */
export const lateLinkedInSlots = (slots) => (slots || []).filter((s) => s > LAST_RUN_MYT);

/** Milliseconds until a rejected post is deleted, or null when it never will be by the clock (no stamp: never purged,
    or a delivery record kept as evidence). May be negative: due at the next publisher run. */
export function purgeLeftMs(p, now = Date.now()) {
  if (p.status !== "rejected" || !p.rejected_at) return null;
  if (p.published && Object.keys(p.published).length) return null;
  const at = Date.parse(p.rejected_at);
  return Number.isNaN(at) ? null : at + PURGE_HOURS * 3600_000 - now;
}

/** "2d 5h", "5h 59m", "12m": whole minutes first, so 5h59m45s never prints "5h 60m" (Studio's bug). */
export function fmtLeft(ms) {
  const m = Math.max(0, Math.floor(ms / 60_000));
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
  return d ? `${d}d ${h}h` : h ? `${h}h ${mm}m` : `${mm}m`;
}

/** Studio's short reference: R0909c = ws.regulab, 9 Sep, third slot; L0925a = LinkedIn. Another time → R0909-1430. */
export function refOf(p, brand) {
  if (!p?.date) return "";
  const mmdd = p.date.slice(5, 7) + p.date.slice(8, 10);
  const s = (p.stream || "regulab") === "linkedin" ? "L" : "R";
  const i = p.slot ? slotsOf(brand, p.stream || "regulab").indexOf(p.slot) : -1;
  return `${s}${mmdd}${i >= 0 && i < 26 ? String.fromCharCode(97 + i) : p.slot ? `-${p.slot.replace(":", "")}` : ""}`;
}
