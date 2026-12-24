/* What stops a post from being approved, and what Approve writes. The review desk and the post editor both read this file, so a post one
   of them refuses is never one the other lets through. Plain functions: no React, no Supabase import (web/postReview.test.mjs). */
import { acceptRisk, hardCount, risksOf, scan } from "./compliance.js";
import { approvePosition, dueMs, LATE_GRACE_MIN, myt, addDays, nextFreeSlot, nextRunMs, PUBLISH_RUNS_MYT, slotGone, takenSet } from "./slots.js";
import { withDecision } from "./workflow.js";

const today = (now) => myt(now).date;
const nameOf = (p) => p.hook || String(p.id).slice(0, 8);

/** Everything the page says about one post before it is approved.
    `flags` is the compliance scan and `dups` the posts carrying the same words (both memoised by the caller: they are the slow part).
    `state` is what the database says about the attached media ({ checked, rows }), because the Media list holds only the newest rows.
    Returns the flags to show and `blocking`: Approve is offered only at 0. */
export function reviewPost({ post, date, slot, posts, flags, dups, mediaRows = [], mediaIds = [], state = { checked: false, rows: [] }, brand, t,
  isSearch = () => false, now = Date.now() }) {
  const locked = post.status === "scheduled" || post.status === "posted";
  const gone = state.checked ? mediaIds.filter((id) => !state.rows.some((m) => m.id === id)) : [];
  const unready = state.checked ? state.rows.filter((m) => mediaIds.includes(m.id) && (m.status !== "done" || !m.generated_media_url)) : [];
  const failedPics = unready.filter((m) => m.status === "error");
  const hard = hardCount(flags);
  // a slot the publisher will no longer send (publisher.py: ws.regulab 45 minutes late, LinkedIn past li_send_day), and a slot
  // another post holds (one post to a slot, Wan 3 Oct 2026: supabase/026 refuses it, guard.py never sends the second). Neither
  // blocks any more (Wan, 22 Nov 2026: "kalau terlepas tarikh dan masa, auto cari next slot"): Approve puts the post on the next
  // free slot of its stream (approvePosition), and the publisher moves an approved post whose slot went by (rollforward.py).
  // Both are notes about the clock and the other posts, never saved in hard_flags.
  const past = ["draft", "approved", "rejected"].includes(post.status) && slotGone(post.stream, date, slot, now);
  const clash = date && slot ? posts.filter((p) => p.id !== post.id && (p.stream || "regulab") === (post.stream || "regulab")
    && p.status !== "rejected" && p.date === date && p.slot === slot) : [];
  const willGo = post.status === "approved" ? null : approvePosition({ post, date, slot, posts, brand, now });
  const goesTo = willGo?.moved ? t("Lulus akan memindahkannya ke slot kosong seterusnya: {d} {s}.", "Approve moves it to the next free slot: {d} {s}.",
    { d: willGo.date, s: willGo.slot }) : !willGo && post.status !== "approved" ? t("Tiada slot kosong dalam 60 hari: pilih tarikh.",
    "No free slot in the next 60 days: pick a date.") : "";
  const shown = !date || !slot
    ? [...flags, { hard: false, where: t("Kedudukan", "Position"), msg: `${t("belum ada tarikh dan slot.", "no date and slot yet.")} ${goesTo}`.trim() }]
    : past ? [...flags, { hard: false, where: t("Kedudukan", "Position"), msg: `${post.stream === "linkedin"
      ? t("slot ini sudah lepas: penerbit tidak menghantar post LinkedIn selepas harinya (slot selepas 19:20 dihantar pada 06:20 esoknya).",
        "this slot has passed: the publisher never sends a LinkedIn post after its day (a slot after 19:20 goes at 06:20 the next day).")
      : t("slot ini sudah lepas: penerbit tidak menghantar post yang lewat lebih 45 minit.",
        "this slot has passed: the publisher never sends a post more than 45 minutes late.")} ${post.status === "approved"
      ? t("Penerbit memindahkannya ke slot kosong seterusnya pada lariannya yang berikut.", "The publisher moves it to the next free slot at its next run.")
      : goesTo}`.trim() }]
      : [...flags];
  if (clash.length && !locked) shown.push({ hard: false, where: t("Kedudukan", "Position"), msg: `${t(
    "slot ini sudah dipegang oleh: {h}. Satu slot, satu post.",
    "this slot is already held by: {h}. One post to a slot.", { h: clash.map(nameOf).join(" · ") })} ${goesTo}`.trim() });
  if (dups.length && !locked) shown.push({ hard: true, where: t("Duplikasi", "Duplicate"), msg: t(
    "perkataan yang sama sudah ada pada: {h}. Ubah ayatnya atau tolak salah satu post.",
    "these words are already in: {h}. Change the wording or reject one of the two posts.", { h: dups.map((p) => `${nameOf(p)} (${p.date || "-"})`).join(" · ") }) });
  // Wan, 22 Nov 2026: "fix any blocker or remove blocker": a deleted or failed picture is a note, not a block. The publisher sends
  // the post with the pictures that are ready (backend publisher.py), and the editor's buttons keep or remove the failed ones.
  if (gone.length) shown.push({ hard: false, where: t("Gambar", "Pictures"), msg: t("{n} gambar yang dilampirkan sudah dipadam: post dihantar tanpanya",
    "{n} attached picture(s) were deleted: the post goes without them", { n: gone.length }) });
  if (unready.length) shown.push({ hard: false, where: t("Gambar", "Pictures"), msg: failedPics.length
    ? t("{n} gambar gagal: post dihantar dengan gambar yang siap. Simpan atau buang di bawah.", "{n} picture(s) failed: the post goes with the pictures that are ready. Keep or remove them below.", { n: failedPics.length })
    : t("{n} gambar masih dilukis: post menunggunya", "{n} picture(s) still being drawn: the post waits for them", { n: unready.length }) });
  // ARTWORK STILL BEING DRAWN STOPS THE APPROVAL (12 Dec 2026). A carousel job is never on media_ids until it is done, so
  // nothing above saw it, and a post approved meanwhile never got its pictures (the worker attaches to a draft only).
  const drawing = post.status === "draft" ? mediaRows.filter((m) => m.post_id === post.id && !isSearch(m)
    && (m.status === "pending" || m.status === "processing")) : [];
  if (drawing.length) shown.push({ hard: true, where: t("Gambar", "Pictures"), msg: t("{n} gambar masih dilukis: luluskan selepas ia siap",
    "{n} picture(s) still being drawn: approve once they are ready", { n: drawing.length }) });
  const blocking = hard + (dups.length ? 1 : 0) + (drawing.length ? 1 : 0);   // a passed or held slot moves at Approve
  // APPROVE WITH RISK (Wan, 23 Dec 2026): offered only when the fact checker is the one thing in the way
  const riskFacts = blocking === hard ? risksOf(flags) : [];
  return { shown, hard, blocking, riskFacts, past, clash, willGo, goesTo, gone, unready, failedPics, drawing };
}

