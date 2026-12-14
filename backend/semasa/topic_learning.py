"""Which topics and sources earn views, and what auto-fill prefers because of it (Wan, 14 Dec 2026: no. 6 of the review,
"feed performance back into autofill").

`hook_learning` already ranks the HOOK SHAPES. This ranks the other choice auto-fill makes, WHAT a post is written from: its
domain (makanan, halal_my, fatwa, kosmetik, ...) and the kind of source (a guideline section, Wan's own OneDrive questions, a
regulator's notice, a paper, a verse). The daily run (hook-learning.yml, after metrics) measures every ws.regulab post of the
last WINDOW_DAYS with figures, joins it to its idea, and scores each (domain, source) GROUP the way hook_learning scores a shape:
the mean of its average views and its average interaction rate, each as a share of the best group's. Only a group with MIN_POSTS
or more posts is scored. The top third of the scored groups is GOOD; settings.topic_learning holds the result.

IT IS A PREFERENCE, NEVER A RULE, and it cannot lock itself in (`favour`):
  * the official order stays first: an item never moves out of its tier (a regulator's announcement still comes before a
    paper);
  * inside a tier a GOOD group's items take two turns for every one of the rest, so an unscored or weaker group is still
    written from and keeps earning figures;
  * nothing is excluded, no domain Wan limited auto-fill to is widened, and settings.topic_learning_on turns it off.
"""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from . import db, hook_learning
from .log import get_logger

log = get_logger("semasa.topic_learning")

KEY = "topic_learning"
SWITCH_KEY = "topic_learning_on"
WINDOW_DAYS = 45
MIN_POSTS = 5
GOOD_SHARE = 1 / 3                       # the top third of the scored groups is preferred
GOOD_TURNS = 2                           # a good group's items take this many turns for each one of the rest


def source_of(url: Any, section: Any = None) -> str:
    """The kind of source behind an address: guide, onedrive, quran, paper, regulator, or web."""
    u = str(url or "")
    if u.startswith("guide://"):
        return "guide"
    if u.startswith("onedrive://"):
        return "onedrive"
    if u.startswith("quran://"):
        return "quran"
    if section == "publication" or "pubmed.ncbi" in u or "doi.org" in u:
        return "paper"
    if section == "regulatory":
        return "regulator"
    return "web"


def group_of(domain: Any, url: Any, section: Any = None) -> str:
    return f"{domain or '-'}|{source_of(url, section)}"


def _rows(store: Any, table: str, cols: str) -> list[dict[str, Any]]:
    try:
        return store.table(table).select(cols).execute().data or []
    except Exception as exc:  # noqa: BLE001
        log.info("topic learning: %s not read (%s)", table, str(exc)[:100])
        return []


def collect(store: Any, now: datetime) -> list[dict[str, Any]]:
    """[{group, views, rate}] for every measured ws.regulab post that came from an idea."""
    since = now - timedelta(days=WINDOW_DAYS)
    cols = "post_id,sent_at,views,reach,impressions,reactions,comments,shares,saves,reposts,quotes,clicks"
    figs = hook_learning.per_post(_rows(store, "semasa_post_metrics", cols), since)
    if not figs:
        return []
    posts = {str(p["id"]): p for p in _rows(store, db.POSTS, "id,idea_id,stream,domain") if str(p.get("id")) in figs}
    ideas = {str(i["id"]): i for i in _rows(store, db.IDEAS, "id,source_url,domain")}
    out = []
    for pid, fig in figs.items():
        post = posts.get(pid) or {}
        if (post.get("stream") or "regulab") != "regulab":
            continue
        idea = ideas.get(str(post.get("idea_id") or ""))
        if not idea:
            continue
        out.append({"group": group_of(idea.get("domain") or post.get("domain"), idea.get("source_url")),
                    "views": fig["views"], "rate": fig["interactions"] / fig["views"]})
    return out


def rank(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per group with MIN_POSTS or more posts, best first, scored as hook_learning scores a shape."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        groups.setdefault(r["group"], []).append(r)
    stats = [{"group": g, "n": len(items), "views": sum(i["views"] for i in items) / len(items),
              "rate": sum(i["rate"] for i in items) / len(items)} for g, items in groups.items() if len(items) >= MIN_POSTS]
    if not stats:
        return []
    top_v, top_r = max(s["views"] for s in stats) or 1.0, max(s["rate"] for s in stats) or 1.0
    for s in stats:
        s["score"] = round((s["views"] / top_v + s["rate"] / top_r) / 2, 4)
        s["views"], s["rate"] = round(s["views"], 1), round(s["rate"], 4)
    return sorted(stats, key=lambda s: (-s["score"], -s["n"], s["group"]))


def learn(store: Any, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    results = collect(store, now)
    ranking = rank(results)
    good = [s["group"] for s in ranking[:max(1, round(len(ranking) * GOOD_SHARE))]] if len(ranking) >= 3 else []
    value = {"at": now.isoformat(), "window_days": WINDOW_DAYS, "min_posts": MIN_POSTS, "measured": len(results),
             "ranking": ranking[:30], "good": good}
    try:
        store.table(db.SETTINGS).upsert({"key": KEY, "value": value}, on_conflict="key").execute()
    except Exception as exc:  # noqa: BLE001
        log.info("topic learning not saved: %s", str(exc)[:100])
    return value


def good_groups(store: Any) -> set[str]:
    """The preferred groups, or none when the switch is off or nothing has been learned. Never raises."""
    try:
        rows = store.table(db.SETTINGS).select("key,value").in_("key", [KEY, SWITCH_KEY]).execute().data or []
    except Exception:  # noqa: BLE001
        return set()
    got = {r["key"]: r.get("value") or {} for r in rows}
    if (got.get(SWITCH_KEY) or {}).get("enabled") is False:
        return set()
    return {str(g) for g in (got.get(KEY) or {}).get("good") or []}


def favour(pool: list[dict[str, Any]], good: set[str], tier_of: Any) -> list[dict[str, Any]]:
    """The ranked pool with, inside each tier, the good groups' items taking GOOD_TURNS turns for each one of the rest. The
    order inside each side is kept, and no item leaves its tier."""
    if not good:
        return pool
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(pool):
        t = tier_of(pool[i])
        j = i
        while j < len(pool) and tier_of(pool[j]) == t:
            j += 1
        block = pool[i:j]
        best = [x for x in block if group_of(x.get("domain"), x.get("url"), x.get("section")) in good]
        rest = [x for x in block if group_of(x.get("domain"), x.get("url"), x.get("section")) not in good]
        while best or rest:
            out += best[:GOOD_TURNS]
            best = best[GOOD_TURNS:]
            out += rest[:1]
            rest = rest[1:]
        i = j
    return out


def main() -> int:
    value = learn(db.client())
    print(f"Topic learning: {value['measured']} posts measured, {len(value['ranking'])} groups scored, good: "
          f"{', '.join(value['good']) or 'none yet'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
