"""Who to write to today, and Monday's money (Wan, 25 Dec 2026): a card to Wan, once each, nothing ever sent to a client."""

from __future__ import annotations

import inspect
from datetime import UTC, datetime, timedelta

import pytest
from test_telegram_bot import CHAT, LINK, Bot, store, tap

from semasa import client_care as cc
from semasa import db, leads
from semasa import telegram_bot as tb

NOW = datetime(2026, 12, 25, 1, 0, tzinfo=UTC)  # Friday, 09:00 in Malaysia
MON = datetime(2026, 12, 28, 1, 0, tzinfo=UTC)


def ago(n, now=NOW):
    return (now - timedelta(days=n)).isoformat()


def day(n, now=NOW):
    return (now + timedelta(hours=8, days=n)).date().isoformat()


def doc(i, kind="quotation", status="sent", **kw):
    base = {"id": i, "kind": kind, "status": status, "number": f"Q-{i}", "total": 8600, "currency": "MYR", "lang": "bm",
            "client": {"name": f"Syarikat {i}", "phone": "012-345 6789", "email": "a@b.my"}, "issue_date": day(-10),
            "due_date": day(20), "sent_at": None, "viewed_at": None, "paid_at": None, "business_id": "wsregulab"}
    return {**base, **kw}


def st(*docs, **kw):
    return store(**{db.BILLING_DOCS: list(docs), db.CRM_CONTACTS: [], db.SUBSCRIPTIONS: [], leads.TABLE: [], **kw})


def go(s, now=NOW):
    bot = Bot()
    return cc.run(s, bot, CHAT, now), bot


@pytest.mark.parametrize(
    ("d", "what"),
    [
        (doc(1, sent_at=ago(2)), ""),
        (doc(1, sent_at=ago(4)), "q3"),
        (doc(1, sent_at=ago(12), status="viewed"), "q7"),
        (doc(1, sent_at=ago(28), due_date=day(2)), "qend"),
        (doc(1, sent_at=ago(60), due_date=day(-30), status="expired"), "qdead"),
        (doc(1, sent_at=ago(99), due_date=day(-70), status="expired"), ""),
        (doc(1, sent_at=ago(12), status="declined"), ""),
        (doc(1, sent_at=ago(12), status="accepted"), ""),
        (doc(1, "invoice", "issued"), "unsent"),
        (doc(1, "invoice", "issued", issue_date=day(-1)), ""),
        (doc(1, "invoice", "sent", sent_at=ago(12)), ""),  # billing.py reminds about these
        (doc(1, "invoice", "paid", paid_at=ago(1)), "start"),
        (doc(1, "invoice", "paid", paid_at=ago(8)), ""),
        (doc(1, "invoice", "paid", paid_at=ago(20)), "word"),
        (doc(1, "invoice", "paid", paid_at=ago(90)), ""),
        (doc(1, "invoice", "paid", paid_at=ago(20), business_id="valorith"), ""),
        (doc(1, "receipt", "issued"), ""),
        (doc(1, "invoice", "draft"), ""),
        (doc(1, "invoice", "void"), ""),
    ],
)
def test_what_a_document_asks_for_today(d, what):
    assert cc.stage(d, [d], {}, cc.day_of(NOW.isoformat())) == what


def test_a_quiet_quotation_gets_one_card_with_a_message_and_whatsapp_and_is_not_said_again():
    s = st(doc(1, sent_at=ago(12)))
    n, bot = go(s)
    m = bot.sent()[0]
    assert n == 1 and "Q-1 · Syarikat 1 · RM8,600" in m["text"] and "12 hari lalu" in m["text"]
    row = m["reply_markup"]["inline_keyboard"][0]
    assert row[0]["copy_text"]["text"] in m["text"] and row[1]["url"].startswith("https://wa.me/60123456789?text=Hai%20Syarikat%201")
    assert "pautan online belum dibuka" in m["text"] and "Sah hingga" in m["text"]
    assert go(s, NOW + timedelta(hours=3))[0] == 0, "once a day"
    assert go(s, NOW + timedelta(days=1))[0] == 0, "and the same thing only once"
    assert "Syarikat" not in str(s.tables[db.SETTINGS]), "remembered by the document's id, never a name"


def test_no_number_shows_the_email_and_an_unsent_invoice_has_no_message():
    d = doc(1, sent_at=ago(4))
    d["client"] = {"name": "Kilang A", "email": "a@b.my"}
    _, bot = go(st(d, doc(2, "invoice", "issued")))
    first, second = bot.sent()
    assert "E-mel: a@b.my" in first["text"] and len(first["reply_markup"]["inline_keyboard"][0]) == 1
    assert "Belum dihantar" in second["text"] and "✍️" not in second["text"]


def test_a_second_payment_is_not_a_new_start_and_a_client_is_asked_for_a_word_once():
    same = {"client": {"name": "Kilang A"}}
    old, new = doc(1, "invoice", "paid", paid_at=ago(20), **same), doc(2, "invoice", "paid", paid_at=ago(1), **same)
    today = cc.day_of(NOW.isoformat())
    assert cc.stage(new, [old, new], {}, today) == "" and cc.stage(old, [old, new], {}, today) == "word"
    assert cc.stage({**new, "paid_at": ago(15)}, [old, new], {"1:word": day(-3)}, today) == ""


def test_an_expired_quotation_replaced_by_a_newer_paper_is_left_alone():
    old = doc(1, sent_at=ago(60), due_date=day(-30), status="expired", client={"name": "Kilang A"})
    assert cc.stage(old, [old, doc(2, client={"name": "kilang  a"})], {}, cc.day_of(NOW.isoformat())) == ""


