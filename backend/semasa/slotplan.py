"""The slots a stream posts on for one date (Wan, 25 Dec 2026: "start trial", three posts a day for two weeks).

`brand.<stream>.slots` is the everyday list. `brand.<stream>.trial` = {"from": "2026-12-27", "to": "2027-01-09",
"slots": ["11:45", "16:00", "19:00"]} replaces it between those two dates (both included, Malaysia time) and at no other time:
the day after `to` the everyday slots are back by themselves. Auto-fill, the next-free-slot search, Telegram's move and the page
(web/src/lib/slots.js slotsOn, the same rule) all ask here, so none of them fills a slot the trial leaves empty on purpose.
A trial that cannot be read is no trial: the everyday slots stand. Nothing here writes, approves or posts.
"""

from __future__ import annotations

import re
from typing import Any

DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def everyday(brand: dict[str, Any], stream: str) -> list[str]:
    cfg = (brand or {}).get(stream) or {}
    return sorted(cfg.get("slots") or (["08:00", "13:00", "21:00"] if stream == "regulab" else ["06:00"]))


def trial(brand: dict[str, Any], stream: str) -> dict[str, Any] | None:
    """The stream's trial, checked: {"from", "to", "slots"}, or None."""
    raw = ((brand or {}).get(stream) or {}).get("trial")
    if not isinstance(raw, dict):
        return None
    start, end = str(raw.get("from") or ""), str(raw.get("to") or "")
    listed = raw.get("slots") if isinstance(raw.get("slots"), list) else []
    slots = sorted({str(s) for s in listed if CLOCK.match(str(s))})
    if not DAY.match(start) or not DAY.match(end) or start > end or not slots:
        return None
    return {"from": start, "to": end, "slots": slots}


def slots_on(brand: dict[str, Any], stream: str, date: Any) -> list[str]:
    """The slots of `stream` on `date` (YYYY-MM-DD), in time order."""
    now = trial(brand, stream)
    if now and now["from"] <= str(date or "")[:10] <= now["to"]:
        return now["slots"]
    return everyday(brand, stream)
