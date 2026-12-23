"""Hooks and poster looks take their TURN and never repeat (Wan, 20 Nov 2026: "make sure hook sentiasa berubah, tak berulang
dan ikut turutan" and "follow turn not repeat").

Before this the writer was told to pick whichever of the 25 hook shapes fitted the story best, so it picked the same one:
shape 16 ("Semua orang cakap ___, tapi realitinya ___") opened nearly every recent post, and every poster was drawn in the one
default look. Now the next shape and the next look are chosen HERE, from what the stream used last, and the writer is told which.

  * Hooks: the shapes are taken in a fixed turn that goes round the families (1, 6, 16, 21, 2, 7, ...), so two posts in a row
    are never the same shape or even the same family. The writer is given THIS post's shape, two fall-backs for when it cannot
    be filled without inventing a fact, and the hooks of the last posts so it does not echo their opening words.
  * Looks: the Semasa poster looks (hand-drawn, marker, torn paper, colour blocks, neon, cardboard, chalkboard, line map, torn
    strips, grid, Semasa's own) in a fixed turn, skipping the ones Wan has hidden and the last few used. Both streams,
    each on its own turn (Wan, 21 Nov 2026).

Wan's own choice always wins: an idea that names a look keeps it, and a hook style he made from screenshots is rotated the same
way. Nothing here raises: a store that cannot answer means the turn simply starts again, which only costs the rotation, never
the post.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import db, hook_bank
from .log import get_logger

log = get_logger("semasa.rotation")

# The Semasa poster looks in the order of the picker (Wan's attached grid, 21 Nov 2026: "follow order automatically"):
# Semasa's own, Hand-drawn, Marker poster, Torn paper, Colour blocks, Neon, Cardboard, Chalkboard, Line map, Torn strips, Grid,
# Image. "photo" is drawn ON a background picture and fails without one, and "threads" is a text-and-picture slide set of its
# own, so those two stay a hand choice. "era" is not offered any more.
# Wan, 5 Dec 2026: "elakkan guna grid, info era, photo image untuk auto slide". Grid and Image left the turn too: NO automatic
# slide is drawn in Grid, Info ERA, Photo or Image (AUTO_AVOID). All four stay in the picker for a look Wan chooses by hand.
AUTO_AVOID = ("grid", "era", "photo", "image")
LOOK_TURN = ("classic", "hand", "marker", "torn", "block", "neon", "deck", "chalk", "metro", "strip")
# "journal" (Diari) is the PRIMARY and MAIN carousel look (Wan, 23 Nov 2026: "jadikan diari test carousel sebagai primary and
# main"): every automatic carousel takes it, unless Wan hid it in the picker, and the turn through the other looks is for
# posters and cards. It draws a picture on every slide, so a lone poster or card never gets it; and when its pictures cannot
# be made on an automatic turn, the post is drawn in the Image look instead of failing (media_generator.process_slides,
# meta.look_auto).
# A stream that keeps one look. None does any more: LinkedIn and ws.regulab both take their turn through the poster looks,
# each on its own turn (Wan, 21 Nov 2026: "check if linkedn and ws regulab post will auto use these posters, ikut turn").
CAROUSEL_LOOKS = ("teal", "journal")      # a carousel's look, in order: the first one Wan has not hidden
STREAM_LOOK: dict[str, str] = {}   # none now: LinkedIn takes its turn through the same poster looks (Wan, 21 Nov 2026)
LOOK_WINDOW = 4          # a look is not used again until this many others have been
SHAPE_WINDOW = 8         # nor a hook shape until this many others have been (fewer when the bank is small)
RECENT_HOOKS = 8


def _briefs(store: Any, stream: str, limit: int = 40) -> list[dict[str, Any]]:
    """The briefs of the stream's latest written ideas, newest first."""
    try:
        rows = (store.table(db.IDEAS).select("brief,updated_at").eq("stream", stream).order("updated_at", desc=True)
                .limit(limit).execute().data or [])
    except Exception as exc:  # noqa: BLE001
        log.warning("rotation: ideas not read (%s): the turn starts again", str(exc)[:120])
        return []
    return [r["brief"] for r in rows if isinstance(r.get("brief"), dict)]


def recent_hooks(store: Any, stream: str, n: int = RECENT_HOOKS) -> list[str]:
    """The first lines of the stream's latest posts (rejected ones included: they were still read), newest first."""
    try:
        rows = (store.table(db.POSTS).select("hook,created_at").eq("stream", stream).order("created_at", desc=True)
                .limit(n).execute().data or [])
    except Exception as exc:  # noqa: BLE001
        log.warning("rotation: posts not read (%s)", str(exc)[:120])
        return []
    return [" ".join(str(r.get("hook") or "").split())[:110] for r in rows if str(r.get("hook") or "").strip()]


# --- hooks ---------------------------------------------------------------------------------------------------------------------


def shape_order(stream: str, bank: hook_bank.Bank | None = None, family: str | None = None) -> list[int]:
    """The shapes the stream may use, in the order they come round: one from each family in turn, so the family changes every
    post. Shapes keep their series order inside a family."""
    by_family: dict[str, list[int]] = {}
    for number, fam, _shape in hook_bank.allowed(stream, family, bank):
        by_family.setdefault(fam, []).append(number)
    lanes = list(by_family.values())
    out: list[int] = []
    for i in range(max((len(x) for x in lanes), default=0)):
        out.extend(lane[i] for lane in lanes if i < len(lane))
    return _spread(out, {n: f for f, lane in by_family.items() for n in lane})


