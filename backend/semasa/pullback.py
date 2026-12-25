"""Pull a scheduled post back to draft so Wan can edit it (supabase/076; Wan, 10 Nov 2026: "make sure aku boleh ubah post untuk
ws.regulab atau linkedin").

The page asks by inserting a row in semasa_post_pullbacks. This worker (pullback.yml, woken by the database) does what the
browser cannot, because the keys live here:

  * a post with ANY channel already published is refused, with the reason on the row: nothing can unpublish a sent post;
  * a channel held by Buffer is refused too (Buffer is the idle backup now: delete it there first);
  * otherwise every Zernio post of it is deleted (already gone counts as deleted), and the post goes back to DRAFT with its
    date and slot kept and every channel record cleared. It must be approved again: an edited post is never sent on the strength
    of an approval for different words.

MOVED, NOT EDITED (Wan, 25 Dec 2026: "start trial"). A row that carries `to_date` and `to_slot` asks for something smaller: the
same approved words at another slot. The Zernio copies are taken out the same way, the post gets the new position and goes back to
APPROVED (the approval is for its words, which nobody touched), and the publisher queues it again. Only a session with the service
key writes such a row (supabase/112: the page's own rows may not carry a slot). A move waits while another post holds the slot it
goes to, so a whole plan can be asked for at once in any order; one that never comes free is refused and stays where it was.
A post due within MOVE_MARGIN is never moved: there would be no time to queue it again.

Nothing else on the post is touched. A failure part-way leaves the post as it was and says why: the next ask tries again.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from . import db, publisher, rollforward, senders
from .config import SupabaseSettings
from .log import get_logger

log = get_logger("semasa.pullback")
TABLE = "semasa_post_pullbacks"
MOVE_MARGIN = timedelta(hours=2)       # rerender.MARGIN: a post due sooner is left alone
READ = 300                             # rows one run reads: a two-week plan is about ninety moves
WAITING = "waiting"


def _finish(store: Any, row: dict[str, Any], state: str, note: str, now: datetime) -> None:
    store.table(TABLE).update({"state": state, "note": note[:500], "done_at": now.isoformat()}).eq("id", row["id"]).execute()


def pull_back(store: Any, row: dict[str, Any], clients: dict[str, Any], now: datetime) -> str:
    """One request: 'done' or 'refused'. Never raises: the reason is written on the row."""
    posts = store.table(db.POSTS).select("id,status,published").eq("id", row["post_id"]).limit(1).execute().data or []
    if not posts:
        _finish(store, row, "refused", "the post no longer exists", now)
        return "refused"
    post = posts[0]
    if post.get("status") != "scheduled":
        why = ("it has been published and cannot be taken back" if post.get("status") == "posted"
               else f"it is {post.get('status')}, not scheduled: it can already be edited")
        _finish(store, row, "refused", why, now)
        return "refused"
    records = {ch: rec for ch, rec in (post.get("published") or {}).items() if isinstance(rec, dict)}
    sent = sorted(ch for ch, rec in records.items() if rec.get("status") == "sent")
    if sent:
        _finish(store, row, "refused", f"already published on {', '.join(sent)}: a published post cannot be taken back", now)
        return "refused"
    for ch, rec in records.items():
        if not str(rec.get("route") or "").startswith("zernio"):
            _finish(store, row, "refused", f"{ch} is held by {rec.get('route') or 'another service'}: delete it there first, "
                    "then ask again", now)
            return "refused"
    hub = clients.get("zernio")
    if records and hub is None:
        _finish(store, row, "refused", "no Zernio sender is set up on this worker (its key is missing)", now)
        return "refused"
    for ch, rec in records.items():
        try:
            hub.delete(rec["id"], rec.get("account") or "")
        except (senders.SendError, KeyError) as exc:
            _finish(store, row, "refused", f"{ch}: Zernio would not take it out of the queue ({str(exc)[:160]}); the channels "
                    "after it were not touched", now)
            return "refused"
        # the app's log, not semasa_publish_log: that table's CHECK has no 'pulled_back' action, so the insert failed AFTER
        # Zernio had deleted the post and the request was refused with the post still "scheduled" (11 Nov 2026, eb328516)
        db.log_event(store, "info", "publish", "publish.pulled_back", f"{ch}: ditarik balik untuk disunting",
                     ref_table=db.POSTS, ref_id=post["id"], detail={"channel": ch, "zernio_id": rec.get("id")})
    store.table(db.POSTS).update({"status": "draft", "published": {}, "errors": {}, "approved_by": None, "approved_at": None}) \
        .eq("id", post["id"]).eq("status", "scheduled").execute()
    queued = ", ".join(records) or "no channel was queued"
    _finish(store, row, "done", f"back to draft: {queued}; approve it again after the edit", now)
    return "done"


def move_queued(store: Any, row: dict[str, Any], clients: dict[str, Any], now: datetime) -> str:
    """One request with a new slot: 'done', 'refused', or WAITING while another post still holds that slot (nothing touched)."""
    posts = store.table(db.POSTS).select("*").eq("id", row["post_id"]).limit(1).execute().data or []
    if not posts:
        _finish(store, row, "refused", "the post no longer exists", now)
        return "refused"
    post, date, slot = posts[0], str(row["to_date"])[:10], str(row["to_slot"] or "")
    records = {ch: rec for ch, rec in (post.get("published") or {}).items() if isinstance(rec, dict)}
    was, due = rollforward.due_utc(post.get("date"), post.get("slot")), rollforward.due_utc(date, slot)
    hub, why = clients.get("zernio"), ""
    if (str(post.get("date"))[:10], post.get("slot")) == (date, slot):
        _finish(store, row, "done", "it is at that slot already", now)
        return "done"
    if post.get("status") not in ("approved", "scheduled"):
        why = f"it is {post.get('status')}: only an approved or scheduled post is moved here"
    elif due is None or due < now + MOVE_MARGIN:
        why = f"{date} {slot} is too close or is not a real moment"
    elif was is not None and records and was < now + MOVE_MARGIN:
        why = "it goes out too soon to be moved safely"
    elif any(rec.get("status") != "scheduled" for rec in records.values()):
        why = "a channel has already gone out, failed or is being sent: only a post still wholly in the queue is moved"
    elif any(not str(rec.get("route") or "").startswith("zernio") or not rec.get("id") for rec in records.values()):
        why = "a channel is not held by Zernio"
    elif records and hub is None:
        why = "no Zernio sender is set up on this worker (its key is missing)"
    if why:
        _finish(store, row, "refused", why, now)
        return "refused"
    if rollforward.holders(store, {**post, "date": date, "slot": slot}):
        return WAITING
    gone: list[str] = []
    for ch, rec in records.items():
        try:
            hub.delete(rec["id"], rec.get("account") or "")
        except senders.SendError as exc:
            if gone:                  # what was taken out is queued again at the OLD slot by the publisher; the rest stays
                left = {k: v for k, v in (post.get("published") or {}).items() if k not in gone}
                store.table(db.POSTS).update({"published": left, "status": "approved"}).eq("id", post["id"]).execute()
            _finish(store, row, "refused", f"{ch}: Zernio would not take it out of the queue ({str(exc)[:160]}); the post "
                    "stays at its old slot", now)
            return "refused"
        gone.append(ch)
    old = {"date": post.get("date"), "slot": post.get("slot")}
    q = store.table(db.POSTS).update({
        "date": date, "slot": slot, "status": "approved", "published": {}, "errors": {},
        "decisions": [*(post.get("decisions") or []),
                      rollforward.decision("Semasa", row.get("note") or "the posting plan changed", old, date, slot, now)][-50:],
    }).eq("id", post["id"]).in_("status", ["approved", "scheduled"])
    if not gone and post.get("updated_at"):
        q = q.eq("updated_at", post["updated_at"])     # nothing was queued when it was read: the publisher may be queueing it now
    if not q.execute().data:
        _finish(store, row, "refused", "the post changed while it was being moved: ask again", now)
        return "refused"
    db.log_event(store, "info", "publish", "publish.moved", f"Post dipindah: {old['date']} {old['slot']} ke {date} {slot}",
                 ref_table=db.POSTS, ref_id=post["id"],
                 detail={"from": old, "to": {"date": date, "slot": slot}, "channels": gone})
    _finish(store, row, "done", f"moved from {old['date']} {old['slot']} to {date} {slot}; still approved, queued again by the "
            "publisher", now)
    return "done"


def run_moves(store: Any, rows: list[dict[str, Any]], clients: dict[str, Any], now: datetime) -> dict[str, int]:
    """Every move asked for, pass after pass: each post that leaves a slot frees it for the next. Ends when a whole pass moves
    nothing; what is still waiting then is refused with the reason, and stays exactly where it was."""
    counts = {"done": 0, "refused": 0, "failed": 0}
    left = list(rows)
    while left:
        waiting = []
        for row in left:
            try:
                said = move_queued(store, row, clients, now)
            except Exception as exc:  # noqa: BLE001 - one bad request must not stop the others
                log.exception("move of %s failed", row.get("post_id"))
                counts["failed"] += 1
                _finish(store, row, "refused", f"the worker failed: {str(exc)[:200]}", now)
                continue
            if said == WAITING:
                waiting.append(row)
            else:
                counts[said] += 1
        if len(waiting) == len(left):
            for row in waiting:
                _finish(store, row, "refused", f"another post still holds {row['to_date']} {row['to_slot']}", now)
                counts["refused"] += 1
            break
        left = waiting
    return counts


def run(store: Any, now: datetime | None = None, clients: dict[str, Any] | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    rows = store.table(TABLE).select("*").eq("state", "pending").order("requested_at").limit(READ).execute().data or []
    counts = {"done": 0, "refused": 0, "failed": 0}
    if not rows:
        return counts
    if clients is None:
        clients = publisher.make_clients(publisher.load_settings(store))
    moves = [r for r in rows if r.get("to_date")]
    if moves:
        counts = run_moves(store, moves, clients, now)
    for row in (r for r in rows if not r.get("to_date")):
        try:
            counts[pull_back(store, row, clients, now)] += 1
        except Exception as exc:  # noqa: BLE001 - one bad request must not stop the others
            counts["failed"] += 1
            log.exception("pull-back of %s failed", row.get("post_id"))
            try:
                _finish(store, row, "refused", f"the worker failed: {str(exc)[:200]}", now)
            except Exception:  # noqa: BLE001
                pass
    return counts


def main() -> int:
    store = db.client(SupabaseSettings.load())
    log.info("pull-back: %s", run(store))
    return 0


if __name__ == "__main__":
    sys.exit(main())
