"""Who Wan should write to today, and the week's money on Monday (Wan, 25 Dec 2026: "Analyze dan apply", on a Threads video of 25
automations for an agency). Semasa already sent invoice reminders and found prospects; what nobody did was follow up a quotation,
greet a client who has just paid, ask a happy one for a word, or add up the week.

Once a day, on the first Telegram run after 08:00, each thing due gets a card: what it is, a message to copy, and WhatsApp with
the message filled in when the client has a number. Every Monday one summary comes first.

SEMASA NEVER WRITES TO THE CLIENT HERE: Wan presses send. A thing is said once and remembered by the document's id only
(settings `client_care`), never by a name. The Actions log is public: counts only. Off switch: `client_care.enabled = false`.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote

from . import billing, db

KEY = "client_care"  # settings row: {"enabled": bool, "day": date, "week": "2026-W52", "done": {"<id>:<what>": date}}
MYT = timedelta(hours=8)
HOURS = range(8, 23)
CARDS_PER_DAY = 5
KEEP = timedelta(days=400)
MAX_COPY = 256  # Telegram's copy button

# what: (days, the card's title, the client's message in Malay, in English). {n} name, {no} number, {d} date
WORDS = {
    "unsent": ("📄 Belum dihantar kepada klien", "", ""),
    "q3": (
        "📨 Sebut harga belum dijawab",
        "Hai {n}, saya nak pastikan sebut harga {no} sudah sampai. Ada soalan tentang skop? "
        "Kalau ada bahagian yang perlu diubah, beritahu saja, saya kemas kini.",
        "Hi {n}, just checking that quotation {no} reached you. Any questions on the scope? "
        "If a part needs changing, let me know and I will update it.",
    ),
    "q7": (
        "📨 Sebut harga masih sepi",
        "Hai {n}, susulan untuk sebut harga {no}. Projek ini masih dalam perancangan? "
        "Kalau belum masanya, tak mengapa. Bila sesuai untuk saya hubungi semula?",
        "Hi {n}, following up on quotation {no}. Is this project still planned? "
        "If the timing is not right, no problem. When would be a good time to check again?",
    ),
    "qend": (
        "⏳ Sebut harga hampir tamat",
        "Hai {n}, sebut harga {no} sah sehingga {d}. Nak saya teruskan, atau saya lanjutkan tarikhnya?",
        "Hi {n}, quotation {no} is valid until {d}. Shall we go ahead, or would you like me to extend it?",
    ),
    "qdead": (
        "♻️ Sebut harga sudah tamat, cuba hubungi semula",
        "Hai {n}, sebut harga {no} dulu sudah tamat tempoh. Masih perlukan bantuan untuk kerja ini? "
        "Saya boleh semak semula skopnya dan keluarkan yang baharu.",
        "Hi {n}, quotation {no} has lapsed. Do you still need help with this work? "
        "I can go through the scope again and send you a new one.",
    ),
    "start": (
        "🎉 Bayaran pertama masuk, mulakan kerja",
        "Terima kasih {n}, bayaran {no} sudah diterima. Untuk mula, boleh hantar: SSM, nama dan telefon PIC, "
        "senarai produk atau alamat premis, dan dokumen sedia ada?",
        "Thank you {n}, payment for {no} is received. To start, could you send: SSM, contact person, "
        "product list or premise address, and any existing documents?",
    ),
    "word": (
        "⭐ Minta testimoni dan rujukan",
        "Hai {n}, terima kasih atas kerjasama. Boleh kongsi satu dua ayat tentang pengalaman anda, dan izinkan kami siarkan? "
        "Kalau ada kenalan yang perlukan bantuan, kami sedia.",
        "Hi {n}, thank you for working with us. Could you share a line or two about it, and let us publish it? "
        "If someone you know needs help, we are here.",
    ),
}
NOTE = {
    "unsent": "Hantar dari halaman Bil, atau batalkan kalau tidak jadi.",
    "start": "Abaikan kalau kerja ini sudah siap.",
    "word": "Abaikan kalau kerja belum siap.",
}
ORDER = ("start", "qend", "q7", "q3", "unsent", "qdead", "word")


def load(store: Any) -> dict[str, Any]:
    rows = store.table(db.SETTINGS).select("value").eq("key", KEY).execute().data or []
    return dict(rows[0]["value"]) if rows and isinstance(rows[0].get("value"), dict) else {}


def save(store: Any, value: dict[str, Any]) -> None:
    store.table(db.SETTINGS).upsert({"key": KEY, "value": value}, on_conflict="key").execute()


def day_of(v: Any) -> date | None:
    """An ISO moment or a bare date as its Malaysia date."""
    s = str(v or "")
    try:
        if len(s) <= 10:
            return date.fromisoformat(s)
        at = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (at + MYT).date() if at.tzinfo else at.date()
    except ValueError:
        return None


def who(d: dict[str, Any]) -> str:
    """One client across documents: the client's row, else the name on the paper."""
    return str(d.get("client_id") or "") or " ".join(str((d.get("client") or {}).get("name") or "").lower().split())


