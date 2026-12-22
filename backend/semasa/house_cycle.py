"""The house cycle (Wan, 16 Dec 2026): which design each ws.regulab post is drawn in, in turn.

  "jadikan template canva tadi as default ... buatkan order 9 posting teal next 9 posting green next 9 posting black ...
   teruskan siri kak lin tapi buatkan 3 posting (teal > siri kak lin > green > siri kak lin > black > siri kak lin) - repeat,
   make it aesthetic"; "ingat kak lin hanya masuk selepas 9 posting setiap template dah posted"; "video slot keluarkan".

So the ws.regulab slots run, in time order, a round of 36 posts and then again:

    9 in the Teal house style, 3 Kak Lin Tanya episodes, 9 in Green, 3 Kak Lin, 9 in Black, 3 Kak Lin

A Kak Lin episode is a four-panel comic poster of the series "kak-lin-tanya", framed in the colour of the block it follows
(comic.frame, `theme`). A house-style post keeps its slot's shape: a comic carousel stays a comic carousel (the comic page is kept
inside the carousel, "kekalkan komik"), anything else is a carousel. A video slot is no part of it (Wan makes a film when he wants
one and asks for it on Telegram); a slot still marked video is skipped, as it always was.

WHERE A POST SITS IN THE ROUND is read from the posts the cycle itself wrote (each carries `brief.house`), in slot order, counting
only the ones still alive: a rejected post, or an idea that failed, gives its place back. The blocks fill in time order, so a Kak
Lin episode always sits AFTER the nine posts of its block: it can only go out once those nine have gone out before it. Posts the
cycle did not write (made by hand, or before the cycle) are not counted and do not move it.

Off unless `settings.house_cycle.enabled` is exactly true. Nothing here writes, approves or posts: `next_for` only answers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import db
from .log import get_logger

log = get_logger("semasa.house_cycle")

KEY = "house_cycle"
KAKLIN = "kaklin"
SERIES = "kak-lin-tanya"
PHASES: tuple[str, ...] = ("teal", KAKLIN, "green", KAKLIN, "black", KAKLIN)
SIZE: dict[str, int] = {"teal": 9, "green": 9, "black": 9, KAKLIN: 3}
LOOKS: tuple[str, ...] = ("teal", "green", "black")
ROUND = sum(SIZE[p] for p in PHASES)            # 36
READ_LIMIT = 400                                # the newest ideas read for the ledger: a round is 36, so this is many rounds


@dataclass(frozen=True)
class Turn:
    """What the next post of the round is: `house` is a look ("teal", "green", "black") or "kaklin"; `frame` is the colour a
    Kak Lin episode wears (the block it follows); `place` counts from 1 inside the block (for the log and the idea's pill)."""
    house: str
    frame: str
    place: int

    @property
    def kaklin(self) -> bool:
        return self.house == KAKLIN


def enabled(settings: dict[str, Any]) -> bool:
    raw = settings.get(KEY)
    return isinstance(raw, dict) and raw.get("enabled") is True


def walk(houses: list[str]) -> Turn:
    """The turn after the given houses, in slot order. Only a house that is the block's own advances it: a stray entry (a
    Kak Lin made by hand in the middle of a block, a block's look chosen again by hand) is not counted."""
    phase, count = 0, 0
    for h in houses:
        if h != PHASES[phase]:
            continue
        count += 1
        if count >= SIZE[PHASES[phase]]:
            phase, count = (phase + 1) % len(PHASES), 0
    house = PHASES[phase]
    frame = PHASES[phase - 1] if house == KAKLIN else house
    return Turn(house=house, frame=frame, place=count + 1)


def _key(entry: tuple[str, str, str]) -> tuple[str, str]:
    return entry[0], entry[1]


class Ledger:
    """The live posts the cycle wrote for one stream: (date, slot, house), in slot order. `next_for(date, slot)` answers for a
    free position from the entries BEFORE it; `add` records what was just written, so one run fills several slots in turn."""

    def __init__(self, entries: list[tuple[str, str, str]] | None = None):
        self.entries = sorted(entries or [], key=_key)

    @classmethod
    def read(cls, store: Any, stream: str = "regulab") -> Ledger:
        try:
            ideas = (store.table(db.IDEAS).select("id,brief,status").eq("stream", stream).order("created_at", desc=True)
                     .limit(READ_LIMIT).execute().data or [])
        except Exception as exc:  # noqa: BLE001 - an unreadable ledger starts the round again rather than stopping autofill
            log.warning("house cycle: ideas not read (%s): the round starts again", str(exc)[:120])
            return cls()
        mine = {}
        for i in ideas:
            b = i.get("brief") if isinstance(i.get("brief"), dict) else {}
            house, pos = b.get("house"), b.get("position") if isinstance(b.get("position"), dict) else {}
            if house in PHASES and pos.get("date") and pos.get("slot") and i.get("status") not in ("rejected", "failed"):
                mine[i["id"]] = [str(pos["date"]), str(pos["slot"]), str(house)]
        if mine:
            try:
                posts = (store.table(db.POSTS).select("idea_id,date,slot,status").in_("idea_id", list(mine))
                         .execute().data or [])
            except Exception as exc:  # noqa: BLE001 - the ideas' own positions stand in
                log.info("house cycle: posts not read (%s)", str(exc)[:120])
                posts = []
            for p in posts:
                e = mine.get(p.get("idea_id"))
                if e is None:
                    continue
                if p.get("status") == "rejected":
                    mine.pop(p["idea_id"], None)            # a rejected post gives its place in the round back
                elif p.get("date") and p.get("slot"):
                    e[0], e[1] = str(p["date"]), str(p["slot"])    # a post moved by hand sits where it now is
        return cls([tuple(e) for e in mine.values()])

    def next_for(self, date: str, slot: str) -> Turn:
        return walk([h for d, s, h in self.entries if (d, s) < (date, slot)])

    def add(self, date: str, slot: str, house: str) -> None:
        self.entries = sorted([*self.entries, (date, slot, house)], key=_key)


def shape(turn: Turn, slot_fmt: str) -> str:
    """The slot format a post takes in this turn: a Kak Lin episode is a comic (one four-panel poster); a house-style post keeps
    a comic carousel (the comic stays inside the carousel) and is a carousel otherwise."""
    if turn.kaklin:
        return "comic"
    return "comic_carousel" if slot_fmt == "comic_carousel" else "carousel"


DRAWN_LOOK = "teal"      # Wan, 22 Dec 2026: "all draft use first attachment" (the Teal Canva set); the round is still counted


def brief_for(turn: Turn) -> dict[str, Any]:
    """What the idea's brief carries for its turn. `house` marks the post as the cycle's (the ledger reads it back)."""
    if turn.kaklin:
        return {"house": KAKLIN, "house_place": turn.place, "comic": {"series": SERIES, "frame": DRAWN_LOOK}}
    return {"house": turn.house, "house_place": turn.place, "look": DRAWN_LOOK}
