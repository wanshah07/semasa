"""A payment ticks off its own bill (Wan, 26 Dec 2026: "Build the first three").

Langganan (semasa_subscriptions) kept saying "late" for bills that had been paid, because only Wan's own click moved a row on.
Now a payment read from the mail (money_feed.py) moves it, by the same arithmetic as the page's button
(web/src/lib/subscriptions.js), and a bill that arrives sets the date and the amount really owed.

Which bill a payment belongs to is never guessed. A payment that names an account number matches only the row with that account:
Unifi Home and Unifi Mobile are two bills of one company. One that names no account matches its company only when there is one
such row and the amount is near it.

What Wan should look at is said once: paid twice, a paused or ended service still charged, a changed price, an automatic charge
that never came. Nothing here pays, cancels or writes to a company."""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any

from . import db

PLANS = "semasa_plans"
# the start of `notes` on a payment whose sender could not be confirmed (money_mail.verified): it waits for Wan's tap
UNPROVEN = "Pengirim e-mel tidak dapat disahkan. Semak akaun bank dahulu."
EARLY = {
    "daily": 0,
    "weekly": 3,
    "monthly": 20,
    "quarterly": 45,
    "yearly": 120,
    "one_time": 4000,
}  # paid this many days before the date still counts for it
BACK_DAYS = 120  # how far back a payment may still move a row
QUIET_DAYS = 7  # an automatic charge this late is worth asking about


def add_months(iso: str, n: int) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    y, m = y + (m - 1 + n) // 12, (m - 1 + n) % 12 + 1
    return date(y, m, min(d, calendar.monthrange(y, m)[1])).isoformat()


def add_days(iso: str, n: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=n)).isoformat()


def next_date(iso: str, cycle: str) -> str | None:
    step = {"daily": (0, 1), "weekly": (0, 7), "monthly": (1, 0), "quarterly": (3, 0), "yearly": (12, 0)}.get(cycle)
    if not iso or not step:
        return None
    return add_months(iso, step[0]) if step[0] else add_days(iso, step[1])


def paid_patch(sub: dict[str, Any], day: str) -> dict[str, Any]:
    """web/src/lib/subscriptions.js markPaid: the next date steps on from the date that was due until it is after `day`."""
    if sub.get("cycle") == "one_time":
        return {"last_paid": day, "next_payment": None, "status": "ended"}
    nxt = next_date(str(sub.get("next_payment") or day)[:10], str(sub.get("cycle")))
    for _ in range(400):
        if not nxt or nxt > day:
            break
        nxt = next_date(nxt, str(sub.get("cycle")))
    return {"last_paid": day, "next_payment": nxt}


def _norm(ref: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(ref or "").lower())


def myr(row: dict[str, Any]) -> float | None:
    if row.get("amount_myr") not in (None, ""):
        return float(row["amount_myr"])
    return float(row.get("amount") or 0) if str(row.get("currency") or "MYR").upper() == "MYR" else None