@pytest.mark.parametrize("what", [k for k, v in cc.WORDS.items() if v[1]])
@pytest.mark.parametrize("lang", ["bm", "en"])
def test_every_message_fits_the_copy_button_with_a_long_name(what, lang):
    d = doc(1, lang=lang, number="WSR-QUO-2026-0123", client={"name": "x" * 60, "phone": "0123456789"})
    _, rows = cc.card(d, what, cc.day_of(NOW.isoformat()))
    assert "copy_text" in rows[0][0] and len(rows[0][0]["copy_text"]["text"]) <= 256


def test_five_cards_a_day_the_rest_tomorrow():
    s = st(*[doc(i, sent_at=ago(12)) for i in range(7)])
    assert go(s)[0] == 5 and go(s, NOW + timedelta(days=1))[0] == 2


def test_monday_adds_up_the_week_once():
    subs = [
        {"status": "active", "amount": 100, "currency": "MYR", "next_payment": day(5, MON)},
        {"status": "active", "amount": 60, "currency": "MYR", "next_payment": day(-5, MON)},
        {"status": "active", "amount": 20, "currency": "USD", "next_payment": day(5, MON)},
        {"status": "ended", "amount": 900, "currency": "MYR", "next_payment": day(5, MON)},
    ]
    s = st(
        doc(1, "invoice", "paid", paid_at=ago(2, MON), total=1000),
        doc(2, "invoice", "sent", sent_at=ago(9, MON), total=2000, due_date=day(10, MON)),
        doc(3, "invoice", "sent", sent_at=ago(40, MON), total=500, due_date=day(-9, MON)),
        doc(4, "invoice", "issued", total=15000, due_date=day(10, MON), issue_date=day(0, MON)),
        doc(5, sent_at=ago(1, MON), total=700),
        **{db.SUBSCRIPTIONS: subs, leads.TABLE: [{"status": "done", "created_at": ago(1, MON)}]},
    )
    _, bot = go(s, MON)
    text = bot.sent()[0]["text"]
    for said in (
        "Masuk 7 hari lepas: RM1,000 (1)",
        "belum dibayar: RM17,500 (3), lewat RM500 (1)",
        "Dijangka masuk 30 hari: RM2,000 (1)",
        "Langganan 30 hari: RM100 (1)",
        "menunggu jawapan: RM700 (1)",
        "Prospek minggu lepas: 1, dibalas 1",
        "1 langganan sudah",
    ):
        assert said in text, said
    assert not any("Ringkasan" in m["text"] for m in go(s, MON + timedelta(days=1))[1].sent())


def test_night_and_the_off_switch_send_nothing():
    assert go(st(doc(1, sent_at=ago(12))), NOW + timedelta(hours=15))[0] == 0
    assert go(st(doc(1, sent_at=ago(12)), **{db.SETTINGS: [{"key": "client_care", "value": {"enabled": False}}]}))[0] == 0


def test_nothing_here_can_write_to_a_client():
    code = inspect.getsource(cc)
    assert not any(w in code for w in ("GmailMCP", "WhatsAppMCP", "BILLING_OUTBOX", "CRM_OUTBOX", "requests"))


def test_the_telegram_run_carries_it_and_a_failure_never_stops_the_run(monkeypatch):
    s = st(doc(1, sent_at=ago(12)))
    bot = Bot()
    assert tb.run(s, bot, NOW, llm_factory=lambda _: None, webhook=False)["clients"] == 1
    monkeypatch.setattr(cc, "run", lambda *_: 1 / 0)
    assert tb.clients(s, bot, LINK, NOW) == 0


def test_a_prospect_wan_answered_is_kept_in_the_crm_without_consent_and_comes_back_in_three_days():
    row = {"id": 4, "status": "waiting", "platform": "threads", "author": "aminah", "need": "halal", "lang": "bm",
           "wants": "Mahu consultant halal", "url": "https://www.threads.com/@aminah/post/A1", "draft": "x"}
    s = st(**{leads.TABLE: [row], tb.INBOX: [tap(1, "ld:ok:4")]})
    bot = Bot()
    tb.run(s, bot, NOW, llm_factory=lambda _: None, webhook=False)
    kept = s.tables[db.CRM_CONTACTS]
    assert len(kept) == 1 and kept[0]["name"] == "@aminah" and kept[0]["stage"] == "prospect" and not kept[0].get("consent")
    assert kept[0]["next_action_at"] == day(3) and "disimpan dalam CRM" in bot.sent()[0]["text"]
    assert leads.keep_contact(s, row, NOW) is False and len(kept) == 1, "once a person"
    kept[0]["id"] = "c1"
    assert not any("Susulan" in m["text"] for m in go(s, NOW + timedelta(days=1))[1].sent())
    _, later = go(s, NOW + timedelta(days=3))
    card = next(m for m in later.sent() if "Susulan CRM: @aminah" in m["text"])
    assert card["reply_markup"]["inline_keyboard"][0][0]["url"] == row["url"]


def test_bukan_prospek_is_not_kept():
    s = st(**{leads.TABLE: [{"id": 4, "status": "waiting", "platform": "threads", "url": "u"}], tb.INBOX: [tap(1, "ld:no:4")]})
    tb.run(s, Bot(), NOW, llm_factory=lambda _: None, webhook=False)
    assert not s.tables[db.CRM_CONTACTS]
