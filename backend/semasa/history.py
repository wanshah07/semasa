"""Hari ini dalam sejarah: one historical fact for every date (Wan, 30 Nov 2026: "masukkan fakta sejarah pasal tarikh, setiap
hari ada sejarah").

The source is Wikipedia's "On this day" feed (api.wikimedia.org), which lists dated events for any month and day, each with the
year and the page it came from. Nothing is written from memory: the fact, its year and its page are the feed's own, so the idea
carries a link the writer reads and a post can be checked against. Autofill puts ONE such item on the first free slot of each
date (ws.regulab only: LinkedIn never cites an encyclopaedia, rule 7), chosen here.

The choice is plain and deterministic: events about science, medicine, chemistry, food, trade, law or Malaysia are preferred
(this audience's own world), a violent or grim event is left out whenever anything else exists, and a tie goes to the more
recent year. The same date always gives the same event, so a rejected one is not redrawn as a different one by chance but is
skipped by autofill's own memory of what was written (the idea row stays).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import requests

from .log import get_logger

log = get_logger("semasa.history")

FEED = "https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/events/{month:02d}/{day:02d}"
UA = "semasa-worker/1.0 (ws.regulab content; contact via the repository)"
SOURCE = "Wikipedia (On this day)"
MONTHS = ("Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos", "September", "Oktober", "November", "Disember")

# what this audience works in or reads about: a chemist, a brand owner, a regulator-watcher in Malaysia
RELEVANT = re.compile(
    r"\b(?:scien\w*|chemi\w*|medic\w*|medicine|drugs?|pharma\w*|vaccin\w*|antibiotic\w*|penicillin|insulin|disease|health\w*|"
    r"hospital|cosmetic\w*|skin|soap|perfume|food|nutrition|vitamin\w*|halal|trade|patent\w*|law|act|treaty|regulat\w*|"
    r"standard\w*|safety|laborator\w*|discover\w*|invent\w*|molecule|element|nobel|malaysia\w*|malaya|kuala lumpur|asean|"
    r"singapore|brunei|borneo|sabah|sarawak|consumer|market|bank|economy|currency|company|founded)\b", re.I)
# an event to leave out while anything else exists: this is a brand's feed, not a chronicle of atrocities
GRIM = re.compile(
    r"\b(?:killed|killing|murder\w*|massacre\w*|shoot\w*|shooting|gunman|bomb\w*|terror\w*|attack\w*|genocide|execut\w*|assassinat\w*|"
    r"suicide|crash\w*|died|dead|death\w*|casualt\w*|war|battle|invasion|riot\w*|hostage\w*|torture\w*|rape\w*|"
    r"abduct\w*)\b", re.I)


def events(month: int, day: int, get: Any = None) -> list[dict[str, Any]]:
    """The feed's events for one date, newest first. Never raises: a feed that does not answer is no history today."""
    try:
        res = (get or requests.get)(FEED.format(month=month, day=day), headers={"User-Agent": UA}, timeout=20)
        if getattr(res, "status_code", 200) != 200:
            return []
        data = res.json()
    except Exception as exc:  # noqa: BLE001
        log.info("history feed not read for %02d-%02d (%s)", month, day, str(exc)[:100])
        return []
    out = []
    for e in data.get("events") or []:
        text = str(e.get("text") or "").strip()
        year = e.get("year")
        if not text or not isinstance(year, int):
            continue
        page = next((p.get("content_urls", {}).get("desktop", {}).get("page") for p in (e.get("pages") or [])
                     if isinstance(p, dict) and p.get("content_urls", {}).get("desktop", {}).get("page")), None)
        out.append({"year": year, "text": text, "page": page})
    return out


def choose(found: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The event to write: one with a page to read, relevant to this audience, not grim; the most recent year breaks a tie."""
    pool = [e for e in found if e.get("page")]
    if not pool:
        return None
    calm = [e for e in pool if not GRIM.search(e["text"])] or pool
    return max(calm, key=lambda e: (bool(RELEVANT.search(e["text"])), e["year"]))


def item_for(date: str, get: Any = None, now: datetime | None = None) -> dict[str, Any] | None:
    """The candidate for one date (YYYY-MM-DD), shaped like a feed item, or None when the feed gave nothing."""
    d = datetime.strptime(date, "%Y-%m-%d")
    event = choose(events(d.month, d.day, get))
    if not event:
        return None
    when = f"{d.day} {MONTHS[d.month - 1]}"
    return {"id": f"history:{date}", "section": "history", "source": SOURCE, "kind": "history",
            "title": f"{when} {event['year']}: {event['text']}"[:300], "url": event["page"],
            "summary": (f"Hari ini, {when}, dalam sejarah. Tahun {event['year']}: {event['text']} "
                        f"(Sumber: laman Wikipedia yang dipautkan.)"),
            "why": None, "domain": None, "raw": {"history_date": date, "year": event["year"]},
            "published_at": None, "created_at": (now or datetime.now(UTC)).isoformat(), "open": True, "history_date": date}