def stage(d: dict[str, Any], docs: list[dict[str, Any]], done: dict[str, str], today: date) -> str:
    """What this document asks of Wan today, "" for nothing. Days, not moments, so a late run changes nothing."""
    kind, status = d.get("kind"), d.get("status")
    sent, due, issued, paid = (day_of(d.get(k)) for k in ("sent_at", "due_date", "issue_date", "paid_at"))
    if kind == "invoice" and billing.parts_of(d) and status != "paid":
        return ""  # money has come in on it: the client has the paper
    if kind in ("quotation", "invoice") and status == "issued" and not sent:
        return "unsent" if issued and (today - issued).days >= 3 else ""
    if kind == "quotation" and status in ("sent", "viewed") and sent:
        if due and 0 <= (due - today).days <= 3 and (today - sent).days >= 3:
            return "qend"
        days = (today - sent).days
        return "q7" if days >= 7 else "q3" if days >= 3 else ""
    if kind == "quotation" and status == "expired" and sent and due:
        later = any(o is not d and who(o) == who(d) and (day_of(o.get("issue_date")) or due) > due for o in docs)
        return "qdead" if 7 <= (today - due).days <= 60 and not later else ""
    # what these two ask for is ws.regulab's own work, not another business's
    if kind == "invoice" and status == "paid" and paid and (d.get("business_id") or "wsregulab") == "wsregulab":
        mine = [o for o in docs if who(o) == who(d) and o.get("kind") == "invoice" and o.get("status") == "paid"]
        first = min(mine, key=lambda o: (str(o.get("paid_at") or ""), str(o["id"])))
        days = (today - paid).days
        if 0 <= days <= 3:
            return "start" if first["id"] == d["id"] else ""
        asked = any(f"{o['id']}:word" in done for o in mine if o["id"] != d["id"])
        return "word" if 14 <= days <= 60 and not asked else ""
    return ""


def phone_digits(p: Any) -> str:
    """Mirror of web/src/lib/crm.js phoneDigits: 01x becomes 601x, "" when it cannot be a number."""
    d = re.sub(r"\D", "", str(p or ""))
    return f"6{d}" if re.fullmatch(r"0\d{8,10}", d) else d if re.fullmatch(r"\d{8,15}", d) else ""


def rm(v: float) -> str:
    return f"RM{v:,.2f}".removesuffix(".00")


def total(d: dict[str, Any]) -> float:
    return float(d.get("total") or 0)


def is_myr(d: dict[str, Any]) -> bool:
    return str(d.get("currency") or "MYR").upper() == "MYR"


def amount(d: dict[str, Any]) -> str:
    return rm(total(d)) if is_myr(d) else f"{d['currency']} {total(d):,.2f}"


def card(d: dict[str, Any], what: str, today: date) -> tuple[str, list[list[dict[str, Any]]]]:
    client = d.get("client") or {}
    title, bm, en = WORDS[what]
    name = str(client.get("attention") or client.get("name") or "").strip()
    due = day_of(d.get("due_date"))
    say = (en if d.get("lang") == "en" else bm).format(n=name[:40], no=d.get("number") or "", d=f"{due:%d/%m/%Y}" if due else "")
    facts = [f"{d.get('number') or '-'} · {client.get('name') or '-'} · {amount(d)}"]
    if sent := day_of(d.get("sent_at")):
        # only the online link is seen: a client who read the attached PDF looks the same as one who read nothing
        opened = "pautan sudah dibuka" if d.get("viewed_at") else "pautan online belum dibuka"
        facts.append(f"Dihantar {sent:%d/%m} ({(today - sent).days} hari lalu), {opened}")
    if due and d.get("status") != "paid":
        late, quote_doc = (today - due).days, d.get("kind") == "quotation"
        past = f", tamat {late} hari lalu" if quote_doc else f", lewat {late} hari"
        facts.append(f"{'Sah hingga' if quote_doc else 'Tarikh akhir'} {due:%d/%m/%Y}" + (past if late > 0 else ""))
    text = f"{title}\n" + "\n".join(facts)
    row: list[dict[str, Any]] = []
    if say:
        text += f"\n\n✍️ {say}"
        if len(say) <= MAX_COPY:
            row.append({"text": "📋 Salin mesej", "copy_text": {"text": say}})
        if phone := phone_digits(client.get("phone")):
            row.append({"text": "💬 WhatsApp", "url": f"https://wa.me/{phone}?text={quote(say)}"})
        elif "@" in str(client.get("email") or ""):
            text += f"\n\nE-mel: {client['email']}"
    if NOTE.get(what):
        text += f"\n\n{NOTE[what]}"
    return text, [*([row] if row else []), [{"text": "🔗 Buka Bil", "url": f"{billing.SITE_URL.rstrip('/')}/#bil"}]]


def contact_card(c: dict[str, Any], today: date) -> tuple[str, list[list[dict[str, Any]]]]:
    late = (today - (day_of(c["next_action_at"]) or today)).days
    text = f"🔔 Susulan CRM: {c['name']}\n{c['next_action']}" + (f"\nLewat {late} hari" if late > 0 else "")
    buttons = [{"text": "🔗 Buka CRM", "url": f"{billing.SITE_URL.rstrip('/')}/#crm"}]
    if post := re.search(r"https://\S+", str(c.get("notes") or "")):
        buttons.insert(0, {"text": "🔗 Buka post", "url": post.group(0)})
    return text, [buttons]


