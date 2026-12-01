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
    r"\b(?:scien\w*|chemi\w*|medic\w*|drugs?|pharma\w*|vaccin\w*|antibiotic\w*|penicillin|insulin|disease|health\w*|hospital|"
    r"cosmetic\w*|skin|soap|perfume|food|nutrition|vitamin\w*|halal|patent\w*|treaty|regulat\w*|safety|laborator\w*|"
    r"discover\w*|invent\w*|molecule|element|nobel|malaysia\w*|malaya|kuala lumpur|asean|brunei|borneo|sabah|sarawak|"
    r"consumer|islam\w*|muslim\w*|mecca|medina|prophet|quran|mosque|caliph\w*|ottoman|spice\w*|trade|textile\w*)\b", re.I)
# not for a Malaysian Muslim business audience (the writer refuses these as "no fit", so they are never offered)
OFF_LIMITS = re.compile(
    r"\b(?:same-sex|gay|lesbian|lgbt\w*|homosexual\w*|civil\s+partnerships?|casino\w*|gambl\w*|lotter\w*|alcohol\w*|"
    r"brewer\w*|beer|wine|whisk(?:e)?y|pork|pornograph\w*|nude|nightclub\w*|prostitut\w*|abortion\w*|concert|festival)\b", re.I)
# an event to leave out while anything else exists: this is a brand's feed, not a chronicle of atrocities
GRIM = re.compile(
    r"\b(?:killed|killing|murder\w*|massacre\w*|shoot\w*|shooting|gunman|bomb\w*|terror\w*|attack\w*|genocide|execut\w*|assassinat\w*|"
    r"suicide|crash\w*|died|dead|death\w*|casualt\w*|war|battle|invasion|riot\w*|hostage\w*|torture\w*|rape\w*|"
    r"abduct\w*)\b", re.I)


_CACHE: dict[tuple[int, int], tuple[float, list[dict[str, Any]]]] = {}
KEEP_SECONDS, RETRY_SECONDS = 6 * 3600, 600      # a good answer for six hours, a failed one (429, down) for ten minutes


def events(month: int, day: int, get: Any = None) -> list[dict[str, Any]]:
    """The feed's events for one date, newest first. Never raises: a feed that does not answer is no history today. The answer is
    kept (the autofill runs every few minutes, and the feed answers 429 to a caller that asks for a dozen dates in a row)."""
    import time
    hit = _CACHE.get((month, day))
    if hit and hit[0] > time.time() and get is None:
        return hit[1]
    found = _read(month, day, get)
    if get is None:
        _CACHE[(month, day)] = (time.time() + (KEEP_SECONDS if found else RETRY_SECONDS), found)
    return found


def _read(month: int, day: int, get: Any = None) -> list[dict[str, Any]]:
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


def hits(text: str) -> int:
    """How many different words of this audience's world the text holds."""
    return len({m.group(0).lower() for m in RELEVANT.finditer(text)})


MAX_REFUSED = 3          # a date whose three best events a writer has already refused gets no history today


def choose(found: list[dict[str, Any]], skip: set[str] | None = None) -> dict[str, Any] | None:
    """The event to write: one with a page to read that no writer has refused, that is not grim or off limits for a Malaysian
    Muslim business audience, preferring the ones about this audience's world (science, medicine, food, trade, rules, Islam,
    Malaysia), the newer year breaking a tie. Every date has an event, so relevance only ranks, it never excludes.
    A refused page is skipped (idea_failures.skipped): on 1 Dec a Civil Partnership Act and a Frank Zappa concert were drawn,
    refused by the writer and drawn again about 100 times each in three hours, because nothing remembered the refusal. After
    MAX_REFUSED refusals for one date there is no history that day: the date is better empty than a loop."""
    skip = skip or set()
    if sum(1 for e in found if e.get("page") in skip) >= MAX_REFUSED:
        return None
    pool = [e for e in found if e.get("page") and e["page"] not in skip and not GRIM.search(e["text"])
            and not OFF_LIMITS.search(e["text"])]
    return max(pool, key=lambda e: (hits(e["text"]), e["year"]), default=None)


def item_for(date: str, get: Any = None, now: datetime | None = None, skip: set[str] | None = None) -> dict[str, Any] | None:
    """The candidate for one date (YYYY-MM-DD), shaped like a feed item, or None when the feed gave nothing fit. `skip` holds the
    pages a writer already refused (idea_failures.skipped): the next best event is offered instead."""
    d = datetime.strptime(date, "%Y-%m-%d")
    event = choose(events(d.month, d.day, get), skip)
    if not event:
        return None
    when = f"{d.day} {MONTHS[d.month - 1]}"
    return {"id": f"history:{date}", "section": "history", "source": SOURCE, "kind": "history",
            "title": f"{when} {event['year']}: {event['text']}"[:300], "url": event["page"],
            "summary": (f"Hari ini, {when}, dalam sejarah. Tahun {event['year']}: {event['text']} "
                        f"(Sumber: laman Wikipedia yang dipautkan.)"),
            "why": None, "domain": None, "raw": {"history_date": date, "year": event["year"]},
            "published_at": None, "created_at": (now or datetime.now(UTC)).isoformat(), "open": True, "history_date": date}
