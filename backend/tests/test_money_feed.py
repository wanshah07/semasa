"""Transaksi from the payment mail, bills that tick themselves, reminders on Telegram (Wan, 26 Dec 2026). Made-up mail only."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fakestore import FakeStore
from test_telegram_bot import CHAT, LINK, Bot
from test_telegram_bot import store as bot_store

from semasa import bills, db, foryou, money_feed, money_mail, renewals
from semasa import telegram_bot as tb
from semasa import telegram_money as tm
from semasa import telegram_talk as talk

NOW = datetime(2027, 1, 9, 22, 50, tzinfo=UTC)  # 06:50 MYT on 10 Jan 2027
TODAY = "2027-01-10"
OWN = {"names": ["Ali Bin Abu Contoh"], "emails": ["ali@contoh.my"], "book": ""}
ROOT = Path(__file__).resolve().parents[2]


def verdict(domain, dmarc="pass"):
    return (f"mx.google.com; dkim=pass header.i=@{domain} header.s=s1 header.b=Ab1; spf=pass (google.com: domain of x@{domain} "
            f"designates 192.0.2.1 as permitted sender) smtp.mailfrom=x@{domain}; dmarc={dmarc} (p=REJECT sp=REJECT dis=NONE) "
            f"header.from={domain}")  # fmt: skip


def mail(sender, subject, text, at="2027-01-09T05:00:00Z", mid="m1", auth=None):
    auth = verdict(sender.rpartition("@")[2]) if auth is None else auth
    return {"id": mid, "at": at, "sender": sender, "subject": subject, "text": text, "auth": auth}


ATOME = "Dear X, We are pleased to inform you that your payment of RM{} for {} using your Atome Card ending in *1234 has been"


def one(*a, own=OWN, **kw):
    got = money_mail.parse(mail(*a, **kw), own)
    assert len(got) == 1, got
    return got[0]


# ---- one mail ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("01-12-2026 19:34:19", "2026-12-01"),
        ("17-Nov-2026", "2026-11-17"),
        ("25DEC2026", "2026-12-25"),
        ("01Dec26", "2026-12-01"),
        ("December 3, 2026", "2026-12-03"),
        ("2026-11-02 18:58", "2026-11-02"),
        ("25-12-26", "2026-12-25"),
        ("07 Desember 2026", "2026-12-07"),
        ("31-02-2026", ""),
        ("nothing", ""),
    ],
)
def test_every_date_a_malaysian_receipt_prints(text, want):
    assert money_mail.day_of(text) == want


def test_a_card_payment_knows_its_shop_and_an_unknown_one_waits():
    r = one("no-reply@service.atome.my", "Transaction Confirmation: X", ATOME.format("26.80", "MCDONALDS-TMN X"))
    assert (r["amount"], r["category"], r["needs_check"], r["account_last4"]) == (26.8, "makan", False, "1234")
    r = one("no-reply@service.atome.my", "Transaction Confirmation: X", ATOME.format("1,380.00", "ZZQ TRADING"))
    assert (r["amount"], r["merchant"], r["needs_check"]) == (1380.0, "Zzq Trading", True)
    assert (
        money_mail.parse(mail("no-reply@service.atome.my", "Transaction declined at ZZQ", ATOME.format("9.00", "ZZQ")), OWN) == []
    )


def test_money_from_wan_himself_is_a_transfer_and_from_anyone_else_waits():
    text = "Money received Hi Ali, You've received RM1570.00 from {}. For additional information"
    assert one("alerts@gxbank.my", "Money received", text.format("ALI BIN ABU CONT"))["direction"] == "transfer"
    r = one("alerts@gxbank.my", "Money received", text.format("SITI CONTOH"))
    assert (r["direction"], r["needs_check"]) == ("in", True)


def test_a_payer_the_bank_hides_is_never_called_income_for_certain():
    text = "Transaction Date & Time: 20/12/2026 23:39:50 Account Number: xxxx-xxxxx-xx9999 Amount: RM31.88 From, Bank"
    r = one(
        "transnotice@connect.hongleong.com.my", "Transactions: You Have Received a Payment", text, own={**OWN, "book": "valorith"}
    )
    assert (r["tx_date"], r["amount"], r["business_id"], r["needs_check"]) == ("2026-12-20", 31.88, "valorith", True)


def test_a_customer_on_the_booking_page_is_masked_and_wans_own_test_is_a_transfer():
    text = "RM 35 .00 Payment Successful Payment Id pay_ABC123 Amount RM 35 .00 Customer Details {} +60110000000 You can view"
    subject = "Razorpay Curlec | Payment successful for WS REGULAB SOLUTIONS"
    r = one("no-reply@curlec.com", subject, text.format("pelanggan@contoh.com"))
    assert (r["direction"], r["amount"], r["reference"]) == ("in", 35.0, "pay_ABC123")
    assert "pelanggan@" not in r["merchant"] and "pel***@contoh.com" in r["merchant"]
    assert one("no-reply@curlec.com", subject, text.format("ali@contoh.my"))["direction"] == "transfer"
    assert money_mail.parse(mail("no-reply@curlec.com", "Payment successful for WS REGULAB SOLUTIONS", text), OWN) == [], (
        "the payer's copy"
    )


def test_an_amount_only_in_the_pdf_is_said_never_guessed():
    r = one("payments-noreply@google.com", "Google Workspace: Your invoice is available for x.com", "Invoice number 575 x")
    assert r["amount"] == 0.0 and r["needs_check"] and "lampiran" in r["notes"]


def test_foreign_receipts_keep_their_currency_and_what_the_card_took():
    text = "Contoh Inc. $10.80 Charged RM45.94 using 1 USD = 4.2 MYR Date October 27, 2026 Payment method Visa •••• 5678"
    r = one("notifications@link.com", "Your Contoh Inc. receipt", text)
    assert (r["amount"], r["currency"], r["amount_myr"], r["tx_date"]) == (10.8, "USD", 45.94, "2026-10-27")
    assert money_mail.parse(mail("notifications@link.com", "Your Contoh Inc. receipt", "Contoh Inc. $0.00 Manage"), OWN) == []
    r = one("noreply@midtrans.com", "Terima kasih atas pembayaran Anda - KiosAPI - MTR1", "Total Pembayaran IDR 92.117 Status")
    assert (r["amount"], r["currency"]) == (92117.0, "IDR")


def test_a_bill_says_what_is_owed_and_what_is_an_old_debt():
    text = (
        "Account: 7000000001 Bill date: 7 Dec 2026 Bill due by: 28 Dec 2026 Outstanding amount: RM 125.10 "
        "Current Charges: RM 62.55 Amount Payable: RM 125.10 Avoid"
    )
    b = one("unifibill@unifi.com.my", "Your Unifi Mobile bill for Dec 2026 is ready!", text)
    assert (b["kind"], b["due"], b["amount"], b["arrears"]) == ("bill", "2026-12-28", 125.1, 62.55)


def test_a_mail_nobody_wrote_a_rule_for_gives_nothing():
    assert money_mail.parse(mail("someone@contoh.com", "Payment receipt RM500", "Total RM500.00"), OWN) == []
    assert money_mail.parse({"id": "x", "at": "not a date", "sender": "alerts@gxbank.my"}, OWN) == []


# ---- one payment, one row ------------------------------------------------------------------------------------------------
def row(merchant, amount, day="2027-01-09", **kw):
    base = {"tx_date": day, "direction": "out", "merchant": merchant, "description": "", "amount": amount, "currency": "MYR",
            "amount_myr": None, "category": "lain", "method": "", "account_last4": "", "reference": "", "business_id": None,
            "needs_check": False, "notes": "", "_at": "2027-01-09T05:00:00Z"}  # fmt: skip
    return {**base, **kw}


def test_the_bank_and_the_shop_telling_of_one_payout_make_one_row():
    shop = row("TikTok Shop (bayaran penjual)", 31.88, direction="in", _via="shop")
    bank = row("Pembayar tidak dinamakan", 31.88, direction="in", _via="bank", method="Hong Leong", needs_check=True)
    kept, fixes = money_feed.tidy([bank, shop], [])
    assert [r["merchant"] for r in kept] == [shop["merchant"]] and fixes == []
    kept, fixes = money_feed.tidy([shop], [{**bank, "id": "b1", "_via": ""}])
    assert kept == [] and fixes[0][0]["id"] == "b1" and fixes[0][1]["needs_check"] is False
    other = {**bank, "amount": 50.0}
    assert money_feed.tidy([other, shop], [])[0] == [shop, other], "another amount is another payment"


def test_the_pumps_hold_gives_way_to_the_real_amount():
    hold, real = (
        row("Shell", 200, _via="card", method="Atome Card"),
        row("Shell", 33.17, _via="card", method="Atome Card", _at="2027-01-09T06:00:00Z"),
    )
    assert money_feed.tidy([hold, real], [])[0] == [real]
    assert money_feed.tidy([real], [{**hold, "id": "h"}]) == ([], [({**hold, "id": "h"}, {"amount": 33.17})])
    assert money_feed.tidy([hold], [{**real, "id": "r"}]) == ([], []), "a hold read after the real amount is loaded"
    a, b = (
        row("Shell", 40, _via="card", method="Atome Card"),
        row("Shell", 12, _via="card", method="Atome Card", _at="2027-01-09T09:00:00Z"),
    )
    assert len(money_feed.tidy([a, b], [])[0]) == 2, "two fills in one day are two payments"


def test_a_receipt_and_the_card_alert_are_one_payment_and_two_receipts_are_two():
    card = row("Anthropic* Claude Sub", 472.24, _via="card", method="Atome Card")
    receipt = row("Anthropic", 108, currency="USD", amount_myr=467.56, _via="receipt")
    assert money_feed.tidy([receipt, card], [])[0] == [card]
    a, b = (
        row("Contoh", 5.4, currency="USD", _via="receipt", reference="1111-1"),
        row("Contoh", 5.4, currency="USD", _via="receipt", reference="2222-2"),
    )
    assert len(money_feed.tidy([a, b], [])[0]) == 2
    assert len(money_feed.tidy([a, {**a}], [])[0]) == 1, "the same receipt number is the same payment"


def test_a_shop_follows_only_what_wan_confirmed_twice_the_same_way():
    new = row("Zzq Trading", 10, needs_check=True)
    said = [
        row("Zzq Trading", 5, "2026-12-01", category="bekalan", business_id="valorith"),
        row("Zzq Trading", 6, "2026-12-08", category="bekalan", business_id="valorith"),
    ]
    got = money_feed.learn(new, said)
    assert (got["needs_check"], got["category"], got["business_id"]) == (False, "bekalan", "valorith")
    assert (
        money_feed.learn(new, said[:1])["needs_check"]
        and money_feed.learn(new, [said[0], {**said[1], "business_id": None}])["needs_check"]
    )
    trip = row("Lalamove", 10, needs_check=True)
    assert money_feed.learn(trip, [{**x, "merchant": "Lalamove"} for x in said])["needs_check"], "each trip is asked"


# ---- bills ---------------------------------------------------------------------------------------------------------------
def sub(i, vendor, name="Bil", **kw):
    return {"id": i, "vendor": vendor, "name": name, "category": "telco", "status": "active", "cycle": "monthly",
            "amount": 100.0, "currency": "MYR",
            "amount_myr": None, "next_payment": "2027-01-04", "last_paid": "2026-12-04",
            "auto_pay": False, "account_ref": "", **kw}  # fmt: skip


HOME_NO, MOBILE_NO, TNB_NO = "1000000002", "7000000001", "210000000099"  # made up
HOME = sub("home", "Unifi", "Home", account_ref=HOME_NO, amount=147.35)
MOBILE = sub("mobile", "Unifi", "Mobile postpaid", account_ref=MOBILE_NO, amount=62.55)


def test_a_payment_goes_to_the_account_it_names_and_never_to_the_other_line():
    pay = row("Unifi (TM)", 147.35, _vendor="unifi", _account="1000000002")
    assert bills.match(pay, [MOBILE, HOME])["id"] == "home"
    assert bills.match({**pay, "_account": "9999999999"}, [MOBILE, HOME]) is None, "an account Langganan does not have"
    assert bills.match({**pay, "_account": ""}, [MOBILE, HOME]) is None, "two lines and no account: not guessed"
    assert bills.match(row("Google Cloud", 26, _vendor="google cloud"), [sub("w", "Google", "Workspace")]) is None
    claude = sub("c", "Anthropic", "Claude", amount=108, currency="USD", amount_myr=457.0)
    assert bills.match(row("Anthropic", 472, _vendor="anthropic"), [claude])["id"] == "c"
    assert bills.match(row("Anthropic", 40, _vendor="anthropic"), [claude]) is None, "a small top-up is not the subscription"
    car = sub("car", "BJAK", "Kereta", account_ref="ABC1234", cycle="yearly", category="insurance")
    assert (
        bills.match(row("Policystreet", 900, _vendor="policystreet", _account="ABC1234", category="insurans"), [car])["id"]
        == "car"
    )
    assert (
        bills.match(row("PolicyStreet", 900, description="Car insurance for ABC1234", category="insurans"), [car])["id"] == "car"
    )
    service = row("Bengkel", 495, description="Service ABC1234", category="pengangkutan")
    assert bills.match(service, [car]) is None, "the garage names the same plate"


def paid(i, day, amount, **kw):
    return row("X", amount, day, id=f"t-{i}-{day}", subscription_id=i, **kw)


def settle(subs, txs=(), notices=(), told=()):
    patches, say = bills.settle(list(subs), list(txs), list(notices), TODAY, set(told))
    return patches, [x["key"].split(":")[0] for x in say], say


def test_months_of_payments_bring_a_row_up_to_date():
    s = sub("c", "Anthropic", next_payment="2026-11-03", last_paid="2026-10-03", auto_pay=True)
    patches, keys, _ = settle([s], [paid("c", "2026-11-03", 100), paid("c", "2026-12-03", 100), paid("c", "2027-01-03", 100)])
    assert patches["c"] == {"last_paid": "2027-01-03", "next_payment": "2027-02-03"} and keys == ["paid"]
    assert settle([{**s, **patches["c"]}], [paid("c", "2027-01-03", 100)]) == ({}, [], []), "a second night changes nothing"


def test_a_second_payment_for_the_same_month_is_asked_about_and_moves_nothing():
    s = sub("t", "TIME", next_payment="2027-01-04")
    patches, keys, _ = settle([s], [paid("t", "2027-01-03", 100), paid("t", "2027-01-08", 100)])
    assert patches["t"]["next_payment"] == "2027-02-04" and keys == ["double", "paid"]


def test_a_paused_line_still_paid_or_billed_is_said_once():
    s = {**HOME, "status": "paused"}
    note = {"_sub": "home", "stated": "2026-12-16", "due": "2027-01-06", "amount": 147.35, "arrears": 0}
    patches, keys, say = settle([s], [paid("home", "2027-01-02", 147.35)], [note])
    assert sorted(keys) == ["billed", "still"] and "next_payment" not in patches["home"]
    assert settle([s], [paid("home", "2027-01-02", 147.35)], [note], told=[x["key"] for x in say])[1] == []


def test_a_bill_sets_the_date_and_a_paid_one_steps_past_it():
    note = {"_sub": "mobile", "stated": "2026-12-07", "due": "2026-12-28", "amount": 70.0, "arrears": 0}
    old = {**MOBILE, "next_payment": "2026-10-28", "last_paid": None}
    patches, keys, _ = settle([old], [], [note])
    assert patches["mobile"] == {"next_payment": "2026-12-28", "amount": 70.0} and keys == ["bill"]
    patches, keys, _ = settle([old], [paid("mobile", "2026-12-20", 70.0)], [note])
    assert patches["mobile"]["next_payment"] == "2027-01-28" and keys == ["paid", "price"]
    owed = {**note, "arrears": 62.55, "amount": 125.1}
    assert settle([old], [], [owed])[0]["mobile"] == {"amount": 125.1}, "an older month still owed stays late"


def test_an_automatic_charge_that_never_came_is_asked_about():
    s = sub("r", "Render", next_payment="2026-12-20", auto_pay=True)
    assert settle([s])[1] == ["quiet"] and settle([{**s, "next_payment": "2027-01-08"}])[1] == []


def test_the_page_and_the_worker_step_a_bill_the_same_way():
    assert bills.paid_patch({"cycle": "monthly", "next_payment": "2026-12-31"}, "2027-01-02")["next_payment"] == "2027-01-31"
    assert bills.paid_patch({"cycle": "yearly", "next_payment": "2026-12-01"}, "2026-11-02")["next_payment"] == "2027-12-01"
    assert bills.paid_patch({"cycle": "quarterly", "next_payment": "2026-11-30"}, "2026-12-02")["next_payment"] == "2027-02-28"
    assert bills.paid_patch({"cycle": "one_time", "next_payment": "2026-12-01"}, "2026-11-02")["status"] == "ended"


# ---- the night -----------------------------------------------------------------------------------------------------------
class Gmail:
    def __init__(self, mails, shut=()):
        self.mails, self.shut, self.since = mails, shut, {}

    def read(self, email, since):
        self.since[email] = since
        if email in self.shut:
            raise RuntimeError(f"closed {email}")
        return self.mails.get(email, [])


CFG = {"mailboxes": [{"n": 4, "email": "a@contoh.my", "label": "A"},
                     {"n": 1, "email": "b@contoh.my", "label": "B", "book": "valorith"}],
       "names": OWN["names"], "emails": OWN["emails"]}  # fmt: skip
TNB = "REFERENCE NUMBER MYTN1 TRANSACTION DATE 09-Jan-2027 ACCOUNT NUMBER 210000000099 AMOUNT (RM) 95.65 TRANSACTION METHOD TNG"


def money_store(**kw):
    tables = {
        db.SETTINGS: [{"key": "transactions", "value": CFG}],
        db.SUBSCRIPTIONS: [sub("tnb", "TNB", "Electricity", category="utilities", account_ref=TNB_NO)],
        money_feed.TABLE: [],
        bills.PLANS: [{"id": "p1", "bill_id": "tnb", "done_on": [], "repeat": "", "kind": "task"}],
    }
    return FakeStore(**{**tables, **kw})


def state(st):
    return next((r["value"] for r in st.tables[db.SETTINGS] if r["key"] == "transactions_state"), None)


def test_a_night_loads_the_mail_once_ticks_the_bill_and_closes_its_reminder():
    st = money_store()
    box = {"a@contoh.my": [mail("do-not-reply-mytnb@tnb.com.my", "Your Payment Was Successful", TNB)]}
    out = money_feed.run(st, Gmail(box), NOW)
    got = st.tables[money_feed.TABLE]
    assert (out["new"], out["bills"], len(got)) == (1, 1, 1)
    assert (got[0]["source_ref"], got[0]["subscription_id"], got[0]["source"], got[0]["amount"]) == ("4m1", "tnb", "email", 95.65)
    assert "210000000099" not in str(got[0]), "only the last four digits are kept"
    assert st.tables[db.SUBSCRIPTIONS][0]["next_payment"] == "2027-02-04" and st.tables[bills.PLANS][0]["done_on"] == [TODAY]
    assert "TNB" in state(st)["news"][0]["bm"]
    again = money_feed.run(st, Gmail(box), NOW)
    assert (again["new"], again["bills"], len(st.tables[money_feed.TABLE])) == (0, 0, 1)
    assert len(state(st)["news"]) == 1, "not told twice, and not lost before the report has said it"


def test_one_closed_mailbox_keeps_its_place_and_does_not_stop_the_other():
    st = money_store()
    gm = Gmail({"b@contoh.my": []}, shut=("a@contoh.my",))
    out = money_feed.run(st, gm, NOW)
    boxes = state(st)["boxes"]
    assert out["unread_boxes"] == 1 and "@" not in boxes["4"]["error"] and boxes["1"]["ok"] == NOW.isoformat()
    later = datetime(2027, 1, 14, 22, 50, tzinfo=UTC)
    money_feed.run(st, gm, later)
    assert (later - gm.since["a@contoh.my"]).days == 10 and (NOW - gm.since["b@contoh.my"]).days == 3


def test_a_dry_run_writes_nothing_and_no_mailbox_named_means_none_opened():
    st = money_store()
    out = money_feed.run(
        st, Gmail({"a@contoh.my": [mail("do-not-reply-mytnb@tnb.com.my", "Your Payment Was Successful", TNB)]}), NOW, dry=True
    )
    assert out["dry"] and out["new"] == 1 and st.tables[money_feed.TABLE] == [] and state(st) is None
    gm = Gmail({})
    assert "note" in money_feed.run(money_store(**{db.SETTINGS: []}), gm, NOW) and gm.since == {}


def renewal(i="r1", **kw):
    row = {"id": i, "title": "SSM Contoh", "kind": "business", "expires_on": "2027-03-01", "cycle_months": 12, "cost": 60}
    row |= {"remind_days": [60, 30, 7], "client_id": None, "subscription_id": None, "needs_check": True, "status": "active"}
    return {**row, "told": [], "history": [], **kw}


def test_a_renewal_speaks_once_at_each_of_its_days():
    st = money_store(**{renewals.TABLE: [renewal()]})
    say = lambda day: renewals.report(st, day)[0]  # noqa: E731
    assert say("2026-12-20") == [], "71 days away"
    first = say(TODAY)
    assert len(first) == 1 and "50 hari" in first[0] and "RM60.00" in first[0] and "semak tarikh" in first[0]
    assert say(TODAY) == [] and len(say("2027-01-31")) == 1 and say("2027-02-05") == []
    assert say("2027-02-23") == [], "from a week away the calendar's own lines say it every day"
    assert st.tables[renewals.TABLE][0]["told"] == ["2027-03-01:60", "2027-03-01:30", "2027-03-01:7"]


def test_renewed_counts_from_the_date_on_the_paper_and_a_thing_that_only_ends_is_finished():
    assert renewals.next_expiry(renewal(), "2027-02-20") == "2028-03-01"
    assert renewals.next_expiry(renewal(expires_on="2024-03-01"), TODAY) == "2027-03-01", (
        "years behind: the first date still ahead"
    )
    assert renewals.next_expiry(renewal(expires_on="2027-01-31", cycle_months=1), "2027-02-28") == "2027-03-31"
    st = money_store(**{renewals.TABLE: [renewal(cycle_months=0)]})
    assert (
        renewals.renew(st, renewal(cycle_months=0), TODAY)["status"] == "ended"
        and st.tables[renewals.TABLE][0]["status"] == "ended"
    )


def test_paying_the_bill_renews_what_is_tied_to_it_and_undo_takes_both_back():
    tied = renewal("a", subscription_id=BILL, expires_on="2027-01-20")
    st, bot = chat_store(**{renewals.TABLE: [tied, renewal("b", expires_on="2027-01-20")]}), Bot()
    press(st, bot, f"mb:p:{BILL}")
    rows = {r["id"]: r for r in st.tables[renewals.TABLE]}
    assert (rows["a"]["expires_on"], rows["b"]["expires_on"]) == ("2028-01-20", "2027-01-20")
    press(st, bot, f"mb:u:{BILL}")
    assert rows["a"]["expires_on"] == "2027-01-20" or st.tables[renewals.TABLE][0]["expires_on"] == "2027-01-20"


def test_the_renewed_button_moves_it_once_and_can_be_undone():
    rid = "22222222-0000-4000-8000-000000000002"
    st, bot = chat_store(**{renewals.TABLE: [renewal(rid, expires_on="2027-01-14")]}), Bot()
    lines, buttons = talk.money_part(st, NOW)
    data = [b["callback_data"] for r in buttons for b in r]
    assert not any("SSM" in x for x in lines), "four days away: the calendar's lines say it"
    assert f"rn:d:{rid}" in data and all(len(d.encode()) <= 64 for d in data)
    r = st.tables[renewals.TABLE][0]
    assert (
        press(st, bot, f"rn:d:{rid}") == "renewed" and r["expires_on"] == "2028-01-14" and "14/01/2028" in bot.sent()[-1]["text"]
    )
    assert press(st, bot, f"rn:d:{rid}") == "already renewed" and r["expires_on"] == "2028-01-14"
    assert press(st, bot, f"rn:u:{rid}") == "renewal undone" and r["expires_on"] == "2027-01-14"
    press(st, bot, f"rn:t:{rid}")
    press(st, bot, f"rn:t:{rid}")
    assert [p["title"] for p in st.tables[bills.PLANS]] == ["Perbaharui SSM Contoh"]


def test_the_search_asks_only_for_the_listed_senders_and_only_reads():
    q = money_feed.query(NOW)
    assert "from:alerts@gxbank.my" in q and q.startswith("after:") and "-from:me" in q
    code = foryou.render(money_feed._CELL, {"query": q, "n": 1, "account": "x"})
    compile(code, "cell", "exec")
    assert money_feed._CELL.count("call(") == 1 and "GMAIL_FETCH_EMAILS" in money_feed._CELL
    src = Path(money_feed.__file__).read_text()
    assert not any(w in src for w in ("GMAIL_SEND", "GMAIL_MODIFY", "GMAIL_MOVE", "GMAIL_DELETE", "GMAIL_ADD_LABEL"))


def test_the_cell_really_runs_and_cleans_the_mail(capsys):
    m = {"messageId": "m9", "messageTimestamp": "2027-01-01T00:00:00Z", "sender": "X@Contoh.my", "subject": "S",
         "messageText": "<style>p{}</style><p>Amount&nbsp;RM5.00</p> https://x.y/z"}  # fmt: skip
    heads = [{"name": "Authentication-Results", "value": "mx.google.com;\r\n   dmarc=pass header.from=contoh.my"},
             {"name": "From", "value": '"<alerts@gxbank.my>" <X@Contoh.my>'},
             {"name": "Authentication-Results", "value": "mx.google.com; dmarc=pass header.from=gxbank.my"}]  # fmt: skip
    full = {**m, "payload": {"headers": heads}}

    def read(answer):
        asked = []

        def tool(_slug, args, **_k):
            asked.append(args["include_payload"])
            return answer(args["include_payload"])

        code = foryou.render(money_feed._CELL, {"query": "q", "n": 1, "account": "x"})
        exec(compile(code, "cell", "exec"), {"run_composio_tool": tool})  # noqa: S102
        out = json.loads(capsys.readouterr().out.split(foryou._MARK)[1])
        assert out["ok"], out
        return out["out"]["mails"], asked

    ok = lambda x: ({"data": {"messages": [x], "nextPageToken": ""}}, "")  # noqa: E731
    (got,), asked = read(lambda _full: ok(full))
    assert got["text"] == "Amount RM5.00" and money_mail.address(got["sender"]) == "x@contoh.my" and asked == [True]
    assert got["auth"] == "mx.google.com; dmarc=pass header.from=contoh.my", "the topmost is Gmail's"
    # the fuller answer refused, or come back without the words: the plain one is read, and the mail then waits for a tap
    for broken in ((None, "too large"), ok({**full, "messageText": ""})):
        (got,), asked = read(lambda payload, broken=broken: broken if payload else ok(m))
        assert (got["text"], got["auth"], asked) == ("Amount RM5.00", "", [True, False])


# ---- a forged mail (26 Dec 2026) -------------------------------------------------------------------------
def test_the_name_in_front_of_an_address_is_never_the_address():
    for raw in ('"<alerts@gxbank.my>" <x@evil.example>', "(alerts@gxbank.my) x@evil.example", "<a@gxbank.my> <x@evil.example>",
                "alerts@gxbank.my, Bank <x@evil.example>"):  # fmt: skip
        assert money_mail.address(raw) == "x@evil.example", raw
    assert money_mail.address("Contoh, Sdn Bhd <Bil@Contoh.my>") == "bil@contoh.my"
    assert money_mail.address("Bil <bil@contoh.my>") == money_mail.address("bil@contoh.my") == "bil@contoh.my"
    assert money_mail.address("") == money_mail.address(None) == money_mail.address("Bank") == ""


def test_only_gmails_own_verdict_on_a_known_domain_counts():
    ok = lambda auth, sender="alerts@gxbank.my": money_mail.verified({"sender": sender, "auth": auth})  # noqa: E731
    assert ok(verdict("gxbank.my")) and ok(verdict("time.com.my"), "no-reply@time.com.my")
    assert ok(verdict("hongleong.com.my"), "transnotice@connect.hongleong.com.my"), "signed by the parent domain"
    assert ok("mx.google.com; dkim=pass header.i=@gxbank.my header.s=a; spf=neutral smtp.mailfrom=x@m.example"), "no DMARC"
    bad = {
        "nothing to read": "",
        "failed": verdict("gxbank.my", "fail"),
        "another domain passed": verdict("evil.example"),
        "someone else's server": verdict("gxbank.my").replace("mx.google.com", "mx.evil.example"),
        "written in a comment": "mx.google.com; spf=pass (x; dmarc=pass header.from=gxbank.my) smtp.mailfrom=x@evil.example",
        "written in a quoted name": 'mx.google.com; spf=pass smtp.mailfrom="a; dmarc=pass header.from=gxbank.my"@evil.example',
        "two verdicts": verdict("gxbank.my") + "; dmarc=pass header.from=gxbank.my",
        "cut short": "mx.google.com; dmarc=pass (p=REJECT header.from=gxbank.my",
        "a look-alike": verdict("evilgxbank.my"),
        "a public suffix": "mx.google.com; dkim=pass header.i=@com.my",
    }
    assert [k for k, v in bad.items() if ok(v)] == []
    assert not ok(verdict("evil.example"), "pay@evil.example"), "really from evil.example, which is no biller"
    assert not ok(verdict("evilsupabase.com"), "x@evilsupabase.com")
    assert not ok("mx.google.com; dkim=pass header.i=@com.my", "no-reply@time.com.my")


def test_a_forged_payment_waits_and_ticks_the_bill_only_after_wan_confirms_it():
    st = money_store()
    fake = mail("do-not-reply-mytnb@tnb.com.my", "Your Payment Was Successful", TNB, auth=verdict("evil.example"))
    out = money_feed.run(st, Gmail({"a@contoh.my": [fake]}), NOW)
    row, bill = st.tables[money_feed.TABLE][0], st.tables[db.SUBSCRIPTIONS][0]
    assert (out["new"], out["to_check"], out["unproven"], out["bills"]) == (1, 1, 1, 0)
    assert row["needs_check"] and row["notes"].startswith(bills.UNPROVEN) and bill["next_payment"] == "2027-01-04"
    assert st.tables[bills.PLANS][0]["done_on"] == [] and state(st)["news"] == []
    row["needs_check"] = False  # his tap
    assert money_feed.run(st, Gmail({}), NOW)["bills"] == 1 and st.tables[db.SUBSCRIPTIONS][0]["next_payment"] == "2027-02-04"


def test_a_name_pretending_to_be_the_biller_is_nobody():
    st = money_store()
    who = '"<do-not-reply-mytnb@tnb.com.my>" <x@evil.example>'
    fake = mail(who, "Your Payment Was Successful", TNB, auth=verdict("evil.example"))
    out = money_feed.run(st, Gmail({"a@contoh.my": [fake]}), NOW)
    assert (out["new"], out["bills"], st.tables[money_feed.TABLE]) == (0, 0, [])


def test_a_forged_mail_does_not_push_the_real_one_out_or_learn_from_it():
    real = mail("no-reply@service.atome.my", "Transaction Confirmation: X", ATOME.format("26.80", "ZZQ TRADING"))
    fake = {**real, "id": "m0", "auth": ""}
    st = money_store()
    st.tables[money_feed.TABLE] = [row("Zzq Trading", 9, f"2027-01-0{d}", id=f"h{d}", needs_check=False) for d in (2, 3)]
    money_feed.run(st, Gmail({"a@contoh.my": [fake]}), NOW)
    money_feed.run(st, Gmail({"a@contoh.my": [fake, real]}), NOW)
    got = {r["source_ref"]: r["needs_check"] for r in st.tables[money_feed.TABLE] if r.get("source_ref")}
    assert got == {"4m0": True, "4m1": False}


def test_a_bill_from_an_unconfirmed_sender_changes_nothing_and_is_said_once():
    s = sub("tnb", "TNB", next_payment="2027-01-04")
    note = {"_sub": "tnb", "stated": "2027-01-05", "due": "2027-01-25", "amount": 900.0, "arrears": 0}
    said = bills.doubtful([s], [note], set())
    assert len(said) == 1 and "RM900.00" in said[0]["bm"] and "tidak diubah" in said[0]["bm"]
    assert bills.doubtful([s], [note], {said[0]["key"]}) == []
    assert bills.doubtful([{**s, "next_payment": "2027-01-25"}], [note], set()) == [], "it says what the bill already says"


def test_no_verdict_at_all_is_said_once_a_month():
    st = money_store()
    box = Gmail({"a@contoh.my": [mail("do-not-reply-mytnb@tnb.com.my", "Your Payment Was Successful", TNB, auth="")]})
    money_feed.run(st, box, NOW)
    assert [x["key"] for x in state(st)["news"]] == ["blind:2027-01"]
    st.tables[money_feed.TABLE].clear()
    money_feed.run(st, box, NOW)
    assert len(state(st)["news"]) == 1


def test_one_tap_for_all_never_takes_a_doubtful_payment_with_the_real_ones():
    good = {"id": "1", "merchant": "X", "direction": "out", "category": "lain", "business_id": None, "amount": 5}
    good["needs_check"] = True
    odd = {**good, "id": "2", "notes": bills.UNPROVEN}
    assert [x["id"] for x in tm._alike(good, [good, odd])] == ["1"] and [x["id"] for x in tm._alike(odd, [good, odd])] == ["2"]


def test_the_clock_the_workflow_and_the_worker_name_the_same_event():
    sql = (ROOT / "supabase/115_money_feed.sql").read_text()
    assert "'money_due'" in sql and "types: [money_due]" in (ROOT / ".github/workflows/money.yml").read_text()


# ---- Telegram ------------------------------------------------------------------------------------------------------------
def chat_store(**kw):
    tables = {
        db.SUBSCRIPTIONS: [
            sub("11111111-0000-4000-8000-000000000001", "TNB", "Electricity", next_payment="2027-01-04"),
            {**MOBILE, "next_payment": "2027-01-28"},
        ],
        bills.PLANS: [],
        tm.TX: [],
        db.BUSINESSES: [{"id": "wsregulab", "name": "WS REGULAB", "sort": 1}, {"id": "valorith", "name": "VALORITH", "sort": 2}],
    }
    return bot_store(**{**tables, **kw})


def press(st, bot, data, rows=None, now=NOW):
    cq = {
        "id": "1",
        "data": data,
        "message": {"message_id": 50, "chat": {"id": CHAT}, "reply_markup": {"inline_keyboard": rows or []}},
    }
    return tb.handle_callback(st, bot, LINK, {"id": 1, "payload": {"callback_query": cq}}, now)


BILL = "11111111-0000-4000-8000-000000000001"


def test_the_morning_report_offers_paid_and_tomorrow_for_what_is_due_only():
    st = chat_store()
    rows = tm.report_buttons(st, NOW)
    assert [b["callback_data"] for r in rows for b in r] == [f"mb:p:{BILL}", f"mb:t:{BILL}"]
    assert all(len(b["callback_data"].encode()) <= 64 for r in rows for b in r)


def test_paid_moves_the_bill_once_and_undo_puts_it_back():
    st, bot = chat_store(), Bot()
    bill = st.tables[db.SUBSCRIPTIONS][0]
    keep = [{"text": "x", "callback_data": "tx:go"}]
    assert press(st, bot, f"mb:p:{BILL}", [[{"text": "p", "callback_data": f"mb:p:{BILL}"}], keep]) == "bill paid"
    assert (bill["last_paid"], bill["next_payment"]) == (TODAY, "2027-02-04")
    edits = [p for m, p in bot.calls if m == "editMessageReplyMarkup"]
    assert edits[0]["reply_markup"]["inline_keyboard"] == [keep], "the other buttons still work"
    assert press(st, bot, f"mb:p:{BILL}") == "bill already ticked" and bill["next_payment"] == "2027-02-04"
    assert press(st, bot, f"mb:u:{BILL}") == "bill undone" and bill["next_payment"] == "2027-01-04"
    assert press(st, bot, f"mb:u:{BILL}") == "undo refused"
    bill["next_payment"], bill["last_paid"] = "2027-02-04", "2027-01-05"
    assert press(st, bot, f"mb:p:{BILL}") == "bill already ticked", "yesterday's button after the mail ticked it"


def test_remind_me_tomorrow_comes_at_nine_once_and_its_paid_button_pays():
    st, bot = chat_store(), Bot()
    press(st, bot, f"mb:t:{BILL}")
    press(st, bot, f"mb:t:{BILL}")
    plan = st.tables[bills.PLANS]
    assert len(plan) == 1 and (plan[0]["start_date"], plan[0]["at_time"], plan[0]["remind"]) == ("2027-01-11", "09:00", True)
    plan[0].setdefault("id", "p9")
    at = datetime(2027, 1, 11, 1, 3, tzinfo=UTC)  # 09:03 MYT
    assert tm.ping(st, bot, LINK, at.replace(hour=0)) == 0, "not before its hour"
    assert (tm.ping(st, bot, LINK, at), tm.ping(st, bot, LINK, at)) == (1, 0)
    data = [b["callback_data"] for r in bot.sent()[-1]["reply_markup"]["inline_keyboard"] for b in r]
    assert data[0] == f"mb:p:{BILL}"
    press(st, bot, data[0], now=at)
    assert plan[0]["done_on"] == ["2027-01-11"]


class LLM:
    def __init__(self, **choice):
        self.choice = choice

    def chat_json(self, *_a, **_k):
        return self.choice


def typed(st, bot, text, now=NOW, **choice):
    r = {"id": 9, "payload": {"message": {"message_id": 7, "chat": {"id": CHAT}, "text": text}}}
    return tb.handle_message(st, bot, LINK, r, lambda: LLM(**choice), now)


def test_a_reminder_typed_in_words_is_a_task_with_its_hour():
    st, bot = chat_store(), Bot()
    note = typed(
        st,
        bot,
        "ingatkan bayar cukai jalan esok 3 petang",
        do="reminder",
        topic="bayar cukai jalan",
        date="2027-01-11",
        slot="15:00",
    )
    p = st.tables[bills.PLANS][0]
    assert note == "acted: reminder kept" and (p["title"], p["start_date"], p["at_time"], p["kind"]) == (
        "Bayar cukai jalan",
        "2027-01-11",
        "15:00",
        "task",
    )
    typed(st, bot, "ingatkan call klien 6 pagi", do="reminder", topic="call klien", slot="06:00")
    assert st.tables[bills.PLANS][1]["start_date"] == "2027-01-11", "06:00 has gone today, so it is tomorrow"
    assert typed(st, bot, "ingatkan semalam", do="reminder", topic="x", date="2027-01-09").endswith("reminder in the past")
    assert len(st.tables[bills.PLANS]) == 2


def test_dah_bayar_asks_which_when_the_name_is_not_enough():
    assert talk.might_act("dah bayar unifi mobile") and not talk.might_act("macam mana nak bayar fi NPRA?")
    st, bot = chat_store(), Bot()
    st.tables[db.SUBSCRIPTIONS].append({**HOME, "status": "active"})
    assert typed(st, bot, "dah bayar unifi", do="paid", topic="unifi").endswith("asked which bill")
    assert len(bot.sent()[-1]["reply_markup"]["inline_keyboard"]) == 2
    assert typed(st, bot, "dah bayar tnb", do="paid", topic="TNB").endswith("bill paid")


def test_a_repeating_reminder_rings_on_its_days_only():
    p = {"start_date": "2027-01-31", "repeat": "monthly", "done_on": []}
    assert tm._on(p, "2027-02-28") and not tm._on(p, "2027-02-27") and tm._on(p, "2027-03-31")
    assert tm._on({**p, "repeat": "weekly"}, "2027-02-07") and not tm._on({**p, "done_on": ["2027-02-28"]}, "2027-02-28")


def unchecked(i, merchant="Pembayar tidak dinamakan", day="2027-01-05", **kw):
    rid = f"aaaaaaaa-0000-4000-8000-00000000000{i}"
    return {**row(merchant, 20.0, day, needs_check=True), "id": rid, **kw}


def test_payments_are_checked_one_card_at_a_time():
    txs = [
        unchecked(1, day="2027-01-05"),
        unchecked(2, "Lalamove", "2027-01-04"),
        unchecked(3, day="2027-01-03"),
        unchecked(4, "Google", "2027-01-02", amount=0.0),
    ]
    st, bot = chat_store(**{tm.TX: txs}), Bot()
    txs = st.tables[tm.TX]
    assert press(st, bot, "tx:go") == "transactions shown"
    first = bot.sent()[-1]
    assert "4 lagi" in first["text"] and any("semua 2" in b["text"] for r in first["reply_markup"]["inline_keyboard"] for b in r)
    assert all(len(b["callback_data"].encode()) <= 64 for r in first["reply_markup"]["inline_keyboard"] for b in r)
    press(st, bot, f"tx:a:{txs[0]['id']}")
    assert [t["needs_check"] for t in txs] == [False, True, False, True]
    press(st, bot, f"tx:c:{txs[1]['id']}:klien")
    assert txs[1]["category"] == "klien" and txs[1]["needs_check"], "a category alone does not say whose it is"
    press(st, bot, f"tx:b:{txs[1]['id']}:wsregulab")
    assert (txs[1]["business_id"], txs[1]["needs_check"]) == ("wsregulab", False)
    last = bot.calls[-1][1]
    assert "halaman Transaksi" in last["text"], "an amount only in a PDF cannot be confirmed as zero"
    assert all("tx:k" not in b["callback_data"] for r in last["reply_markup"]["inline_keyboard"] for b in r)


def test_the_report_says_the_nights_news_once():
    news = {
        "news": [{"key": "k", "bm": "✅ Ditanda dibayar: TNB", "en": "✅ paid"}],
        "boxes": {"4": {"error": "x"}},
        "told": ["k"],
    }
    st = chat_store()
    st.tables[db.SETTINGS].append({"key": "transactions_state", "value": news})
    assert tm.report_lines(st, TODAY)[0].startswith("✅") and "peti e-mel" in tm.report_lines(st, TODAY)[0]
    assert state(st)["told"] == ["k"]