def week_text(store: Any, docs: list[dict[str, Any]], today: date) -> str:
    """Monday's money, ringgit only, on the same rules as the page's Ringkasan wang (web/src/lib/money.js)."""
    soon, back = today + timedelta(days=30), today - timedelta(days=7)
    mine = [d for d in docs if is_myr(d)]
    came = [(day_of(at), v) for d in mine if d["kind"] == "invoice" for v, at in billing.payments_of(d)]
    paid = [v for at, v in came if at and back <= at < today]
    owed = [d for d in mine if d["kind"] == "invoice" and d["status"] in billing.OPEN]
    job = [d for d in owed if billing.on_completion(d)]
    late = [d for d in owed if d not in job and (day_of(d.get("due_date")) or today) < today]
    # an invoice the client never received is not money on its way
    sent = [d for d in owed if d not in job and d["status"] != "issued"]
    coming = [d for d in sent if today <= (day_of(d.get("due_date")) or today) <= soon]
    quotes = [d for d in mine if d["kind"] == "quotation" and d["status"] in billing.OPEN]
    q = store.table(db.SUBSCRIPTIONS).select("amount,amount_myr,currency,next_payment").eq("status", "active")
    subs = q.execute().data or []
    bills = [(day_of(s.get("next_payment")), float(s["amount_myr"] if s.get("amount_myr") is not None else s.get("amount") or 0))
             for s in subs if s.get("amount_myr") is not None or is_myr(s)]
    ahead = [v for at, v in bills if at and today <= at <= soon]
    missed = [v for at, v in bills if at and at < today]
    leads = store.table("semasa_leads").select("status,created_at").in_("status", ["waiting", "done"]).execute().data or []
    leads = [r for r in leads if (day_of(r.get("created_at")) or back) >= back]

    def line(rows: list[dict[str, Any]]) -> str:
        return f"{rm(sum(billing.balance_of(d) for d in rows))} ({len(rows)})"

    out = [
        f"🗓 Ringkasan minggu {today:%d/%m/%Y} (semua syarikat)",
        "",
        f"💰 Masuk 7 hari lepas: {rm(sum(paid))} ({len(paid)})",
        f"🧾 Invois belum dibayar: {line(owed)}" + (f", lewat {line(late)}" if late else ""),
        *([f"🛠 Baki selepas kerja siap: {line(job)}. Kerja mana yang sudah boleh ditutup?"] if job else []),
        f"📈 Dijangka masuk 30 hari: {line(coming)}",
        f"📉 Langganan 30 hari: {rm(sum(ahead))} ({len(ahead)})",
        f"📄 Sebut harga menunggu jawapan: {line(quotes)}",
        f"🎯 Prospek minggu lepas: {len(leads)}, dibalas {sum(r['status'] == 'done' for r in leads)}",
    ]
    if missed:
        out.append(f"\n⚠️ {len(missed)} langganan sudah melepasi tarikh bayar ({rm(sum(missed))}). Tandakan dibayar kalau sudah.")
    return "\n".join(out)


def run(store: Any, bot: Any, chat: int, now: datetime) -> int:
    """How many messages went. Every Telegram run asks; only the first after 08:00 does anything."""
    here = now + MYT
    today = here.date()
    if here.hour not in HOURS:
        return 0
    state = load(store)
    if state.get("enabled") is False or state.get("day") == today.isoformat():
        return 0
    done = {k: v for k, v in (state.get("done") or {}).items() if (day_of(v) or today) > today - KEEP}
    state = {**state, "day": today.isoformat(), "done": done}
    save(store, state)  # the claim comes first: two runs in one minute do not both send
    docs = store.table(db.BILLING_DOCS).select("*").execute().data or []
    n, iso = 0, today.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"
    if today.weekday() < 3 and state.get("week") != week:  # Monday, or the next two days when Monday had no run
        bot.send(chat, week_text(store, docs, today))
        state = {**state, "week": week}
        save(store, state)
        n += 1
    todo = [(what, d) for d in docs if (what := stage(d, docs, done, today)) and f"{d['id']}:{what}" not in done]
    todo.sort(key=lambda t: ORDER.index(t[0]))
    cards = [(f"{d['id']}:{what}", *card(d, what, today)) for what, d in todo]
    due = store.table(db.CRM_CONTACTS).select("id,name,notes,next_action,next_action_at").neq("next_action", "") \
        .lt("next_action_at", (today + timedelta(days=1)).isoformat()).execute().data or []
    for c in due:
        key = f"{c['id']}:{c['next_action_at']}"
        if key not in done:
            cards.append((key, *contact_card(c, today)))
    for key, text, buttons in cards[:CARDS_PER_DAY]:  # the rest wait for tomorrow
        bot.send(chat, text, buttons)
        done[key] = today.isoformat()
        save(store, {**state, "done": done})
        n += 1
    return n