/** The slots as the database holds them now (the list on screen can be a poll behind), for approvePosition. */
export const liveSlots = (db, table, post, now = Date.now()) => db.from(table).select("id,stream,status,date,slot")
  .eq("stream", post.stream || "regulab").neq("status", "rejected").gte("date", today(now));

/** What Approve writes at position `pos` (approvePosition). `content` is the post's own fields as the page holds them and `current` the
    whole post as it was scanned. `riskFacts` is empty unless Wan pressed "approve with risk": those statements are then recorded on the
    post and in its history. Null when no slot is free. */
export function approvalPatch({ post, pos, content, current, riskFacts = [], reg, indoExtra, now = Date.now() }) {
  if (!pos) return null;
  const fact = riskFacts.length ? acceptRisk(post.fact_check, riskFacts, "page", new Date(now).toISOString()) : null;
  const riskFlags = fact ? scan({ ...current, fact_check: fact }, reg, reg.schedule, indoExtra) : null;
  const was = `${pos.from?.date || "-"} ${pos.from?.slot || ""}`.trim();
  const moveNote = pos.moved ? `moved from ${was} to ${pos.date} ${pos.slot}: ${{ none: "it had no date or slot", past: "its slot had passed", taken: "its slot was held by another post" }[pos.why]}` : "";
  const note = [fact ? `with risk: ${riskFacts.join(" | ")}`.slice(0, 700) : "", moveNote].filter(Boolean).join("; ");
  return { ...content, ...(fact ? { fact_check: fact, flags: riskFlags, hard_flags: hardCount(riskFlags) } : {}),
    date: pos.date, slot: pos.slot, status: "approved", ...("decisions" in post ? { decisions: withDecision(post, "approved", note, now) } : {}) };
}

