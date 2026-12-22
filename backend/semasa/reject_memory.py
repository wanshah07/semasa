"""What Wan rejected, and why, kept longer than the post itself.

A rejected post is deleted 72 hours after the tap (archive.purge_rejected), and autofill read its "never write this again" memory
from those posts, so every rejection was forgotten after three days. Two rows in semasa_log now outlive the post:

  post.reject_memory  written just before the purge deletes it: the idea's source (url, title, summary)
  post.reject_reason  written when Wan taps why, under "Ditolak" in Telegram (Wan, 22 Dec 2026: "start with those two")

`cold_hosts` turns the reasons into one gentle preference: a source site rejected as weak or off-topic COLD_MIN times in the last
COLD_DAYS is written from only after the others of its rank. It is never blocked.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from . import db
from .log import get_logger

log = get_logger("semasa.reject_memory")

REASONS = {"src": "Sumber lemah", "topic": "Tak kena topik", "words": "Ayat / penulisan", "design": "Reka bentuk",
           "dup": "Berulang"}
SOURCE_REASONS = ("src", "topic")      # the two that say something about where the story came from
REASON_EVENT, MEMORY_EVENT = "post.reject_reason", "post.reject_memory"
PREFIX = "rr"                          # callback_data "rr:<code>:<post id>" (well under Telegram's 64 bytes)
COLD_MIN, COLD_DAYS, MEMORY_ROWS = 3, 30, 3000


def buttons(post_id: str) -> list[list[dict[str, str]]]:
    row = [{"text": label, "callback_data": f"{PREFIX}:{code}:{post_id}"} for code, label in REASONS.items()]
    return [row[:2], row[2:4], row[4:]]


def _source(store: Any, post: dict[str, Any]) -> dict[str, Any]:
    """The idea behind a post, as the memory keeps it. Empty for a post with no idea (written by hand, or imported)."""
    idea: dict[str, Any] = {}
    if post.get("idea_id"):
        got = store.table(db.IDEAS).select("source_url,source_title,source_summary").eq("id", post["idea_id"]) \
            .limit(1).execute().data or []
        idea = got[0] if got else {}
    return {"idea_id": post.get("idea_id"), "source_url": str(idea.get("source_url") or ""),
            "title": str(idea.get("source_title") or post.get("hook") or "")[:300],
            "summary": str(idea.get("source_summary") or "")[:600],
            "stream": post.get("stream") or "regulab", "domain": post.get("domain")}


def record_reason(store: Any, post: dict[str, Any], code: str) -> str:
    """Keep Wan's reason. Returns its words, or "" for a code this version does not know."""
    label = REASONS.get(code)
    if not label:
        return ""
    db.log_event(store, "info", "post", REASON_EVENT, f"Sebab ditolak: {label} · {str(post.get('hook') or '')[:80]}",
                 ref_table=db.POSTS, ref_id=post["id"], detail={**_source(store, post), "reason": code})
    return label


def remember(store: Any, post_id: str) -> None:
    """Called by the purge before it deletes a rejected post. Never raises: a memory not written must not stop the purge."""
    try:
        got = store.table(db.POSTS).select("id,idea_id,hook,stream,domain").eq("id", post_id).limit(1).execute().data or []
        if got and got[0].get("idea_id"):
            db.log_event(store, "info", "post", MEMORY_EVENT, f"Diingat: {str(got[0].get('hook') or '')[:80]}",
                         ref_table=db.POSTS, ref_id=post_id, detail=_source(store, got[0]))
    except Exception as exc:  # noqa: BLE001
        log.info("rejected post %s not remembered: %s", post_id, str(exc)[:100])


def _rows(store: Any, events: tuple[str, ...], since: str | None = None) -> list[dict[str, Any]]:
    q = store.table(db.LOG).select("detail,at").in_("event", list(events)).order("at", desc=True).limit(MEMORY_ROWS)
    if since:
        q = q.gte("at", since)
    return [r.get("detail") or {} for r in q.execute().data or []]


def remembered(store: Any) -> list[dict[str, Any]]:
    """The sources of rejected posts that are gone, one per idea. Never raises: a failed read is no memory."""
    try:
        out: dict[str, dict[str, Any]] = {}
        for d in _rows(store, (MEMORY_EVENT,)):
            out.setdefault(str(d.get("idea_id")), d)
        return list(out.values())
    except Exception as exc:  # noqa: BLE001
        log.info("reject memory not read: %s", str(exc)[:100])
        return []


def host_of(url: Any) -> str:
    u = str(url or "")
    return urlparse(u).netloc.lower().removeprefix("www.") if u.startswith(("http://", "https://")) else ""


def cold_hosts(store: Any, now: datetime | None = None) -> set[str]:
    """Sites Wan rejected COLD_MIN or more posts from, as weak or off-topic, in the last COLD_DAYS. A post tapped twice counts
    once, by its newest reason."""
    try:
        since = ((now or datetime.now(UTC)) - timedelta(days=COLD_DAYS)).isoformat()
        newest: dict[str, dict[str, Any]] = {}
        for d in _rows(store, (REASON_EVENT,), since):
            newest.setdefault(str(d.get("idea_id") or d.get("title")), d)
        tally: dict[str, int] = {}
        for d in newest.values():
            host = host_of(d.get("source_url"))
            if host and d.get("reason") in SOURCE_REASONS:
                tally[host] = tally.get(host, 0) + 1
        return {h for h, n in tally.items() if n >= COLD_MIN}
    except Exception as exc:  # noqa: BLE001
        log.info("reject reasons not read: %s", str(exc)[:100])
        return set()
