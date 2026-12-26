"""Renewals on Telegram, and the ones a paid bill renews (Wan, 26 Dec 2026: the renewals tracker, "Build").

semasa_renewals (supabase/116) is written on the planner's Pembaharuan view. Here: the morning report says a renewal once at
each of its own `remind_days` (60, 30 and 7 days unless Wan changed them); from seven days on the shared calendar says it every
day (supabase/functions/semasa-calendar). A tap says it is renewed and moves the date on by its own cycle, counted from the date
on the paper, not from today. A payment of the bill it is tied to does the same.

Nothing here renews anything with a company or an authority."""

from __future__ import annotations

from datetime import date
from typing import Any

from . import db

TABLE = "semasa_renewals"
WEEK = 7
EARLY = 120  # a bill paid this many days before the date renews that date
KINDS = {
    "vehicle": "🚗",
    "insurance": "🛡",
    "licence": "🎓",
    "business": "🏢",
    "domain": "🌐",
    "certificate": "📜",
    "document": "🪪",
}


def left(row: dict[str, Any], today: str) -> int:
    return (date.fromisoformat(str(row["expires_on"])[:10]) - date.fromisoformat(today)).days


def active(store: Any) -> list[dict[str, Any]]:
    rows = store.table(TABLE).select("*").eq("status", "active").execute().data or []
    return sorted(rows, key=lambda r: str(r["expires_on"]))


def stage(row: dict[str, Any], today: str) -> str:
    """The reminder this row has reached and not yet given ("2027-03-01:30"), or ""."""
    n = left(row, today)
    steps = sorted({int(d) for d in row.get("remind_days") or [] if int(d) > 0})
    hit = next((s for s in steps if n <= s), None)
    if n < 0 or hit is None:
        return ""
    key = f"{str(row['expires_on'])[:10]}:{hit}"
    return "" if key in (row.get("told") or []) else key


def report(store: Any, today: str, bm: bool = True) -> tuple[list[str], list[dict[str, Any]]]:
    """(the lines to say this morning, the rows whose button belongs under them). A line is marked said as it is given."""
    lines, rows = [], []
    clients: dict[str, str] | None = None
    for r in active(store):
        n, key = left(r, today), stage(r, today)
        if n <= WEEK or key:
            rows.append(r)
        if not key:
            continue
        store.table(TABLE).update({"told": [*(r.get("told") or []), key][-20:]}).eq("id", r["id"]).execute()
        if n <= WEEK:
            continue  # the calendar's own lines say it from here on, every day
        who = ""
        if r.get("client_id"):
            if clients is None:
                got = store.table(db.CLIENTS).select("id,company,name").execute().data or []
                clients = {str(c["id"]): str(c.get("company") or c.get("name") or "") for c in got}
            who = clients.get(str(r["client_id"]), "")
        on = str(r["expires_on"])
        name = f"{r['title']}{f' ({who})' if who else ''}"
        cost = f" · RM{float(r['cost']):,.2f}" if r.get("cost") else ""
        sure = (" · semak tarikh sebenar" if bm else " · check the exact date") if r.get("needs_check") else ""
        when = f"{on[8:10]}/{on[5:7]}/{on[:4]}"
        icon = KINDS.get(str(r.get("kind")), "🔁")
        lines.append(
            f"{icon} {name}: tamat {when}, {n} hari lagi{cost}{sure}"
            if bm
            else f"{icon} {name}: ends {when}, {n} days left{cost}{sure}"
        )
    return lines, rows


def _months(iso: str, n: int) -> str:
    from .bills import add_months

    return add_months(iso, n)


def next_expiry(row: dict[str, Any], today: str) -> str | None:
    """The date after a renewal: whole cycles from the date on the paper, until one is ahead of today. None: only ends."""
    step = int(row.get("cycle_months") or 0)
    if step <= 0:
        return None
    was = str(row["expires_on"])[:10]
    for n in range(1, 400):
        then = _months(was, step * n)  # always counted from the first date, so the 31st comes back after February
        if then > today:
            return then
    return None


def renew(store: Any, row: dict[str, Any], today: str) -> dict[str, Any]:
    """Write that it was renewed; returns what changed."""
    was, then = str(row["expires_on"])[:10], next_expiry(row, today)
    past = [*(row.get("history") or []), {"on": today, "from": was, "to": then}][-30:]
    patch: dict[str, Any] = {"history": past, "told": []}
    patch.update({"expires_on": then} if then else {"status": "ended"})
    store.table(TABLE).update(patch).eq("id", row["id"]).execute()
    return patch


def follow_bill(store: Any, sub_id: str, paid_on: str, today: str) -> int:
    """The bill was paid on `paid_on`: the renewals tied to it move on too, when the payment is for the date they now carry."""
    n = 0
    for r in store.table(TABLE).select("*").eq("subscription_id", sub_id).eq("status", "active").execute().data or []:
        if left(r, paid_on) <= EARLY:
            renew(store, r, max(paid_on, today))
            n += 1
    return n