def _spread(order: list[int], family_of: dict[int, str]) -> list[int]:
    """Two shapes of one family never come one after the other when the lanes allow it. Lanes of unequal length (some shapes were
    retired, 1 Dec 2026) leave the longest lane's last shapes together at the end of the round; each is moved to the latest place
    where both its neighbours are another family. The head of an evenly filled order is untouched."""
    out = list(order)
    for _ in range(len(out)):
        bad = next((i for i in range(1, len(out)) if family_of[out[i]] == family_of[out[i - 1]]), None)
        if bad is None:
            break
        item = out.pop(bad)
        fam = family_of[item]
        spot = next((k for k in range(len(out), 0, -1)
                     if family_of[out[k - 1]] != fam and (k == len(out) or family_of[out[k]] != fam)), None)
        if spot is None:
            out.insert(bad, item)
            break
        out.insert(spot, item)
    return out


def _used_shapes(briefs: list[dict[str, Any]], bank: hook_bank.Bank | None) -> list[int]:
    """The shape numbers of the ideas written with this same bank, newest first (a number means another shape in another bank)."""
    style = bank.id if bank else ""
    out: list[int] = []
    for b in briefs:
        if str(b.get("hook_style") or "") != style:
            continue
        try:
            out.append(int(b.get("hook_shape")))
        except (TypeError, ValueError):
            continue
    return out


@dataclass
class Turn:
    """This post's hook: the shape it is built on, the fall-backs, and the hooks it must not echo."""
    assigned: int | None = None
    fallbacks: list[int] = field(default_factory=list)
    recent: list[str] = field(default_factory=list)

    @property
    def permitted(self) -> list[int]:
        return ([self.assigned] if self.assigned else []) + self.fallbacks

    def hint(self) -> str:
        if not self.assigned:
            return ""
        spare = f" Only if shape {self.assigned} cannot be filled without inventing a fact, use shape {self.fallbacks[0]}" + (
            f", then {self.fallbacks[1]}." if len(self.fallbacks) > 1 else ".") if self.fallbacks else ""
        echo = ("\nThe latest hooks already posted (never echo their opening words, their sentence shape or their idea):\n"
                + "\n".join(f"- {h}" for h in self.recent)) if self.recent else ""
        return (f"THIS POST'S HOOK SHAPE IS NUMBER {self.assigned} (Wan, 20 Nov 2026: the hooks take their turn, always change "
                f"and never repeat). Build the hook on shape {self.assigned}, not on the shape you like best.{spare}{echo}")

    def ask_again(self) -> str:
        spare = f" (or {', '.join(str(n) for n in self.fallbacks)} only if it cannot be filled without inventing a fact)" \
            if self.fallbacks else ""
        return (f"\n\nYOUR LAST ANSWER USED A HOOK SHAPE THAT IS NOT THIS POST'S TURN. The hook must be built on shape "
                f"{self.assigned}{spare}. Answer again in the same JSON with \"hook_shape\" set to that number and the hook, the "
                "caption's first line and the cover headline built on it, with every blank filled and no underscores left.")


def turn_for(store: Any, stream: str, bank: hook_bank.Bank | None = None, family: str | None = None) -> Turn:
    """The shape this stream's NEXT post is built on: the one after the last used in the turn, skipping the latest few."""
    order = shape_order(stream, bank, family)
    if not order:
        return Turn()
    used = _used_shapes(_briefs(store, stream), bank)
    start = (order.index(used[0]) + 1) % len(order) if used and used[0] in order else 0
    window = set(used[:max(1, min(SHAPE_WINDOW, len(order) // 2))])
    picks: list[int] = []
    for k in range(len(order)):
        n = order[(start + k) % len(order)]
        if n not in window:
            picks.append(n)
        if len(picks) == 3:
            break
    picks = picks or [order[start]]
    return Turn(assigned=picks[0], fallbacks=picks[1:], recent=recent_hooks(store, stream))


# --- looks ---------------------------------------------------------------------------------------------------------------------


def next_theme(store: Any, stream: str, poster: bool = False) -> str:
    """Teal, green, black in turn (Wan, 23 Dec 2026: "3 design theme same like carousel"): ws.regulab's posters among
    themselves, and
    every LinkedIn post."""
    from .house_poster import THEMES
    for b in _briefs(store, stream):
        if b.get("look") in THEMES and (not poster or b.get("format") == "poster"):
            return THEMES[(THEMES.index(b["look"]) + 1) % len(THEMES)]
    return THEMES[0]


def next_look(store: Any, stream: str, hidden: list[str] | None = None, carousel: bool = True) -> str:
    """The poster look this stream's next post is drawn in: the one after the last used in the turn, skipping the ones Wan hid
    and the latest few, so it follows the turn and never repeats."""
    if stream in STREAM_LOOK:
        return STREAM_LOOK[stream]
    gone = {str(h) for h in (hidden or [])}
    if carousel:
        # Wan, 16 Dec 2026: Teal is the house carousel style (Diari was, from 23 Nov 2026, and is the one after it when Teal is
        # hidden in the picker); the turn is for the posters
        for look in CAROUSEL_LOOKS:
            if look not in gone:
                return look
    order = [k for k in LOOK_TURN if k not in gone] or list(LOOK_TURN)
    used = [str(b.get("look") or "") for b in _briefs(store, stream) if b.get("look")]
    start = (order.index(used[0]) + 1) % len(order) if used and used[0] in order else 0
    window = set(used[:max(1, min(LOOK_WINDOW, len(order) - 1))])
    for k in range(len(order)):
        look = order[(start + k) % len(order)]
        if look not in window:
            return look
    return order[start]
