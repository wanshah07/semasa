"""LinkedIn on hold (Wan, 7 Dec 2026: "Stop and pause all draft and queue for linkedn until I inform").

One switch, the settings row `linkedin` = {"paused": true}, and every place that makes, draws, shows or sends a LinkedIn post
reads it: no LinkedIn idea is written into a draft (ideas.claim), the empty-slot filler writes none (autofill), no picture
job of a LinkedIn draft is drawn (db.claim_pending), Telegram announces, reminds and re-sends none (telegram_bot, art_guard)
and the publisher hands no approved LinkedIn post to Zernio or Composio and moves none to a new slot (publisher.run).
Nothing is deleted, rejected or re-statused: the drafts and approvals stay exactly as they are, and set `paused` to false
(or delete the row) and everything carries on from where it stopped. A post past its slot when the pause ends is moved
to the next free slot by the publisher's rollforward as usual."""
from __future__ import annotations

from typing import Any

KEY = "linkedin"


def linkedin_paused(store: Any = None, settings: dict[str, Any] | None = None) -> bool:
    """True while Wan has LinkedIn on hold. `settings` (the publisher's dict of every row) is read when given, else the row."""
    if settings is not None:
        return ((settings.get(KEY) or {}) if isinstance(settings.get(KEY), dict) else {}).get("paused") is True
    if store is None:
        return False
    try:
        rows = store.table("semasa_settings").select("value").eq("key", KEY).execute().data or []
    except Exception:  # noqa: BLE001 - a settings read that fails never stops the worker; it carries on as before
        return False
    return bool(rows) and (rows[0].get("value") or {}).get("paused") is True


def held(row: dict[str, Any]) -> bool:
    """Is this row (a post, an idea or a media job) LinkedIn's?"""
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    return (row.get("stream") or meta.get("stream")) == "linkedin"