def match(row: dict[str, Any], subs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The bill this payment is for, or None. `_account` and `_vendor` come from money_mail; a row read back from the database has
    neither, and is matched only when an account number of ours stands in its own words."""
    if row.get("category") != "insurans":  # a number plate is on the garage's bill too: only insurance pays the insurance
        subs = [s for s in subs if s.get("category") != "insurance"]
    account = _norm(row.get("_account"))
    if account:
        hit = [s for s in subs if _norm(s.get("account_ref")) == account]
        if hit:
            return hit[0]
    words = str(row.get("_vendor") or "").split()
    if not words:
        said = " ".join(str(row.get(k) or "") for k in ("description", "reference", "notes"))
        tokens = {_norm(t) for t in said.split()}
        hit = [s for s in subs if len(_norm(s.get("account_ref"))) >= 5 and _norm(s.get("account_ref")) in tokens]
        return hit[0] if len(hit) == 1 else None
    hit = [
        s
        for s in subs
        if all(re.search(rf"\b{re.escape(w)}", f"{s.get('vendor')} {s.get('name')}", re.I) for w in words)
        # the payment names an account and this row has another one: a different bill of the same company
        and not (account and re.fullmatch(r"\d{6,}", _norm(s.get("account_ref"))))
    ]
    live = [s for s in hit if s.get("status") != "ended"]
    hit = live or hit
    if len(hit) != 1:
        return None
    want, got = myr(hit[0]), myr(row)
    if not account and want and got and hit[0].get("category") != "utilities" and not 0.6 <= got / want <= 1.6:
        return None
    return hit[0]


def label(sub: dict[str, Any]) -> str:
    return f"{sub.get('vendor')} ({sub.get('name')})" if sub.get("name") else str(sub.get("vendor"))


def rm(n: Any) -> str:
    return f"RM{float(n or 0):,.2f}"


def dm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def unproven(row: dict[str, Any]) -> bool:
    """A payment nobody has vouched for yet: not the mail, and not Wan. It ticks no bill until he confirms it."""
    return bool(row.get("needs_check")) and str(row.get("notes") or "").startswith(UNPROVEN)


def settle(
    subs: list[dict[str, Any]], txs: list[dict[str, Any]], bills: list[dict[str, Any]], today: str, told: set[str] | None = None
) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    """({subscription id: patch}, [{key, bm, en}]). `txs`: payments with a subscription_id; `bills`: money_mail's
    "bill" rows. Pure."""
    told = told or set()
    patches: dict[str, dict[str, Any]] = {}
    say: list[dict[str, str]] = []

    def tell(key: str, bm: str, en: str) -> None:
        if key not in told and key not in {x["key"] for x in say}:
            say.append({"key": key, "bm": bm, "en": en})

    for sub in subs:
        now = dict(sub)
        mine = sorted(
            (
                t
                for t in txs
                if str(t.get("subscription_id") or "") == str(sub["id"])
                and t.get("direction") == "out"
                and not unproven(t)
                and str(t["tx_date"])[:10] >= add_days(today, -BACK_DAYS)
                and str(t["tx_date"])[:10] > str(sub.get("last_paid") or "")[:10]
            ),
            key=lambda t: str(t["tx_date"]),
        )
        moved = None
        for t in mine:
            day = str(t["tx_date"])[:10]
            paid = myr(t)
            cost = f" {rm(paid)}" if paid else ""
            if sub.get("status") in ("paused", "ended"):
                bm, en = ("dijeda", "paused") if sub["status"] == "paused" else ("sudah tamat", "ended")
                tell(
                    f"still:{sub['id']}:{day[:7]}",
                    f"⚠️ {label(sub)} ditanda {bm}, tetapi masih dibayar pada {dm(day)}{f' ({rm(paid)})' if paid else ''}.",
                    f"⚠️ {label(sub)} is marked {en}, but was still paid on {dm(day)}{f' ({rm(paid)})' if paid else ''}.",
                )
                now["last_paid"] = day
                continue
            due = str(now.get("next_payment") or "")[:10]
            if due and due > add_days(day, EARLY.get(str(now.get("cycle")), 20)):
                tell(
                    f"double:{t.get('id') or t.get('source_ref')}",
                    f"⚠️ Mungkin bayar dua kali: {label(sub)}{cost} pada {dm(day)}; bil seterusnya {dm(due)}.",
                    f"⚠️ Possibly paid twice: {label(sub)}{cost} on {dm(day)}; the next bill is {dm(due)}.",
                )
                now["last_paid"] = day
                continue
            now.update(paid_patch(now, day))
            moved = t
        if moved is not None:
            day, paid, want = str(moved["tx_date"])[:10], myr(moved), myr(sub)
            nxt = str(now.get("next_payment") or "")
            cost = f" {rm(paid)}" if paid else ""
            then_bm, then_en = (f". Seterusnya {dm(nxt)}", f". Next {dm(nxt)}") if nxt else ("", "")
            tell(
                f"paid:{moved.get('id') or moved.get('source_ref')}",
                f"✅ Ditanda dibayar: {label(sub)}{cost}, {dm(day)}{then_bm}.",
                f"✅ Ticked as paid: {label(sub)}{cost}, {dm(day)}{then_en}.",
            )
            home = str(sub.get("currency") or "MYR").upper() == "MYR"
            if paid and not home:
                now["amount_myr"] = paid
            elif paid and want and sub.get("category") != "utilities" and abs(paid - want) > max(1.0, want * 0.05):
                tell(
                    f"price:{moved.get('id') or moved.get('source_ref')}",
                    f"💡 {label(sub)}: dibayar {rm(paid)}, biasanya {rm(want)}. Semak jika harga berubah.",
                    f"💡 {label(sub)}: paid {rm(paid)}, usually {rm(want)}. Check whether the price changed.",
                )
        for b in sorted((b for b in bills if b.get("_sub") == sub["id"]), key=lambda b: b["stated"]):
            if sub.get("status") != "active":
                if b["amount"] > 0:
                    tell(
                        f"billed:{sub['id']}:{b['due']}",
                        f"⚠️ {label(sub)} ditanda {'dijeda' if sub['status'] == 'paused' else 'tamat'}, tetapi masih dibil "
                        f"{rm(b['amount'])}, perlu dibayar {dm(b['due'])}.",
                        f"⚠️ {label(sub)} is marked {sub['status']}, but is still billed {rm(b['amount'])}, due {dm(b['due'])}.",
                    )
                continue
            settled = b["amount"] <= 0 or str(now.get("last_paid") or "")[:10] >= b["stated"]
            target = next_date(b["due"], str(sub.get("cycle"))) if settled else b["due"]
            have = str(now.get("next_payment") or "")[:10]
            if b["arrears"] > 0.5 and not settled and have and have < b["stated"]:
                target = have  # an older month is still owed: it stays late, with the whole amount
            if settled and have and target and have >= target:
                target = have
            if target and target != have:
                now["next_payment"] = target
                if not settled:
                    tell(
                        f"bill:{sub['id']}:{b['due']}",
                        f"🧾 Bil {label(sub)}: {rm(b['amount'])}, bayar sebelum {dm(b['due'])}.",
                        f"🧾 {label(sub)} bill: {rm(b['amount'])}, pay by {dm(b['due'])}.",
                    )
            if b["amount"] > 0 and str(sub.get("currency") or "MYR").upper() == "MYR":
                now["amount"] = b["amount"]
        due = str(now.get("next_payment") or "")[:10]
        if sub.get("status") == "active" and sub.get("auto_pay") and due and due < add_days(today, -QUIET_DAYS):
            since = dm(str(now.get("last_paid") or due))
            tell(
                f"quiet:{sub['id']}:{due}",
                f"❓ {label(sub)}: tiada resit sejak {since}. Masih dilanggan? Kalau tidak, tandakan tamat.",
                f"❓ {label(sub)}: no receipt since {since}. Still subscribed? If not, mark it ended.",
            )
        keep = ("last_paid", "next_payment", "status", "amount", "amount_myr")
        patch = {k: now.get(k) for k in keep if now.get(k) != sub.get(k) and not _same(now.get(k), sub.get(k))}
        if patch:
            patches[str(sub["id"])] = patch
    return patches, say


def doubtful(subs: list[dict[str, Any]], bills: list[dict[str, Any]], told: set[str]) -> list[dict[str, str]]:
    """Bills in a mail whose sender could not be confirmed change nothing: Wan is told once, and looks for himself."""
    by, say = {str(s["id"]): s for s in subs}, {}
    for b in bills:
        sub = by.get(str(b.get("_sub") or ""))
        key = f"doubt:{b.get('_sub')}:{b['due']}"
        if not sub or b["amount"] <= 0 or key in told or str(sub.get("next_payment") or "")[:10] == b["due"]:
            continue
        if str(sub.get("last_paid") or "")[:10] >= b["stated"]:
            continue
        say[key] = {
            "key": key,
            "bm": f"⚠️ E-mel bil {label(sub)}: {rm(b['amount'])}, bayar sebelum {dm(b['due'])}. Pengirimnya tidak dapat "
            "disahkan, jadi Langganan tidak diubah. Semak di aplikasi atau laman syarikat itu, bukan melalui pautan dalam e-mel.",
            "en": f"⚠️ {label(sub)} bill e-mail: {rm(b['amount'])}, pay by {dm(b['due'])}. Its sender could not be confirmed, so "
            "the bill was not changed. Check in the company's own app or site, not through a link in the e-mail.",
        }
    return list(say.values())


def _same(a: Any, b: Any) -> bool:
    try:
        return a is not None and b is not None and abs(float(a) - float(b)) < 0.005
    except (TypeError, ValueError):
        return str(a or "")[:10] == str(b or "")[:10]


def close_reminders(store: Any, sub_id: str, today: str) -> None:
    """The reminders about a bill that is now paid are done too."""
    rows = store.table(PLANS).select("id,done_on,repeat").eq("bill_id", sub_id).execute().data or []
    for r in rows:
        if not r.get("done_on") and not r.get("repeat"):
            store.table(PLANS).update({"done_on": [today]}).eq("id", r["id"]).execute()


def pay(store: Any, sub_id: str, today: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Wan says it is paid. (the row before, the patch), or None when it is gone or was already ticked today."""
    rows = store.table(db.SUBSCRIPTIONS).select("*").eq("id", sub_id).limit(1).execute().data or []
    if not rows or rows[0].get("status") == "ended" or str(rows[0].get("last_paid") or "")[:10] == today:
        return None
    due = str(rows[0].get("next_payment") or "")[:10]
    if due > add_days(today, EARLY.get(str(rows[0].get("cycle")), 20)):
        return None  # an old message's button: the mail has ticked this one off since
    patch = paid_patch(rows[0], today)
    store.table(db.SUBSCRIPTIONS).update(patch).eq("id", sub_id).execute()
    close_reminders(store, sub_id, today)
    from . import renewals

    renewals.follow_bill(store, sub_id, today, today)
    return rows[0], patch
