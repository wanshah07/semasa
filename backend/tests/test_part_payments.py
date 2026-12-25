"""An invoice paid in part (Wan, 25 Dec 2026: "already paid half, another half after complete job"): only the balance is owed, and
one that waits for the job is never late and never chased. web/billing.test.mjs holds the page's half of the same rules."""

from __future__ import annotations

from datetime import date

from test_client_care import MON, ago, day, doc, go, st

from semasa import billing, client_care
from semasa import telegram_bot as tb

HALF = {"parts": [{"amount": 6000, "date": ""}], "on_completion": True}
TODAY = date(2026, 12, 25)


def inv(**kw):
    base = {"status": "sent", "total": 10000, "due_date": day(-44), "sent_at": ago(70), "payment": HALF}
    return {**doc(1, "invoice"), **base, **kw}


def test_only_the_balance_is_owed_and_a_job_not_done_is_never_chased():
    d = inv()
    assert billing.balance_of(d) == 4000 and billing.on_completion(d)
    assert billing.next_reminder(d, [-3, 1, 7, 14], TODAY) is None
    assert "not due" in billing.reminder_refused(d, {"meta": {"auto": True, "offset": 14}}, [1, 14], TODAY)
    plain = inv(payment={"parts": [{"amount": 6000, "date": "2026-10-12"}]})
    assert billing.next_reminder(plain, [1, 14], TODAY) == 14, "without the flag the due date still counts"
    _, html = billing.email_words(plain, "reminder", {}, "")
    assert "4,000.00" in html and "10,000.00" not in html, "a reminder never asks for a part already paid"


def test_the_payments_add_up_to_the_total_on_their_own_days():
    paid = inv(status="paid", paid_at="2027-02-01T04:00:00+00:00")
    assert billing.payments_of(paid) == [(6000.0, ""), (4000.0, "2027-02-01T04:00:00+00:00")] and billing.balance_of(paid) == 0
    assert billing.payments_of(inv(status="paid", payment={}, paid_at="x")) == [(10000.0, "x")]
    assert billing.payments_of(inv(payment={"parts": "junk"})) == [] and billing.balance_of(inv(payment={})) == 10000


def test_a_part_paid_paper_is_not_called_unsent():
    d = inv(status="issued", sent_at=None)
    assert client_care.stage(d, [d], {}, TODAY) == ""
    assert client_care.stage({**d, "payment": {}}, [d], {}, TODAY) == "unsent"


def test_monday_names_the_balance_that_waits_for_the_job():
    half = {"parts": [{"amount": 6000, "date": day(-2, MON)}], "on_completion": True}
    text = go(st(inv(payment=half)), MON)[1].sent()[0]["text"]
    assert "Masuk 7 hari lepas: RM6,000 (1)" in text and "belum dibayar: RM4,000 (1)\n" in text
    assert "Baki selepas kerja siap: RM4,000 (1)" in text and "lewat" not in text and "Dijangka masuk 30 hari: RM0 (0)" in text


def test_the_bil_command_shows_the_balance():
    said = tb.billing_text(st(inv()))
    assert "MYR 4,000.00 · baki selepas kerja siap" in said and "belum dibayar: MYR 4,000.00" in said
