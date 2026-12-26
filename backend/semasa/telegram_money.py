"""Bills, reminders and unchecked payments, answered from Telegram (Wan, 26 Dec 2026: "Build the first three").

  mb:p:<bill>  it is paid        mb:t:<bill>  remind me tomorrow at 09:00      mb:u:<bill>  undo the last "paid"
  rm:d:<plan>  done              rm:h:<plan>  again in an hour                 rm:t:<plan>  again tomorrow
  rn:d:<row>   renewed: its date moves on        rn:t:<row>  remind me tomorrow           rn:u:<row>  undo that
  tx:...       the payments that wait to be checked, one card at a time: right, whose it is, own transfer, category, skip

A tap here writes Semasa's own rows only: no bill is paid and no company is told anything. A reminder with an hour is sent within
minutes of it (the database clock looks every five minutes, supabase/115); one with no hour is in the report of its morning."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from . import bills, db, renewals
from . import telegram_catalogue as cat
from . import telegram_tools as tt

MYT = timedelta(hours=8)
PLANS = bills.PLANS
TX = "semasa_transactions"
STATE = "transactions_state"
LATE = timedelta(hours=3)  # a reminder missed by more than this waits for the morning report
REMIND_AT = "09:00"
CATEGORIES = {
    "makan": ("🍜 Makan", "🍜 Food"),
    "pengangkutan": ("🚗 Pengangkutan", "🚗 Transport"),
    "bekalan": ("📦 Bekalan", "📦 Supplies"),
    "klien": ("🤝 Klien", "🤝 Client"),
    "langganan": ("💻 Langganan", "💻 Subscription"),
    "iklan": ("📣 Iklan", "📣 Advertising"),
    "rumah": ("🏠 Rumah", "🏠 Home"),
    "perubatan": ("💊 Perubatan", "💊 Medical"),
    "pendidikan": ("🎓 Pendidikan", "🎓 Education"),
    "perjalanan": ("✈️ Perjalanan", "✈️ Travel"),
    "gajet": ("📱 Gajet", "📱 Gadgets"),
    "lain": ("• Lain", "• Other"),
}


def _today(now: datetime) -> str:
    return (now + MYT).date().isoformat()


def _b(text: str, data: str) -> dict[str, str]:
    return {"text": text, "callback_data": data}


def _get(store: Any, table: str, row_id: str) -> dict[str, Any] | None:
    rows = store.table(table).select("*").eq("id", row_id).limit(1).execute().data or []
    return rows[0] if rows else None


# ---- the morning report --------------------------------------------------------------------------------------------------
def report_lines(store: Any, today: str, bm: bool = True, ring: list[dict[str, Any]] | None = None) -> list[str]:
    """What the night's reading found, once: the lines are dropped as they are given. `ring` collects the
    renewals said now or a week away, for their buttons."""
    rows = store.table(db.SETTINGS).select("value").eq("key", STATE).execute().data or []
    state = rows[0]["value"] if rows and isinstance(rows[0].get("value"), dict) else {}
    lines = [str(x.get("bm" if bm else "en") or "") for x in state.get("news") or [] if isinstance(x, dict)]
    for box in (state.get("boxes") or {}).values():
        if box.get("error"):
            lines.append(
                "⚠️ Satu peti e-mel tidak dapat dibaca malam tadi; transaksinya belum masuk."
                if bm
                else "⚠️ One mailbox could not be read last night; its payments are not in yet."
            )
            break
    if state.get("news"):
        store.table(db.SETTINGS).upsert({"key": STATE, "value": {**state, "news": []}}, on_conflict="key").execute()
    said, rows = renewals.report(store, today, bm)
    lines += said
    if ring is not None:
        ring += rows
    n = waiting(store)
    if n:
        lines.append(f"🧾 {n} transaksi perlu disemak." if bm else f"🧾 {n} payments to check.")
    return [x for x in lines if x]


def due_bills(store: Any, today: str, limit: int = 4) -> list[dict[str, Any]]:
    """Bills Wan pays himself that are late, due today or due tomorrow."""
    rows = store.table(db.SUBSCRIPTIONS).select("*").eq("status", "active").execute().data or []
    end = bills.add_days(today, 1)
    due = [r for r in rows if not r.get("auto_pay") and r.get("next_payment") and str(r["next_payment"])[:10] <= end]
    return sorted(due, key=lambda r: str(r["next_payment"]))[:limit]


def report_buttons(
    store: Any, now: datetime, bm: bool = True, ring: list[dict[str, Any]] | None = None
) -> list[list[dict[str, str]]]:
    today = _today(now)
    rows = [
        [
            _b(f"✅ {str(s['vendor'])[:18]} {'dibayar' if bm else 'paid'}", f"mb:p:{s['id']}"),
            _b("⏰ Esok" if bm else "⏰ Tomorrow", f"mb:t:{s['id']}"),
        ]
        for s in due_bills(store, today)
    ]
    tasks = store.table(PLANS).select("*").eq("kind", "task").execute().data or []
    due = [p for p in tasks if p.get("start_date") and not p.get("bill_id") and (_on(p, today) or _late(p, today))]
    rows += [[_b(f"☑️ {'Siap' if bm else 'Done'}: {str(p['title'])[:28]}", f"rm:d:{p['id']}")] for p in due[:3]]
    word = "diperbaharui" if bm else "renewed"
    for r in (ring or [])[:3]:
        done = _b(f"✅ {str(r['title'])[:22]} {word}", f"rn:d:{r['id']}")
        rows.append([done, _b("⏰ Esok" if bm else "⏰ Tomorrow", f"rn:t:{r['id']}")])
    if waiting(store):
        rows.append([_b("🧾 Semak transaksi" if bm else "🧾 Check payments", "tx:go")])
    return rows


# ---- bills ---------------------------------------------------------------------------------------------------------------
def _less(msg: dict[str, Any], data_end: str) -> list[list[dict[str, str]]]:
    """The message's own buttons without the row that was just used, so the others still work."""
    rows = ((msg.get("reply_markup") or {}).get("inline_keyboard")) or []
    return [r for r in rows if not any(str(b.get("callback_data") or "").endswith(data_end) for b in r)]