/** The publisher's run a post must be approved before, in ms: the last one at or before its slot, or the next one when that has gone but
    the publisher still sends the post late (45 minutes). Null with no slot, or when no run can still send it at this slot. */
export function approveBy(date, slot, now = Date.now()) {
  if (!date || !slot) return null;
  const due = dueMs(date, slot);
  if (Number.isNaN(due)) return null;
  const runs = [addDays(date, -1), date].flatMap((d) => PUBLISH_RUNS_MYT.map((r) => dueMs(d, r))).filter((at) => at <= due);
  const last = Math.max(...runs);
  if (last > +now) return last;
  const next = nextRunMs(now);
  return next <= due + LATE_GRACE_MIN * 60_000 ? next : null;
}

/** The drafts in the order they need Wan, grouped by the run that must find them approved: [{ key, by, posts }]. `key` "missed" holds the
    ones no run can send at their slot any more, "none" the ones with no date; both come after the dated groups. */
export function reviewQueue(posts, now = Date.now()) {
  const by = new Map();
  for (const p of posts) {
    const at = approveBy(p.date, p.slot, now);
    const key = at ? String(at) : p.date && p.slot ? "missed" : "none";
    if (!by.has(key)) by.set(key, { key, by: at, posts: [] });
    by.get(key).posts.push(p);
  }
  const rank = (g) => g.by || (g.key === "missed" ? Number.MAX_SAFE_INTEGER - 1 : Number.MAX_SAFE_INTEGER);
  const slotKey = (p) => `${p.date || "9"}${p.slot || ""}`;
  return [...by.values()].sort((a, b) => rank(a) - rank(b))
    .map((g) => ({ ...g, posts: [...g.posts].sort((a, b) => slotKey(a).localeCompare(slotKey(b)) || String(a.id).localeCompare(String(b.id))) }));
}

/** The queue of every other tab (Wan, 25 Dec 2026: "all segment use same format like draft"), a group a day: approved and scheduled posts
    in the order they go out, published and rejected ones newest first. Same shape as reviewQueue, with the date as the key. */
export function dayQueue(posts, status) {
  const later = ["posted", "archived", "rejected"].includes(status) ? -1 : 1;
  const at = (p) => `${p.date || ""}${p.slot || ""}`;
  const sorted = [...posts].sort((a, b) => (!a.date - !b.date) || later * at(a).localeCompare(at(b)) || String(a.id).localeCompare(String(b.id)));
  const by = new Map();
  for (const p of sorted) {
    const key = p.date || "none";
    if (!by.has(key)) by.set(key, { key, by: null, posts: [] });
    by.get(key).posts.push(p);
  }
  return [...by.values()];
}

/** Where a rejected post goes back to: its own slot while that is still ahead and free, else the next free one of its stream. Null when
    there is none in 60 days. `posts` is what the database holds now (liveSlots), because the list on screen can be a poll behind. */
