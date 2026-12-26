"""Transaksi fills itself every night (Wan, 26 Dec 2026: "Build the first three": the page was loaded once, on 25 Dec, and stood
still).

Run by money.yml, woken by the database clock at 06:50 MYT (supabase/115), so the 08:00 Telegram report is about this morning.
For each mailbox named in settings.transactions.mailboxes it asks Gmail, through the For You connection receipts already use,
ONLY for mail from the senders in money_mail.SENDERS. It reads: nothing is sent, labelled, marked or deleted. A mailbox not in
that setting is never opened (Wan's work mailbox is not, and must not be, added).

money_mail.parse turns each mail into rows by fixed rules, no model. A payment told twice is kept once (`tidy`). A payment whose
owner is not certain is needs_check until Wan confirms it; once he has confirmed the same shop twice, the same way, the next one
follows (`learn`). bills.py then ticks off what was paid. settings.transactions_state keeps when it ran, what it could not read,
what it has already told Wan and the lines for the next morning report.

A mail is believed only when Gmail confirmed who sent it (money_mail.verified, 26 Dec 2026). Any
other is still loaded, but waits for Wan's tap (bills.UNPROVEN in its notes), teaches nothing and ticks nothing until then.

The public log prints counts only: never a shop, a name, an amount or an address."""

from __future__ import annotations

import os
import re
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from . import bills, db, money_mail, renewals
from .foryou import ForYou
from .log import get_logger
from .senders import SendError

log = get_logger("semasa.money_feed")
MYT = timedelta(hours=8)
KEY, STATE = "transactions", "transactions_state"
TABLE = "semasa_transactions"
OVERLAP = timedelta(days=3)  # read again this far back: a mail can arrive late, and the same mail is never loaded twice
FIRST = timedelta(days=10)
LONGEST = timedelta(days=60)
PAGE = 11  # mails a cell: the workbench prints 36,000 characters at most
PAGES = 32
# shops whose next payment says nothing about this one: each is asked
ASK_ALWAYS = re.compile(r"tidak dinamakan|ditutup bank|duitnow|curlec|lalamove|akaun sendiri", re.I)
PETROL = re.compile(r"shell|petronas|petron|caltex|bhp", re.I)
COLUMNS = (
    "tx_date", "direction", "merchant", "description", "amount", "currency", "amount_myr", "category", "method", "account_last4",
    "reference", "business_id", "needs_check", "notes",
)  # fmt: skip

_CELL = """
import re as _re, html as _h
def _plain(s):
    s = _re.sub(r"(?is)<(style|script|head)[^>]*>.*?</\\\\1>", " ", s or "")
    s = _re.sub(r"(?s)<!--.*?-->", " ", s); s = _re.sub(r"(?s)<[^>]+>", " ", s); s = _h.unescape(s)
    s = _re.sub(r"https?://\\\\S+", "", s); s = _re.sub("[\\\\u200b-\\\\u200f\\\\u034f\\\\u00ad\\\\ufeff\\\\u2007]", "", s)
    return " ".join(s.split())
def _head(m, name):
    p = m.get("payload")
    for h in (p.get("headers") if isinstance(p, dict) else None) or []:
        if isinstance(h, dict) and str(h.get("name") or "").lower() == name: return " ".join(str(h.get("value") or "").split())
    return ""
# the headers come with the payload; if that answer is refused or has lost the words of the mails, the plain one is read instead
for full in (True, False):
    a = {"query": P["query"], "max_results": P["n"], "include_payload": full}
    if P.get("page"): a["page_token"] = P["page"]
    d, e = call("GMAIL_FETCH_EMAILS", a, P["account"])
    d = (d or {}).get("data") or {}
    got = d.get("messages") or []
    if not e and (not got or any(m.get("messageText") for m in got)): break
if e: raise RuntimeError(f"gmail: {e}")
OUT["mails"] = []
for m in got:
    OUT["mails"].append({"id": m.get("messageId"), "at": m.get("messageTimestamp"),
                         "sender": (_head(m, "from") or str(m.get("sender") or ""))[:200],
                         "auth": _head(m, "authentication-results")[:900],
                         "subject": str(m.get("subject") or "")[:200], "text": _plain(m.get("messageText"))[:1800]})
OUT["next"] = d.get("nextPageToken") or ""
""".replace("\\\\", "\\")