def _buttons_now(bot: Any, chat: int, mid: int, rows: list[list[dict[str, str]]]) -> None:
    try:
        bot.call("editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup={"inline_keyboard": rows})
    except Exception:  # noqa: BLE001 - an old message keeps its buttons: a second tap answers "already ticked"
        pass


def say_paid(store: Any, bot: Any, chat: int, mid: int, sub_id: str, now: datetime, bm: bool) -> str:
    tied = store.table(renewals.TABLE).select("*").eq("subscription_id", sub_id).eq("status", "active").execute().data or []
    done = bills.pay(store, sub_id, _today(now))
    if not done:
        bot.send(chat, "Bil itu sudah ditanda." if bm else "That bill is already ticked.", reply_to=mid)
        return "bill already ticked"
    before, patch = done
    was = {k: before.get(k) for k in ("last_paid", "next_payment", "status")}
    tt.save_chat_state(store, {"paid_undo": {"id": sub_id, **was, "renewals": [_kept(r) for r in tied]}})
    nxt = str(patch.get("next_payment") or "")[:10]
    then = (f" Bil seterusnya {bills.dm(nxt)}." if bm else f" The next bill is {bills.dm(nxt)}.") if nxt else ""
    bot.send(
        chat,
        (f"✅ {bills.label(before)} ditanda dibayar.{then}" if bm else f"✅ {bills.label(before)} ticked as paid.{then}"),
        [[_b("↩️ Batal" if bm else "↩️ Undo", f"mb:u:{sub_id}")]],
        reply_to=mid,
    )
    return "bill paid"


def on_bill(store: Any, bot: Any, link: dict[str, Any], chat: int, msg: dict[str, Any], rest: str, now: datetime) -> str:
    bm, mid = cat.lang(store) == "bm", int(msg.get("message_id") or 0)
    what, _, sub_id = rest.partition(":")
    if what == "p":
        _buttons_now(bot, chat, mid, _less(msg, sub_id))
        return say_paid(store, bot, chat, mid, sub_id, now, bm)
    sub = _get(store, db.SUBSCRIPTIONS, sub_id)
    if not sub:
        bot.send(chat, "Bil itu sudah tiada." if bm else "That bill is gone.", reply_to=mid)
        return "bill gone"
    if what == "u":
        undo = tt.chat_state(store).get("paid_undo") or {}
        bot.drop_buttons(chat, mid)
        if undo.get("id") != sub_id:
            bot.send(
                chat, "Tidak boleh dibatalkan lagi. Ubah di Langganan." if bm else "Too late to undo. Change it on Langganan."
            )
            return "undo refused"
        was = {k: undo.get(k) for k in ("last_paid", "next_payment", "status")}
        store.table(db.SUBSCRIPTIONS).update(was).eq("id", sub_id).execute()
        for r in undo.get("renewals") or []:
            store.table(renewals.TABLE).update({k: v for k, v in r.items() if k != "id"}).eq("id", r["id"]).execute()
        tt.save_chat_state(store, {"paid_undo": None})
        bot.send(chat, f"↩️ {bills.label(sub)} dikembalikan." if bm else f"↩️ {bills.label(sub)} put back.", reply_to=mid)
        return "bill undone"
    day = bills.add_days(_today(now), 1)
    title = f"Bayar {sub['vendor']}" if bm else f"Pay {sub['vendor']}"
    same = store.table(PLANS).select("id,done_on").eq("bill_id", sub_id).eq("start_date", day).execute().data or []
    if not any(not p.get("done_on") for p in same):
        _add(store, link, title, day, REMIND_AT, "", bill_id=sub_id, area="personal")
    _buttons_now(bot, chat, mid, _less(msg, sub_id))
    when = f"{bills.dm(day)} {REMIND_AT}"
    bot.send(
        chat, f"⏰ Baik, saya ingatkan {title} pada {when}." if bm else f"⏰ I will remind you on {when}: {title}.", reply_to=mid
    )
    return "bill reminder set"


def _kept(r: dict[str, Any]) -> dict[str, Any]:
    return {k: r.get(k) for k in ("id", "expires_on", "status", "told", "history")}


def on_renewal(store: Any, bot: Any, link: dict[str, Any], chat: int, msg: dict[str, Any], rest: str, now: datetime) -> str:
    bm, mid, today = cat.lang(store) == "bm", int(msg.get("message_id") or 0), _today(now)
    what, _, rid = rest.partition(":")
    r = _get(store, renewals.TABLE, rid)
    if not r:
        bot.send(chat, "Itu sudah tiada dalam senarai." if bm else "That is no longer on the list.", reply_to=mid)
        return "renewal gone"
    if what == "u":
        undo = tt.chat_state(store).get("renew_undo") or {}
        bot.drop_buttons(chat, mid)
        if undo.get("id") != rid:
            late = "Tidak boleh dibatalkan lagi. Ubah di Perancang." if bm else "Too late to undo. Change it on the planner."
            bot.send(chat, late, reply_to=mid)
            return "undo refused"
        store.table(renewals.TABLE).update({k: v for k, v in undo.items() if k != "id"}).eq("id", rid).execute()
        tt.save_chat_state(store, {"renew_undo": None})
        bot.send(chat, f"↩️ {r['title']} dikembalikan." if bm else f"↩️ {r['title']} put back.", reply_to=mid)
        return "renewal undone"
    _buttons_now(bot, chat, mid, _less(msg, rid))
    if what == "t":
        day = bills.add_days(today, 1)
        title = f"Perbaharui {r['title']}" if bm else f"Renew {r['title']}"
        same = store.table(PLANS).select("id,done_on,title").eq("start_date", day).execute().data or []
        if not any(p.get("title") == title and not p.get("done_on") for p in same):
            _add(store, link, title, day, REMIND_AT, "", area="work" if r.get("business_id") else "personal")
        when = f"{bills.dm(day)} {REMIND_AT}"
        bot.send(chat, f"⏰ Baik, saya ingatkan pada {when}." if bm else f"⏰ I will remind you on {when}.", reply_to=mid)
        return "renewal reminder set"
    if r.get("status") != "active" or renewals.left(r, today) > renewals.EARLY:
        bot.send(chat, "Itu sudah ditanda diperbaharui." if bm else "That is already marked renewed.", reply_to=mid)
        return "already renewed"
    tt.save_chat_state(store, {"renew_undo": _kept(r)})
    then = str(renewals.renew(store, r, today).get("expires_on") or "")
    on = f"{then[8:10]}/{then[5:7]}/{then[:4]}"
    said = (
        (
            f" Tarikh baharu: {on}. Betulkan di Perancang jika lain."
            if bm
            else f" New date: {on}. Correct it on the planner if it differs."
        )
        if then
        else ""
    )
    bot.send(
        chat,
        f"✅ {r['title']} diperbaharui.{said}" if bm else f"✅ {r['title']} renewed.{said}",
        [[_b("↩️ Batal" if bm else "↩️ Undo", f"rn:u:{rid}")]],
        reply_to=mid,
    )
    return "renewed"


def find_bills(store: Any, words: str) -> list[dict[str, Any]]:
    """The bills a typed name means: "unifi mobile" is one, "unifi" may be two."""
    want = [
        w for w in re.findall(r"[a-z0-9]+", str(words or "").lower()) if w not in ("bil", "bill", "the", "yang", "bulan", "ini")
    ]
    rows = store.table(db.SUBSCRIPTIONS).select("*").in_("status", ["active", "paused"]).execute().data or []
    if not want:
        return []
    return [r for r in rows if all(w in f"{r.get('vendor')} {r.get('name')}".lower() for w in want)]


def typed_paid(store: Any, bot: Any, chat: int, mid: int, words: str, now: datetime, bm: bool) -> str:
    hit = find_bills(store, words)
    if len(hit) == 1:
        return say_paid(store, bot, chat, mid, str(hit[0]["id"]), now, bm)
    hit = hit or due_bills(store, _today(now), 8)
    if not hit:
        bot.send(chat, "Tiada bil yang menunggu." if bm else "No bill is waiting.", reply_to=mid)
        return "no such bill"
    rows = [[_b(f"✅ {bills.label(s)[:50]}", f"mb:p:{s['id']}")] for s in hit[:8]]
    bot.send(chat, "Bil yang mana sudah dibayar?" if bm else "Which bill is paid?", rows, reply_to=mid)
    return "asked which bill"


# ---- reminders -----------------------------------------------------------------------------------------------------------
def _add(store: Any, link: dict[str, Any], title: str, day: str, at: str, repeat: str, **kw: Any) -> dict[str, Any]:
    row = {
        "kind": "task",
        "title": title[:200],
        "start_date": day or None,
        "at_time": at,
        "repeat": repeat if day else "",
        "area": "work",
        "remind": bool(day),
        "created_by": link.get("user_id"),
        **kw,
    }
    got = store.table(PLANS).insert(row).execute().data or []
    return got[0] if got else row


def _on(p: dict[str, Any], day: str) -> bool:
    """Is this task for `day`, and not ticked for it?"""
    start = str(p.get("start_date") or "")[:10]
    if not start or start > day or day in [str(d)[:10] for d in p.get("done_on") or []]:
        return False
    rep = p.get("repeat") or ""
    if not rep:
        return start == day
    if rep == "weekly":
        return (datetime.fromisoformat(day) - datetime.fromisoformat(start)).days % 7 == 0
    months = (int(day[:4]) - int(start[:4])) * 12 + int(day[5:7]) - int(start[5:7])
    return (rep == "monthly" or months % 12 == 0) and bills.add_months(start, months) == day


def _late(p: dict[str, Any], day: str) -> bool:
    return not p.get("repeat") and not p.get("done_on") and str(p.get("start_date") or "9999")[:10] < day


def typed_reminder(
    store: Any, bot: Any, link: dict[str, Any], chat: int, mid: int, act: dict[str, Any], now: datetime, bm: bool
) -> str:
    title, day, at = str(act.get("topic") or "").strip(), act.get("date") or "", act.get("slot") or ""
    if not title:
        ask = "Ingatkan apa, dan bila? Contoh: ingatkan bayar cukai jalan 5 Jan 9 pagi"
        bot.send(
            chat, ask if bm else "Remind you of what, and when? For example: remind me to renew road tax 5 Jan 9am", reply_to=mid
        )
        return "asked for the reminder"
    today, clock = _today(now), (now + MYT).strftime("%H:%M")
    if at and not day:
        day = today if at > clock else bills.add_days(today, 1)
    if day and (day < today or (day == today and at and at <= clock)):
        bot.send(
            chat,
            "Masa itu sudah lepas. Taip semula dengan tarikh baharu."
            if bm
            else "That time has passed. Type it again with a new date.",
            reply_to=mid,
        )
        return "reminder in the past"
    title = title[0].upper() + title[1:]
    row = _add(store, link, title, day, at, act.get("repeat") or "")
    again = {
        "weekly": ("setiap minggu", "every week"),
        "monthly": ("setiap bulan", "every month"),
        "yearly": ("setiap tahun", "every year"),
    }
    rep = again.get(row.get("repeat") or "", ("", ""))[0 if bm else 1]
    if not day:
        text = f"☑️ Disimpan dalam tugasan (tiada tarikh): {title}" if bm else f"☑️ Kept as a task with no date: {title}"
    else:
        when = f"{bills.dm(day)}/{day[:4]}" + (
            f" {at}" if at else (" (dalam laporan pagi)" if bm else " (in the morning report)")
        )
        text = (
            f"⏰ Saya ingatkan {when}{f', {rep}' if rep else ''}: {title}"
            if bm
            else f"⏰ I will remind you {when}{f', {rep}' if rep else ''}: {title}"
        )
    rows = [[_b("🗑 Batal" if bm else "🗑 Cancel", f"rm:x:{row['id']}")]] if row.get("id") else None
    bot.send(chat, text, rows, reply_to=mid)
    return "reminder kept"


def ping(store: Any, bot: Any, link: dict[str, Any], now: datetime) -> int:
    """The reminders whose hour has come. Claimed before it is sent: a reminder never comes twice."""
    here, today = now + MYT, _today(now)
    rows = store.table(PLANS).select("*").eq("remind", True).execute().data or []
    bm, n = cat.lang(store) == "bm", 0
    for p in rows:
        at = str(p.get("at_time") or "")
        if not at or str(p.get("reminded_on") or "")[:10] == today or not _on(p, today):
            continue
        gone = here.replace(tzinfo=None) - datetime.fromisoformat(f"{today}T{at}:00")
        if not timedelta(0) <= gone <= LATE:
            continue
        store.table(PLANS).update({"reminded_on": today}).eq("id", p["id"]).execute()
        done = ("✅ Sudah bayar" if bm else "✅ Paid") if p.get("bill_id") else ("✅ Siap" if bm else "✅ Done")
        later = [
            _b("⏰ 1 jam" if bm else "⏰ 1 hour", f"rm:h:{p['id']}"),
            _b("⏰ Esok" if bm else "⏰ Tomorrow", f"rm:t:{p['id']}"),
        ]
        first = [_b(done, f"mb:p:{p['bill_id']}" if p.get("bill_id") else f"rm:d:{p['id']}")]
        bot.send(int(link["chat_id"]), f"⏰ {at} · {p['title']}" + (f"\n{p['notes']}" if p.get("notes") else ""), [first, later])
        n += 1
    return n


def on_reminder(store: Any, bot: Any, link: dict[str, Any], chat: int, msg: dict[str, Any], rest: str, now: datetime) -> str:
    bm, mid = cat.lang(store) == "bm", int(msg.get("message_id") or 0)
    what, _, pid = rest.partition(":")
    p = _get(store, PLANS, pid)
    _buttons_now(bot, chat, mid, _less(msg, pid))
    if not p:
        bot.send(chat, "Peringatan itu sudah tiada." if bm else "That reminder is gone.", reply_to=mid)
        return "reminder gone"
    today = _today(now)
    if what == "x":
        store.table(PLANS).delete().eq("id", pid).execute()
        bot.send(chat, "🗑 Peringatan dibuang." if bm else "🗑 Reminder removed.", reply_to=mid)
        return "reminder removed"
    if what == "d":
        day = today if p.get("repeat") or not p.get("start_date") else str(p["start_date"])[:10]
        done = sorted({*(str(d)[:10] for d in p.get("done_on") or []), day})
        store.table(PLANS).update({"done_on": done}).eq("id", pid).execute()
        bot.send(chat, f"✅ Siap: {p['title']}" if bm else f"✅ Done: {p['title']}", reply_to=mid)
        return "reminder done"
    here = now + MYT
    if what == "h":
        then = here + timedelta(hours=1)
        day, at = then.date().isoformat(), then.strftime("%H:%M")
    else:
        day, at = bills.add_days(today, 1), str(p.get("at_time") or REMIND_AT)
    if p.get("repeat"):  # the series stays as it is; this one comes back once
        _add(store, link, p["title"], day, at, "", area=p.get("area") or "work", bill_id=p.get("bill_id"))
    else:
        store.table(PLANS).update({"start_date": day, "end_date": None, "at_time": at, "remind": True, "reminded_on": None}).eq(
            "id", pid
        ).execute()
    bot.send(chat, f"⏰ Baik, {bills.dm(day)} {at}." if bm else f"⏰ Fine, {bills.dm(day)} {at}.", reply_to=mid)
    return "reminder moved"


# ---- payments to check ---------------------------------------------------------------------------------------------------
def _unchecked(store: Any) -> list[dict[str, Any]]:
    rows = db.fetch_all(lambda: store.table(TX).select("*").eq("needs_check", True).order("id"))
    return sorted(rows, key=lambda r: (str(r["tx_date"]), str(r["id"])), reverse=True)


def waiting(store: Any) -> int:
    return len(_unchecked(store))


def _books(store: Any) -> list[tuple[str, str]]:
    rows = store.table(db.BUSINESSES).select("id,name,sort").order("sort").execute().data or []
    return [(str(r["id"]), str(r.get("name") or r["id"])) for r in rows][:4]


def card(store: Any, bm: bool, after: str = "", say: str = "", picking: str = "") -> tuple[str, list[list[dict[str, str]]]]:
    """The next payment to check (the one after `after`), or its category list when `picking` is its id."""
    rows = _unchecked(store)
    if not rows:
        done = "Semua transaksi sudah disemak. 🎉" if bm else "Every payment is checked. 🎉"
        return (f"{say}\n\n{done}" if say else done), []
    ids = [str(r["id"]) for r in rows]
    at = ids.index(picking) if picking in ids else (ids.index(after) + 1 if after in ids else 0)
    r = rows[at % len(rows)]
    rid = str(r["id"])
    cost = f"{'RM' if r.get('currency') == 'MYR' else str(r.get('currency')) + ' '}{float(r['amount'] or 0):,.2f}"
    way = {"in": ("Masuk", "In"), "out": ("Keluar", "Out"), "transfer": ("Pindahan sendiri", "Own transfer")}[r["direction"]][
        0 if bm else 1
    ]
    books = _books(store)
    whose = dict(books).get(str(r.get("business_id") or ""), "Peribadi" if bm else "Personal")
    word = CATEGORIES.get(str(r.get("category")), (str(r.get("category") or "").capitalize(),) * 2)[0 if bm else 1]
    text = "\n".join(
        x
        for x in (
            f"{say}\n" if say else "",
            f"🧾 {len(rows)} {'lagi perlu disemak' if bm else 'left to check'}",
            "",
            f"{str(r['tx_date'])[:10]} · {way} · {cost}",
            f"{r['merchant']}",
            str(r.get("description") or "")[:200],
            str(r.get("notes") or "")[:200],
            f"{'Buku' if bm else 'Books'}: {whose} · {word}",
        )
        if x is not None
    )
    if picking:
        i = 0 if bm else 1
        opts = [_b(w[i], f"tx:c:{rid}:{k}") for k, w in CATEGORIES.items()]
        return text, [*[opts[j : j + 3] for j in range(0, len(opts), 3)], [_b("⬅", f"tx:v:{rid}")]]
    buttons: list[list[dict[str, str]]] = []
    if float(r["amount"] or 0) > 0:
        buttons.append([_b(f"✅ {'Betul' if bm else 'Right'} ({whose})"[:40], f"tx:k:{rid}")])
        others = [("-", "Peribadi" if bm else "Personal"), *books]
        buttons.append([_b(name[:20], f"tx:b:{rid}:{bid}") for bid, name in others if bid != str(r.get("business_id") or "-")])
        buttons.append(
            [
                _b("🔁 Pindahan sendiri" if bm else "🔁 Own transfer", f"tx:o:{rid}"),
                _b("🏷 Kategori" if bm else "🏷 Category", f"tx:g:{rid}"),
            ]
        )
        same = _alike(r, rows)
        if len(same) > 1:
            buttons.append([_b(f"✅ Betul untuk semua {len(same)}" if bm else f"✅ Right for all {len(same)}", f"tx:a:{rid}")])
    else:
        text += "\n\n" + ("Isi jumlahnya di halaman Transaksi." if bm else "Fill in the amount on the Transactions page.")
    buttons.append([_b("⏭ Langkau" if bm else "⏭ Skip", f"tx:s:{rid}"), _b("Berhenti" if bm else "Stop", "tx:end")])
    return text, buttons


def _alike(r: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = ("merchant", "direction", "category", "business_id")
    doubtful = bills.unproven(r)  # one tap never confirms a doubtful payment together with real ones
    return [
        x
        for x in rows
        if all(x.get(k) == r.get(k) for k in keys) and float(x.get("amount") or 0) > 0 and bills.unproven(x) == doubtful
    ]


def start_check(store: Any, bot: Any, chat: int, mid: int = 0, foot: list[dict[str, str]] | None = None) -> str:
    text, buttons = card(store, cat.lang(store) == "bm")
    rows = [*buttons, *([foot] if foot else [])]
    bot.send(chat, text, rows or None, reply_to=mid or None)
    return "transactions shown"


def on_tx(store: Any, bot: Any, chat: int, msg: dict[str, Any], rest: str, now: datetime) -> str:
    bm, mid = cat.lang(store) == "bm", int(msg.get("message_id") or 0)
    if rest == "go":
        return start_check(store, bot, chat)
    if rest == "end":
        bot.drop_buttons(chat, mid)
        return "transactions stopped"
    what, _, tail = rest.partition(":")
    rid, _, value = tail.partition(":")
    say, after, picking = "", "", ""
    if what == "s":
        after = rid
    elif what in ("g", "v"):
        picking = rid if what == "g" else ""
        rows = [str(x["id"]) for x in _unchecked(store)]
        if what == "v" and rid in rows:
            after = rows[rows.index(rid) - 1] if rows.index(rid) else ""
    else:
        r = _get(store, TX, rid)
        if not r or not r.get("needs_check"):
            say = "Yang itu sudah disemak." if bm else "That one is already checked."
        elif what == "a":
            same = _alike(r, _unchecked(store))
            for x in same:
                store.table(TX).update({"needs_check": False}).eq("id", x["id"]).execute()
            say = f"✅ {len(same)} disahkan: {r['merchant']}" if bm else f"✅ {len(same)} confirmed: {r['merchant']}"
        else:
            patch: dict[str, Any] = {"needs_check": False}
            if what == "b":
                patch["business_id"] = None if value == "-" else value
            elif what == "o":
                patch.update(direction="transfer", category="lain")
            elif what == "c":
                patch = {"category": value if value in CATEGORIES else "lain"}  # whose it is may still need an answer
                picking = ""
            store.table(TX).update(patch).eq("id", rid).execute()
            say = f"✅ {r['merchant']}"
            if what == "c":
                rows = [str(x["id"]) for x in _unchecked(store)]
                after = rows[rows.index(rid) - 1] if rid in rows and rows.index(rid) else ""
    text, buttons = card(store, bm, after, say, picking)
    try:
        bot.edit(chat, mid, text, buttons)
    except Exception:  # noqa: BLE001 - too old to edit, or nothing changed: a new message says the same
        bot.send(chat, text, buttons or None)
    return f"transaction {what}"


def tap(
    store: Any, bot: Any, link: dict[str, Any], chat: int, msg: dict[str, Any], kind: str, rest: str, now: datetime | None = None
) -> str:
    now = now or datetime.now(UTC)
    if kind == "mb":
        return on_bill(store, bot, link, chat, msg, rest, now)
    if kind == "rn":
        return on_renewal(store, bot, link, chat, msg, rest, now)
    if kind == "rm":
        return on_reminder(store, bot, link, chat, msg, rest, now)
    return on_tx(store, bot, chat, msg, rest, now)
