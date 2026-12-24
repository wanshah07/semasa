/* The top of Papan (Wan, 24 Dec 2026: "build both A"): the drafts that lose their slot if nobody approves them, today's slots, and
   what needs a look. Plain functions: no React, no Supabase (web/today.test.mjs). The rules are the ones the review desk and the
   schedule already use (lib/postReview.js, lib/slots.js), so Papan never says something those pages do not. */
import { hardCount, langOf, platformsOf, scan, scanMedia, textOf } from "./compliance.js";
import { approveBy, checkList, reviewPost, reviewQueue } from "./postReview.js";
import { addDays, clashes, coverage, duplicatesOf, failedChannels, isPastDue, myt, resendChannels } from "./slots.js";
import { SOURCES, lightOf } from "./sourceLights.js";

/** The drafts to approve first: { groups, shown, more, missed }. Groups are reviewQueue's (the publisher's run each must be approved
    before). The nearest run is always shown whole, however many wait for it: a cut there would hide the very posts this list is for.
    Later runs are added until about `n` posts are listed. `more` counts the drafts that are not listed, `missed` the ones among them
    whose run has gone. */
export function dueFirst(drafts, now = Date.now(), n = 4) {
  const all = reviewQueue(drafts, now);
  const groups = [];
  let shown = 0;
  for (const g of all) {
    if (!g.by || (groups.length && shown >= n)) continue;
    const posts = groups.length ? g.posts.slice(0, n - shown) : g.posts;
    groups.push({ ...g, posts });
    shown += posts.length;
  }
  return { groups, shown, more: drafts.length - shown, missed: all.find((g) => g.key === "missed")?.posts.length || 0 };
}

/** One line on whether a draft can be approved: { state: "ok" | "note" | "stop", text }. The review desk's own checks, in one sentence.
    `byId` holds the pictures the page has loaded; one it has not loaded is never called missing. */
export function approvalLine({ post, posts, byId = {}, mediaRows = [], brand, indoExtra, t, isSearch, now = Date.now() }) {
  const reg = brand?.regulab || null;
  const ids = post.media_ids || [];
  const rows = ids.map((id) => byId[id]).filter(Boolean);
  const loaded = rows.length === ids.length;
  const flags = scan({ ...post, media: rows.filter((m) => m.status === "done").map(scanMedia) }, reg, reg?.schedule, indoExtra);
  const dups = duplicatesOf(post, posts);
  const review = reviewPost({ post, date: post.date, slot: post.slot, posts, flags, dups, mediaRows, mediaIds: ids, state: { checked: loaded, rows }, brand, t, isSearch, now });
  if (review.blocking) return { state: "stop", text: t("{n} perkara menyekat", ["{n} thing blocks it", "{n} things block it"], { n: hardCount(review.shown) }) };
  const list = checkList({ post, review, flags, dups, pages: rows.filter((m) => m.status === "done").length, checked: loaded, date: post.date, slot: post.slot, t });
  const note = list.find((c) => c.state === "note" && (loaded || c.key !== "pictures"));
  return note ? { state: "note", text: `${note.title}: ${note.detail}` } : { state: "ok", text: t("Semua semakan lulus", "All checks passed") };
}

/** Nothing can send this post at its slot any more: the slot has gone, or the last publisher run before a draft's slot has. */
export const missedRun = (p, now = Date.now()) => isPastDue(p, now) || (p.status === "draft" && !!p.date && !!p.slot && !approveBy(p.date, p.slot, now));

/** How a post stands on its slot, for a mark: "failed" (a channel refused it), "missed" (missedRun), else its status. */
export function standing(p, now = Date.now()) {
  if (failedChannels(p).length && !resendChannels(p).length) return "failed";
  if (missedRun(p, now)) return "missed";
  return p.status;
}

/** Today's slots of both streams, in time order: [{ stream, slot, post, state }]. `state` is `standing`, or "empty" for a slot still to come
    that nobody holds. An empty slot that has gone by is not listed: there is nothing left to do about it. */
export function todayRows({ posts, brand, now = Date.now() }) {
  return ["regulab", "linkedin"].flatMap((stream) => {
    const [d] = coverage({ posts, brand, stream, days: 1, now });
    const row = (slot, p) => ({ stream, slot, post: p, state: standing(p, now) });
    return [...d.cells.flatMap((c) => (c.posts.length ? c.posts.map((p) => row(c.slot, p)) : c.gap ? [{ stream, slot: c.slot, post: null, state: "empty" }] : [])),
      ...d.extra.map((p) => row(p.slot, p))];
  }).sort((a, b) => a.slot.localeCompare(b.slot) || b.stream.localeCompare(a.stream));
}

export const GAP_DAYS = 3;                       // an empty slot this close is worth a look; further out it is only room
export const FAILED_DAYS = 14;                   // a channel that failed longer ago than this is history, not something to act on

/** What needs a look today: [{ key, n, ... }], most serious first, [] when nothing does. */
export function attention({ posts, brand, lights, now = Date.now() }) {
  const today = myt(now).date;
  const out = [];
  const failed = posts.filter((p) => p.date && p.date >= addDays(today, -FAILED_DAYS) && ["draft", "approved", "scheduled", "posted"].includes(p.status) && standing(p, now) === "failed")
    .sort((a, b) => `${b.date}${b.slot || ""}`.localeCompare(`${a.date}${a.slot || ""}`));
  if (failed.length) out.push({ key: "failed", n: failed.length, post: failed[0], channels: failedChannels(failed[0]) });
  const missed = posts.filter((p) => missedRun(p, now));
  if (missed.length) out.push({ key: "missed", n: missed.length, post: missed[0] });
  const doubled = clashes(posts).filter((c) => c.date >= today);
  if (doubled.length) out.push({ key: "clash", n: doubled.length, ...doubled[0] });
  const red = SOURCES.map(([id, bm, en]) => ({ id, name: [bm, en], light: lightOf(lights, id, now) })).filter((s) => s.light.light === "red");
  if (red.length) out.push({ key: "source", n: red.length, names: red.map((s) => s.name) });
  const gaps = ["regulab", "linkedin"].flatMap((stream) => coverage({ posts, brand, stream, days: GAP_DAYS, now })
    .flatMap((d) => d.cells.filter((c) => c.gap).map((c) => ({ stream, date: d.date, slot: c.slot, domain: (d.domains || [])[0] || "" }))))
    .sort((a, b) => `${a.date}${a.slot}`.localeCompare(`${b.date}${b.slot}`));
  if (gaps.length) out.push({ key: "gap", n: gaps.length, ...gaps[0] });
  return out;
}

/** "2 hari", "7 jam 48 minit", "12 minit": whole minutes, in the page's language. */
export function leftWords(ms, t) {
  const m = Math.max(0, Math.floor(ms / 60_000));
  const d = Math.floor(m / 1440), h = Math.floor(m / 60), mm = m % 60;
  if (d) return t("{n} hari", ["{n} day", "{n} days"], { n: d });
  return h ? t("{h} jam {m} minit", "{h} h {m} min", { h, m: mm }) : t("{m} minit", "{m} min", { m: mm });
}

/** The words a card shows for a post: its hook, else the first line of its caption. */
export const headline = (p) => p.hook || textOf(p, platformsOf(p)[0], langOf(p)).split("\n")[0] || "";
