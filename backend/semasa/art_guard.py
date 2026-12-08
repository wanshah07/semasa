"""A draft is never put in front of Wan without its artwork (Wan, 7 Dec 2026: "please check why the draft issue to telegram do
not have carousel or single card, make it guard").

What happened: on 6 Dec the image maker's key was refused for four hours, so 47 drafts ended with only errored picture jobs.
push_new_drafts announced a draft whose job had errored "with a note" and ONCE (semasa_telegram_sent), so 27 reached Telegram
as a bare caption and were never sent again when their pictures were redrawn. This module is the guard:

  art_state     ready (pictures or a film are drawn) | drawing (a job is queued or running) | missing (nothing, nothing coming)
  requeue_art   a missing draft's errored picture jobs go back to pending, a few a run and at most RETRIES times each
  alert_missing ONE Telegram line about drafts the guard is holding back, once per draft per ALERT_EVERY

A draft is announced and reminded only when it is `ready`. One announced without artwork (semasa_telegram_sent.artwork = 0,
supabase/102) is sent again, once, when its artwork exists. Nothing here writes a post's status: Wan's tap is still the gate.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from . import db
from . import telegram_tools as tt

log = logging.getLogger(__name__)

RETRIES = 2                       # times the guard puts one errored picture job back to pending (each costs image credit)
REQUEUE_PER_RUN = 4               # picture jobs put back per run: a dead maker is never hammered, the rest follow later
ALERT_EVERY = timedelta(hours=12)
JUST_WRITTEN = timedelta(minutes=2)


def needs_art(store: Any, post: dict[str, Any], has_rows: bool) -> bool:
    """A ws.regulab post is always a picture. A LinkedIn post may be words alone (the page's attach box), so it is held back
    only when it has picture jobs of its own: a draft that asked for artwork and has none."""
    return post.get("stream") != "linkedin" or has_rows


def art_state(store: Any, post: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """{"state": ready|drawing|missing|none, "pictures": n, "urls": the picture addresses, "failed": [errored media rows]}."""
    from .publisher import media_for, pictures_of, video_of
    now = now or datetime.now(UTC)
    media = media_for(store, [str(i) for i in (post.get("media_ids") or [])])
    jobs = (store.table(db.MEDIA).select("id,status,provider,attempts,meta,type,mode,generated_media_url")
            .eq("post_id", post["id"]).execute().data or [])
    # a job just finished may not be on the post's media_ids yet (the worker attaches it): its own pictures count at once
    done = {m["id"]: m for m in [*media, *jobs] if m.get("status") == "done" and m.get("id")}
    urls = [u for m in done.values() for u in pictures_of(m)]
    pics = len(urls) + sum(1 for m in done.values() if video_of(m))
    live = [m for m in media if m.get("status") not in ("done", "error")] + \
        [j for j in jobs if j.get("status") in ("pending", "processing") and (j.get("provider") or "") != "unsplash"]
    failed = [j for j in jobs if j.get("status") == "error"] + [m for m in media if m.get("status") == "error"]
    if not needs_art(store, post, bool(media or jobs)):
        state = "none"
    elif not pics and any((j.get("provider") or "") == "unsplash" and j.get("status") == "pending" for j in jobs):
        state = "none"                     # an Unsplash search waits for Wan's pick in Semasa: that is not artwork gone missing
    elif pics:
        state = "ready"
    elif live:
        state = "drawing"
    elif not media and not jobs and str(post.get("created_at") or "") > (now - JUST_WRITTEN).isoformat():
        state = "drawing"                  # written this minute: its picture jobs may not be queued yet
    else:
        state = "missing"
    return {"state": state, "pictures": pics, "failed": failed, "urls": urls, "done": list(done.values())}


def holds_back(store: Any, post: dict[str, Any], now: datetime | None = None) -> bool:
    """True while a draft must not be shown: it needs artwork and has none yet."""
    return art_state(store, post, now)["state"] in ("drawing", "missing")


def requeue_art(store: Any, post: dict[str, Any], failed: list[dict[str, Any]], budget: int) -> int:
    """Put this draft's errored picture jobs back to pending, within `budget` and RETRIES per job. Returns how many it queued.
    The retry count rides in the job's meta (guard_retries) so a dead maker costs RETRIES tries a job, never a loop."""
    n = 0
    for j in failed:
        if n >= budget:
            break
        if not j.get("id") or j.get("status") != "error":
            continue
        meta = dict(j.get("meta") or {})
        tries = int(meta.get("guard_retries") or 0)
        if tries >= RETRIES:
            continue
        meta["guard_retries"] = tries + 1
        got = store.table(db.MEDIA).update({"status": "pending", "attempts": 0, "error": None, "meta": meta}) \
            .eq("id", j["id"]).eq("status", "error").execute().data
        if got:
            n += 1
    if n:
        db.log_event(store, "info", "post", "post.art_requeued", f"Telegram guard: {n} picture job(s) put back to draw: "
                     f"{str(post.get('hook') or post['id'])[:80]}", ref_table=db.POSTS, ref_id=post["id"])
    return n


def hold(store: Any, posts: list[dict[str, Any]], now: datetime | None = None) -> list[dict[str, Any]]:
    """The guard's one pass over drafts that cannot be shown: errored jobs are put back (a few a run), and the drafts that
    stay missing are returned for alert_missing. A draft that is merely drawing is waited for and not returned."""
    now = now or datetime.now(UTC)
    today = (now + timedelta(hours=8)).date().isoformat()
    budget = REQUEUE_PER_RUN
    stuck: list[dict[str, Any]] = []
    for p in posts:
        if str(p.get("date") or today) < today:
            continue                        # a slot already gone: no image credit is spent on it
        try:
            st = art_state(store, p, now)
            if st["state"] != "missing":
                continue
            budget -= requeue_art(store, p, st["failed"], max(0, budget))
            if not st["failed"] or all(int((j.get("meta") or {}).get("guard_retries") or 0) >= RETRIES for j in st["failed"]):
                stuck.append(p)             # nothing left the guard may retry: Wan is told, once
        except Exception as exc:  # noqa: BLE001 - one draft that cannot be read never stops the rest
            log.warning("artwork guard on %s: %s", str(p.get("id"))[:8], str(exc)[:160])
    return stuck


def bare_posts(store: Any) -> list[dict[str, Any]]:
    """Drafts already announced WITHOUT artwork (semasa_telegram_sent.artwork = 0): the guard keeps drawing them."""
    from . import telegram_bot as tb
    ids = [r["post_id"] for r in store.table(tb.SENT).select("post_id").eq("artwork", 0).execute().data or []]
    if not ids:
        return []
    return store.table(db.POSTS).select("*").in_("id", ids).in_("status", ["draft", "approved"]).execute().data or []


def alert_missing(store: Any, bot: Any, chat: int, stuck: list[dict[str, Any]], now: datetime | None = None) -> int:
    """ONE message naming the drafts held back with no artwork the guard can get, each at most once per ALERT_EVERY."""
    if not stuck:
        return 0
    now = now or datetime.now(UTC)
    seen = dict(tt.chat_state(store).get("art_alerted") or {})
    fresh = [p for p in stuck if str(seen.get(p["id"]) or "") < (now - ALERT_EVERY).isoformat()]
    if not fresh:
        return 0
    lines = [f"• {p.get('date') or '—'} {p.get('slot') or ''} · {str(p.get('hook') or p['id'])[:60]}" for p in fresh[:8]]
    more = f"\n… dan {len(fresh) - 8} lagi" if len(fresh) > 8 else ""
    bot.send(chat, "🛑 Draf ini tidak dihantar kepada anda kerana tiada carousel atau kad tunggal (gambar gagal dijana dan "
                   "sudah dicuba semula):\n" + "\n".join(lines) + more +
             "\n\nBuka Semasa dan tekan 🔄 Redraw pada setiap satu; ia dihantar ke sini sebaik sahaja gambarnya siap.")
    stamp = now.isoformat()
    kept = {k: v for k, v in seen.items() if str(v) >= (now - timedelta(days=3)).isoformat()}
    kept.update({p["id"]: stamp for p in fresh})
    tt.save_chat_state(store, {"art_alerted": kept})
    return len(fresh)


RESEND_PER_RUN = 3
RESEND_EVERY_HOURS = 2     # one batch of re-sends every two hours, never one per media run
QUIET_FROM, QUIET_TO = 23, 7       # the same quiet hours as the reminders, Malaysia time


def resend_with_artwork(store: Any, bot: Any, link: dict[str, Any], now: datetime | None = None,
                        limit: int = RESEND_PER_RUN) -> int:
    """A draft announced bare (semasa_telegram_sent.artwork = 0) whose artwork now exists is sent again, ONCE, with its
    pictures: send_draft writes the picture count back, so it is never sent a second time for the same reason."""
    from . import telegram_bot as tb
    now = now or datetime.now(UTC)
    hour = (now + timedelta(hours=8)).hour
    if not tb.draft_alerts_on(store) or hour >= QUIET_FROM or hour < QUIET_TO:
        return 0
    if not tb._batch_due(store, "resend_batch_at", now, RESEND_EVERY_HOURS):
        return 0
    rows = store.table(tb.SENT).select("post_id").eq("artwork", 0).not_.is_("message_id", "null").execute().data or []
    ids = [r["post_id"] for r in rows]
    if not ids:
        return 0
    posts = store.table(db.POSTS).select("*").in_("id", ids).in_("status", ["draft", "approved"]).execute().data or []
    from . import stream_pause
    if stream_pause.linkedin_paused(store):
        posts = [p for p in posts if not stream_pause.held(p)]      # LinkedIn on hold: nothing of it is sent again
    posts.sort(key=lambda p: (str(p.get("date") or "9999"), str(p.get("slot") or "")))
    n = 0
    for p in posts:
        if n >= limit:
            break
        if art_state(store, p, now)["state"] != "ready":
            continue
        if (store.table(db.POSTS).select("status").eq("id", p["id"]).limit(1).execute().data or [{}])[0].get("status") not in (
                "draft", "approved"):
            continue                      # rejected or posted since: never sent again
        try:
            tb.send_draft(store, bot, int(link["chat_id"]), p, now,
                          intro="🖼 Gambar draf ini kini siap (sebelum ini dihantar tanpa gambar)")
            n += 1
            db.log_event(store, "info", "post", "post.resent_with_art", "Telegram: draf dihantar semula dengan gambarnya: "
                         f"{str(p.get('hook') or p['id'])[:80]}", ref_table=db.POSTS, ref_id=p["id"])
        except Exception as exc:  # noqa: BLE001 - tried again on the next run
            log.warning("resend of %s: %s", str(p["id"])[:8], str(exc)[:160])
    if n:
        tt.save_chat_state(store, {"resend_batch_at": now.isoformat()})
    return n