class Gmail(ForYou):
    """Wan's own mailboxes, to read payment mail from and nothing else."""

    _accounts: dict[str, str] | None = None

    def account(self, email: str) -> str:
        if self._accounts is None:
            body = self._twice(
                lambda: self._tool("COMPOSIO_MANAGE_CONNECTIONS", {"toolkits": [{"name": "gmail", "action": "list"}]})
            )
            found = (((body.get("data") or {}).get("results") or {}).get("gmail") or {}).get("accounts") or []
            self._accounts = {}
            for a in found:
                mail = str((a.get("user_info") or {}).get("email") or "").lower()
                if mail and str(a.get("status", "")).lower() == "active":
                    self._accounts.setdefault(mail, a["id"])
        if email.lower() not in self._accounts:
            raise SendError("refused", "this mailbox is not connected in Composio")
        return self._accounts[email.lower()]

    def read(self, email: str, since: datetime) -> list[dict[str, Any]]:
        account, page, out = self.account(email), "", []
        for _ in range(PAGES):
            ask = {"query": query(since), "n": PAGE, "page": page, "account": account}
            got = self.cell(_CELL, ask, thought="Semasa: read payment e-mails", budget=120) or {}
            out += [m for m in got.get("mails") or [] if m.get("id")]
            if not (page := str(got.get("next") or "")):
                return out
        raise SendError("transient", "too many mails for one run")


def query(since: datetime) -> str:
    who = " ".join([f"from:{s}" for s in money_mail.SENDERS] + [f"subject:{s}" for s in money_mail.SUBJECTS])
    return f"after:{int(since.timestamp())} -from:me {{{who}}}"


# ---- one payment, one row ------------------------------------------------------------------------------------------------
def _near(a: Any, b: Any, days: int = 1) -> bool:
    return abs((datetime.fromisoformat(str(a)[:10]) - datetime.fromisoformat(str(b)[:10])).days) <= days


def _eq(a: Any, b: Any) -> bool:
    return abs(float(a or 0) - float(b or 0)) < 0.005


def _via(row: dict[str, Any]) -> str:
    if row.get("_via"):
        return row["_via"]
    if row.get("method") == "Atome Card":
        return "card"
    return "bank" if row.get("method") in ("GXBank", "Hong Leong", "DuitNow", "DuitNow QR") else "receipt"


ORDER = {"shop": 0, "gateway": 0, "receipt": 1, "card": 2, "bank": 4}


def tidy(new: list[dict[str, Any]], have: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], dict]]]:
    """(rows to add, [(row already there, what to correct on it)]). Drops the second telling of one payment."""
    kept: list[dict[str, Any]] = []
    fixes: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def rank(r: dict[str, Any]) -> tuple[int, str]:
        foreign = _via(r) == "receipt" and str(r.get("currency")) != "MYR"
        return (3 if foreign else ORDER.get(_via(r), 1), str(r.get("_at") or ""))

    for r in sorted(new, key=rank):
        pool = [*have, *kept]
        name, via, drop = str(r["merchant"]).lower(), _via(r), False
        for x in pool:
            other = str(x["merchant"]).lower()
            if len(str(r.get("reference") or "")) >= 6 and r["reference"] == x.get("reference") and _eq(r["amount"], x["amount"]):
                drop = True  # Google and Curlec write twice about one payment
            elif not _near(r["tx_date"], x["tx_date"]):
                continue
            elif via == "bank" and r["direction"] == "in" and _eq(r["amount"], x["amount"]):
                # the shop or Curlec already said it is paying out: the bank's "money in" is the same money
                drop = "tiktok shop (" in other or ("curlec" in other and ("settle" in other or "ke bank" in other))
            elif (
                via == "shop"
                and _via(x) == "bank"
                and x["direction"] == "in"
                and x.get("needs_check")
                and _eq(r["amount"], x["amount"])
            ):
                if x in kept:
                    kept.remove(x)
                else:
                    fixes.append((x, {k: r[k] for k in ("merchant", "description", "category", "needs_check")}))
                    drop = True
            elif (
                PETROL.search(name)
                and _first(name) == _first(other)
                and r["tx_date"] == str(x["tx_date"])[:10]
                and via == _via(x) == "card"
            ):
                # the pump first holds RM200 (or a rounded figure), then the real amount comes: the hold is never a payment
                close = abs(float(x["amount"]) - float(r["amount"])) < 0.05
                if x in kept and (_eq(x["amount"], 200) or close):
                    kept.remove(x)  # in order of arrival, so this one is the later
                elif _eq(r["amount"], 200) or close:
                    drop = True
                elif _eq(x["amount"], 200):
                    fixes.append((x, {"amount": r["amount"]}))
                    drop = True
            elif r["direction"] == x["direction"] == "out" and {via, _via(x)} in ({"receipt", "card"}, {"receipt", "bank"}):
                same = _first(name) and (_first(name) in other or _first(other) in name)
                if same and (_eq(r["amount"], x["amount"]) or r["currency"] != x.get("currency")):
                    drop = True  # the shop's receipt and the card's alert are one payment
                    if str(x.get("currency")) != "MYR" and not x.get("amount_myr") and r["currency"] == "MYR" and x not in kept:
                        fixes.append((x, {"amount_myr": r["amount"]}))
            if drop:
                break
        if not drop:
            kept.append(r)
    return kept, fixes