export function restorePosition({ post, posts, brand, now = Date.now() }) {
  const stream = post.stream || "regulab";
  const own = post.date && post.slot && dueMs(post.date, post.slot) > now + 30 * 60_000 && !takenSet(posts, stream, post.id).has(`${post.date} ${post.slot}`);
  const pos = own ? { date: post.date, slot: post.slot } : nextFreeSlot({ posts, brand, stream, domain: post.domain, skipId: post.id, fromDate: post.date, now });
  return pos ? { ...pos, moved: pos.date !== post.date || pos.slot !== post.slot } : null;
}

/** The desk's short list of checks: [{ key, state: "ok" | "note" | "stop", title, detail }]. It says only what was really checked: a post
    the fact checker has not read says so and never shows a tick. */
export function checkList({ post, review, flags, dups, pages = 0, checked = true, date, slot, t }) {
  const facts = flags.filter((f) => f.hard && f.risk).length;
  const rules = review.hard - facts;
  const fc = post.fact_check;
  const out = [rules
    ? { key: "rules", state: "stop", title: t("Peraturan kandungan", "Content rules"), detail: t("{n} perkara menyekat", ["{n} item blocks it", "{n} items block it"], { n: rules }) }
    : { key: "rules", state: "ok", title: t("Peraturan kandungan", "Content rules"), detail: t("Tiada sekatan", "Nothing blocks it") }];
  out.push(facts
    ? { key: "facts", state: "stop", title: t("Semakan fakta", "Fact check"), detail: t("{n} kenyataan tidak sepadan dengan sumber", ["{n} statement does not match the source", "{n} statements do not match the source"], { n: facts }) }
    : !fc?.key ? { key: "facts", state: "note", title: t("Semakan fakta", "Fact check"), detail: t("Belum dibandingkan dengan sumber", "Not compared with the source yet") }
      : fc.read === "none" ? { key: "facts", state: "note", title: t("Semakan fakta", "Fact check"), detail: t("Tiada sumber untuk dibandingkan", "No source to compare with") }
        : { key: "facts", state: "ok", title: t("Semakan fakta", "Fact check"), detail: t("{n} kenyataan dibandingkan dengan sumber", ["{n} statement compared with the source", "{n} statements compared with the source"], { n: fc.checked || 0 }) });
  const cite = String(post.citation || "").trim();
  out.push({ key: "source", state: cite ? "ok" : "note", title: t("Sumber", "Source"), detail: cite || t("Tiada sumber dinamakan", "No source named") });
  out.push(!checked ? { key: "pictures", state: "note", title: t("Gambar", "Pictures"), detail: t("Sedang diperiksa…", "Checking…") }
    : review.drawing.length ? { key: "pictures", state: "stop", title: t("Gambar", "Pictures"), detail: t("{n} masih dilukis", "{n} still being drawn", { n: review.drawing.length }) }
      : review.gone.length || review.unready.length ? { key: "pictures", state: "note", title: t("Gambar", "Pictures"),
        detail: t("{n} belum siap, gagal atau dipadam", "{n} not ready, failed or deleted", { n: review.gone.length + review.unready.length }) }
        : { key: "pictures", state: pages ? "ok" : "note", title: t("Gambar", "Pictures"), detail: pages ? t("{n} halaman siap", ["{n} page ready", "{n} pages ready"], { n: pages }) : t("Tiada gambar", "No picture") });
  // an approved post keeps its slot until that slot goes by; a rejected one has none to check (Restore finds it)
  const moves = post.status === "approved" ? review.past : review.willGo?.moved || !review.willGo;
  if (post.status !== "rejected") out.push({ key: "slot", state: moves ? "note" : "ok", title: t("Slot", "Slot"),
    detail: moves ? review.goesTo || t("Slot sudah lepas: penerbit mencari slot kosong seterusnya", "Slot passed: the publisher finds the next free one") : t("{d} {s}, tiada post lain", "{d} {s}, no other post", { d: date, s: slot }) });
  if (dups.length) out.push({ key: "dup", state: "stop", title: t("Duplikasi", "Duplicate"), detail: t("Perkataan sama dengan: {h}", "Same words as: {h}", { h: dups.map(nameOf).join(" · ") }) });
  return out;
}