def _first(name: str) -> str:
    return next((w for w in re.findall(r"[a-z]+", name.lower()) if len(w) >= 4), "")


def learn(row: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    """What Wan confirmed the last times for this same shop: when the newest two agree, this one is the same."""
    if not row.get("needs_check") or not float(row.get("amount") or 0) or ASK_ALWAYS.search(row["merchant"]):
        return row
    name = str(row["merchant"]).lower()
    same = [
        h
        for h in history
        if not h.get("needs_check") and h.get("direction") == row["direction"] and str(h["merchant"]).lower() == name
    ]
    same = sorted(same, key=lambda h: str(h["tx_date"]), reverse=True)[:2]
    if len(same) == 2 and all(same[0].get(k) == same[1].get(k) for k in ("category", "business_id")):
        return {**row, "category": same[0]["category"], "business_id": same[0].get("business_id"), "needs_check": False}
    return row


# ---- the run -------------------------------------------------------------------------------------------------------------
def _setting(store: Any, key: str) -> dict[str, Any]:
    rows = store.table(db.SETTINGS).select("value").eq("key", key).execute().data or []
    return rows[0]["value"] if rows and isinstance(rows[0].get("value"), dict) else {}


def _since(box: dict[str, Any], state: dict[str, Any], now: datetime) -> datetime:
    try:
        last = datetime.fromisoformat(str(((state.get("boxes") or {}).get(str(box["n"])) or {}).get("ok")))
    except ValueError:
        return now - FIRST
    return max(last - OVERLAP, now - LONGEST)


def run(store: Any, gmail: Any = None, now: datetime | None = None, dry: bool = False) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    today = (now + MYT).date().isoformat()
    cfg, state = _setting(store, KEY), _setting(store, STATE)
    boxes = [b for b in cfg.get("mailboxes") or [] if isinstance(b, dict) and b.get("email") and b.get("n")]
    if cfg.get("on") is False or not boxes:
        return {"note": "off, or no mailbox in settings.transactions"}
    if gmail is None:
        key = os.environ.get("COMPOSIO_CONSUMER_KEY")
        if not key:
            return {"note": "COMPOSIO_CONSUMER_KEY is missing", "failed": True}
        gmail = Gmail(key, session=requests.Session())
    rows: list[dict[str, Any]] = []
    notices: list[dict[str, Any]] = []
    doubts: list[dict[str, Any]] = []  # bills in a mail whose sender could not be confirmed
    signed = 0  # mails that came with Gmail's own verdict on the sender
    out: dict[str, Any] = {"mails": 0, "new": 0, "to_check": 0, "bills": 0, "unread_boxes": 0, "unproven": 0}
    health = {str(b["n"]): dict((state.get("boxes") or {}).get(str(b["n"])) or {}) for b in boxes}
    for box in boxes:
        n = str(box["n"])
        own = {"names": cfg.get("names") or [], "emails": cfg.get("emails") or [], "book": str(box.get("book") or "")}
        try:
            mails = gmail.read(str(box["email"]), _since(box, state, now))
        except Exception as exc:  # noqa: BLE001 - one closed mailbox must not cost the others their night
            log.warning("mailbox %s was not read (%s)", n, type(exc).__name__)
            health[n]["error"] = re.sub(r"[\w.+-]+@[\w.-]+", "[e-mel]", str(exc))[:160]
            out["unread_boxes"] += 1
            continue
        health[n] = {"ok": now.isoformat(), "error": ""}
        out["mails"] += len(mails)
        for m in mails:
            m = {**m, "sender": money_mail.address(m.get("sender"))}
            sure = money_mail.verified(m)
            signed += bool(m.get("auth"))
            try:
                found = money_mail.parse(m, own)
            except Exception as exc:  # noqa: BLE001 - one odd mail must not cost the rest
                log.warning("a mail was not understood (%s)", type(exc).__name__)
                continue
            for i, r in enumerate(found):
                if r["kind"] == "bill":
                    (notices if sure else doubts).append(r)
                else:
                    if not sure:
                        r = {**r, "needs_check": True, "notes": f"{bills.UNPROVEN} {r['notes']}".strip()}
                    ref = f"{n}{m['id']}" + (f".{i + 1}" if i else "")
                    rows.append({**r, "source_ref": ref, "mailbox": str(box.get("label") or n), "_at": m["at"]})
    floor = bills.add_days(min([r["tx_date"] for r in rows] + [today]), -2)
    oldest = min(floor, bills.add_days(today, -bills.BACK_DAYS))
    have = db.fetch_all(lambda: store.table(TABLE).select("*").gte("tx_date", oldest).order("id"))
    loaded = {str(x.get("source_ref")) for x in have}
    if refs := [r["source_ref"] for r in rows if r["source_ref"] not in loaded]:
        more = store.table(TABLE).select("source_ref").in_("source_ref", refs).execute().data or []
        loaded |= {str(x["source_ref"]) for x in more}
    unread = [r for r in rows if r["source_ref"] not in loaded]
    near = [x for x in have if str(x["tx_date"]) >= floor]
    # a payment nobody vouched for never pushes a real one out, and never corrects one: it is compared last, and only for itself
    fresh, fixes = tidy([r for r in unread if not bills.unproven(r)], [x for x in near if not bills.unproven(x)])
    fresh += tidy([r for r in unread if bills.unproven(r)], [*near, *fresh])[0]
    subs = store.table(db.SUBSCRIPTIONS).select("*").execute().data or []
    links = 0
    for x in have:  # a payment loaded before this existed, whose words carry a bill's own account number
        if not x.get("subscription_id") and x.get("direction") == "out" and (s := bills.match(x, subs)):
            x["subscription_id"], x["_link"] = s["id"], True
            links += 1
    ready = []
    for r in fresh:
        r = r if bills.unproven(r) else learn(r, have)
        s = bills.match(r, subs) if r["direction"] == "out" else None
        ready.append({**r, "subscription_id": s["id"] if s else None})
    for b in [*notices, *doubts]:
        s = bills.match({"_account": b["account"], "_vendor": b["vendor"]}, subs)
        b["_sub"] = s["id"] if s else None
    told = set(state.get("told") or [])
    patches, say = bills.settle(subs, [*have, *ready], notices, today, told)
    say += bills.doubtful(subs, doubts, told)
    out["unproven"] = sum(1 for r in ready if bills.unproven(r))
    blind = f"blind:{today[:7]}"
    if (out["unproven"] or doubts) and not signed and blind not in told:  # not one forged mail: no verdict came at all
        say.append(
            {
                "key": blind,
                "bm": "⚠️ Gmail tidak memberi Semasa keputusan semakan pengirim, jadi setiap bayaran daripada e-mel menunggu "
                "anda sahkan dan bil tidak ditanda sendiri. Beritahu Claude.",
                "en": "⚠️ Gmail gave Semasa no verdict on who sent the mail, so every payment from an e-mail waits for you and no "
                "bill ticks itself. Tell Claude.",
            }
        )
    out.update(
        new=len(ready), to_check=sum(1 for r in ready if r["needs_check"]), bills=len(patches), fixed=len(fixes), linked=links
    )
    if dry:
        return {**out, "dry": True}
    for r in ready:
        row = {k: r[k] for k in COLUMNS} | {k: r[k] for k in ("subscription_id", "source_ref", "mailbox")} | {"source": "email"}
        store.table(TABLE).upsert(row, on_conflict="source_ref", ignore_duplicates=True).execute()
    for x, patch in fixes:
        store.table(TABLE).update(patch).eq("id", x["id"]).execute()
    for x in have:
        if x.get("_link"):
            store.table(TABLE).update({"subscription_id": x["subscription_id"]}).eq("id", x["id"]).execute()
    by = {str(s["id"]): s for s in subs}
    for sid, patch in patches.items():
        store.table(db.SUBSCRIPTIONS).update(patch).eq("id", sid).execute()
        if patch.get("last_paid"):
            bills.close_reminders(store, sid, today)
            renewals.follow_bill(store, sid, str(patch["last_paid"])[:10], today)
        log.info("a bill moved on (%s)", "autopay" if by[sid].get("auto_pay") else "manual")
    waiting = [x for x in state.get("news") or [] if isinstance(x, dict)]
    store.table(db.SETTINGS).upsert(
        {
            "key": STATE,
            "value": {
                "at": now.isoformat(),
                "new": len(ready),
                "to_check": out["to_check"],
                "boxes": health,
                "news": [*waiting, *say][-20:],
                "told": [*[k for k in state.get("told") or []], *[x["key"] for x in say]][-400:],
            },
        },
        on_conflict="key",
    ).execute()
    return out


def main() -> int:
    out = run(db.client(), dry="--dry" in sys.argv)
    print(f"Money: {out}")
    return 1 if out.get("failed") or (out.get("unread_boxes") and not out.get("mails")) else 0


if __name__ == "__main__":
    sys.exit(main())
