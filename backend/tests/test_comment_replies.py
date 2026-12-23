"""Comments under our own Threads posts (Wan, 23 Dec 2026): read once, drafted from the post and the FAQ only, posted only on his
tap, never twice."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from test_telegram_bot import CHAT, WAN, Bot, store

from semasa import comment_replies as cr
from semasa import db, senders
from semasa import telegram_bot as tb

NOW = datetime(2026, 12, 24, 2, 0, tzinfo=UTC)          # 10:00 in Malaysia
ACC = "acc-threads"
CHANNELS = {"zernio": {"enabled": True, "accounts": {"threads": {"id": ACC, "key": "1"}},
                       "extra": {"valorith": {"id": "val", "key": "4", "platform": "threads"}}}}
POST_TEXT = "Had salicylic acid dalam produk bilas ialah 2.0% di bawah Annex III, entri 98."


def comment(i, text="Kalau toner macam mana?", who="aminah", hours=5, **kw):
    return {"id": f"{ACC}:p1:{i}", "message": text, "createdTime": (NOW - timedelta(hours=hours)).isoformat(),
            "from": {"username": who, **({"isOwner": True} if who == "ws.regulab" else {})}, "canReply": True, "replies": [],
            **kw}


class HTTP:
    """Zernio v2: the posts with comments, their comments, and a reply."""

    def __init__(self, comments, posts=None, reply=(201, {"id": "r1"}), listing=200):
        self.comments, self.reply, self.listing, self.calls = comments, reply, listing, []
        self.posts = posts or [{"id": "p1", "accountId": ACC, "content": POST_TEXT, "commentCount": len(comments),
                                "permalink": "https://www.threads.com/@ws.regulab/post/ABC"}]

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if method == "POST":
            code, body = self.reply
        elif url.endswith("/comments/posts"):
            code, body = self.listing, {"data": self.posts, "pagination": {"hasMore": False}}
            if code >= 400:
                body = {"error": {"code": "inbox_required", "message": "Inbox add-on required"}}
        else:
            code, body = 200, {"data": self.comments, "pagination": {"hasMore": False}}
        return SimpleNamespace(status_code=code, json=lambda: body)

    def posted(self):
        return [c for c in self.calls if c[0] == "POST"]


class Hub:
    def __init__(self, http):
        self.client = senders.Zernio("k", session=http)

    def _for(self, account):
        assert account == ACC                            # never another brand's account
        return self.client


class LLM:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def chat_json(self, system, user, **kw):
        self.asked.append(user)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


GOOD = {"kind": "question", "enough": True, "reply": "Had 2.0% itu untuk produk bilas ya, toner tidak termasuk dalam angka itu.",
        "faq": []}


def st(**kw):
    s = store(**{cr.TABLE: [], "semasa_faqs": [], db.POST_METRICS: [], **kw})
    rows = [r for r in s.tables.get(db.SETTINGS, []) if r["key"] != "channels"]
    s.tables[db.SETTINGS] = [*rows, {"key": "channels", "value": CHANNELS}]
    return s


def go(s, http, llm=None, bot=None, now=NOW):
    return cr.run(s, now, hub=Hub(http), llm=llm or LLM(GOOD), bot=bot or Bot(), link={"chat_id": CHAT})


def data(bot, which):
    return [b["callback_data"] for m in bot.sent() for row in (m.get("reply_markup") or {}).get("inline_keyboard", [])
            for b in row if b["callback_data"].startswith(which)]


def test_a_new_comment_becomes_a_card_with_a_draft_and_nothing_is_posted():
    s, http, bot = st(), HTTP([comment(1)]), Bot()
    said = go(s, http, bot=bot)
    assert "1 new, 1 drafted" in said and "1 card" in said and "aminah" not in said
    card = bot.sent()[0]["text"]
    assert "@aminah" in card and "Kalau toner macam mana?" in card and GOOD["reply"] in card and "Berdasarkan: post ini" in card
    assert not http.posted() and s.tables[cr.TABLE][0]["status"] == "waiting"
    assert http.calls[0][1].startswith(cr.V2)


def test_our_own_chain_old_hidden_and_answered_comments_are_left_alone():
    http = HTTP([comment(1, who="ws.regulab", replies=[comment(9, "Soalan bawah bahagian 2")]),
                 comment(2, **{"from": {"username": "WS.Regulab"}}),      # no isOwner: the post's address says it is us
                 comment(3, hours=24 * 5), comment(4, isHidden=True), comment(5, canReply=False), comment(6, "  "),
                 comment(7, replies=[comment(8, who="ws.regulab")])])
    s = st()
    go(s, http)
    assert [r["comment_id"] for r in s.tables[cr.TABLE]] == [f"{ACC}:p1:9"]


def test_a_comment_is_read_once_and_a_quiet_post_is_not_opened_again():
    s, http = st(), HTTP([comment(1)])
    go(s, http)
    assert "not due" in go(s, http, now=NOW + timedelta(minutes=30))
    n = len(http.calls)
    assert "0 opened, 0 new" in go(s, http, now=NOW + timedelta(hours=2)) and len(http.calls) == n + 1
    http.posts[0]["commentCount"] = 2                    # a deleted and a new one, say: the same comment is not stored twice
    assert "1 opened, 0 new" in go(s, http, now=NOW + timedelta(hours=4)) and len(s.tables[cr.TABLE]) == 1


@pytest.mark.parametrize("hour,off,ran", [(2, False, True), (18, False, False), (2, True, False)])
def test_it_runs_by_day_only_and_can_be_switched_off(hour, off, ran):
    s = st()
    if off:
        cr.save(s, enabled=False)
    assert ("not due" not in go(s, HTTP([]), now=NOW.replace(hour=hour))) is ran


@pytest.mark.parametrize("bad,why", [
    ("Boleh, had dia 5% untuk toner.", "5"),
    ("Boleh, semak di www.contoh.com ya.", "call to action"),
    ("Boleh DM kami ya.", "call to action"),
    ("Sila semak kualitas produk anda.", "kualitas"),
    ("a" * 301, "longer"),
    ("[SAHKAN: had toner]", "SAHKAN"),
])
def test_a_reply_with_what_nobody_wrote_is_refused(bad, why):
    assert why in cr.wrong(bad, POST_TEXT)
    llm = LLM({**GOOD, "reply": bad})
    got = cr.write(llm, {"body": "Kalau toner?"}, POST_TEXT, [])
    assert got["draft"] == "" and "ditolak" in got["problem"] and len(llm.asked) == 2


def test_the_second_try_may_pass_and_a_comma_figure_is_the_same_figure():
    got = cr.write(LLM({**GOOD, "reply": "Had 5%."}, GOOD), {"body": "Kalau toner?"}, POST_TEXT, [])
    assert got["draft"] == GOOD["reply"]
    assert cr.wrong("Had dia 2,0% sahaja, iaitu 2%.", POST_TEXT) == ""
    assert cr.numbers("RM1,000 dan 1.50") == {"1000", "1.5"}


def test_a_figure_only_the_commenter_wrote_is_not_confirmed():
    got = cr.write(LLM({**GOOD, "reply": "Ya, 5% boleh."}), {"body": "5% boleh kan?"}, POST_TEXT, [])
    assert got["draft"] == "" and "5" in got["problem"]


def test_a_question_without_a_sourced_answer_gets_no_draft_and_says_so():
    s, bot = st(), Bot()
    go(s, HTTP([comment(1, "Berapa lama notifikasi?")]), LLM({"kind": "question", "enough": False, "reply": ""}), bot)
    assert "Tiada draf" in bot.sent()[0]["text"] and data(bot, "cr:ed") and not data(bot, "cr:ok")


def test_the_faq_is_offered_on_the_subject_only_and_named_on_the_card():
    bank = [{"title": "Berapa lama notifikasi kosmetik sah?", "body": "Notifikasi kosmetik sah selama 2 tahun.",
             "instrument": "NPRA"}]
    llm = LLM({"kind": "question", "enough": True, "reply": "Notifikasi sah selama 2 tahun ya.", "faq": [1]})
    got = cr.write(llm, {"body": "Notifikasi kosmetik sah berapa lama?"}, POST_TEXT, bank)
    assert "FAQ: Berapa lama" in got["based_on"] and got["draft"]
    cr.write(llm, {"body": "Terima kasih!"}, POST_TEXT, bank)
    assert "[1]" in llm.asked[0] and "(none on this)" in llm.asked[-1]


def test_spam_is_closed_quietly_and_no_model_is_tried_again_later():
    s, bot = st(), Bot()
    go(s, HTTP([comment(1, "Join group forex")]), LLM({"kind": "spam", "reply": ""}), bot)
    assert s.tables[cr.TABLE][0]["status"] == "skipped" and not bot.sent()
    s, bot, http = st(), Bot(), HTTP([comment(1)])
    for i in range(3):
        go(s, http, LLM(None), bot, NOW + timedelta(hours=2 * i))
        assert (s.tables[cr.TABLE][0]["status"] == "waiting") is (i == 2)
    assert "tiada model AI" in bot.sent()[0]["text"]


def tapped(s, http, bot, what, i=None, no=1):
    r = s.tables[cr.TABLE][0]
    rest = f"{what}:{i or r['id']}" + (f":{no}" if what == "ok" else "")
    return cr.tap(s, bot, CHAT, 5, rest, NOW, hub=Hub(http), llm=LLM({**GOOD, "reply": "Toner lain ya, angka itu untuk bilas."}))


def test_send_posts_exactly_the_card_once():
    s, http, bot = st(), HTTP([comment(1)]), Bot()
    go(s, http, bot=bot)
    assert tapped(s, http, bot, "ok") == "comment answered"
    (_, url, kw), = http.posted()
    assert url == f"{cr.V2}/comments/acc-threads%3Ap1%3A1/replies" and kw["json"] == {"text": GOOD["reply"]}
    assert kw["headers"]["Idempotency-Key"] and kw["headers"]["Authorization"] == "Bearer k"
    row = s.tables[cr.TABLE][0]
    assert row["status"] == "sent" and row["reply_id"] == "r1"
    assert tapped(s, http, bot, "ok") == "comment closed" and len(http.posted()) == 1


def test_a_failed_send_waits_and_the_second_tap_carries_the_same_key():
    s, http, bot = st(), HTTP([comment(1)], reply=(503, {})), Bot()
    go(s, http, bot=bot)
    assert tapped(s, http, bot, "ok") == "comment not sent" and s.tables[cr.TABLE][0]["status"] == "waiting"
    http.reply = (201, {"data": {"id": "r2"}})
    assert tapped(s, http, bot, "ok") == "comment answered" and s.tables[cr.TABLE][0]["reply_id"] == "r2"
    keys = [c[2]["headers"]["Idempotency-Key"] for c in http.posted()]
    assert len(keys) == 2 and keys[0] == keys[1]


def test_an_old_card_cannot_send_the_new_words():
    s, http, bot = st(), HTTP([comment(1)]), Bot()
    go(s, http, bot=bot)
    assert tapped(s, http, bot, "re") == "comment rewritten" and s.tables[cr.TABLE][0]["draft_no"] == 2
    assert tapped(s, http, bot, "ok", no=1) == "comment draft changed" and not http.posted()
    assert tapped(s, http, bot, "ok", no=2) == "comment answered"


def test_leaving_it_sends_nothing():
    s, http, bot = st(), HTTP([comment(1)]), Bot()
    go(s, http, bot=bot)
    assert tapped(s, http, bot, "no") == "comment left" and not http.posted()
    assert s.tables[cr.TABLE][0]["status"] == "skipped"


def test_wans_own_words_through_the_bot_are_shown_before_they_can_be_sent():
    s, http, bot = st(), HTTP([comment(1)]), Bot()
    go(s, http, bot=bot)
    i = s.tables[cr.TABLE][0]["id"]
    q = {"id": "q", "from": {"id": WAN}, "message": {"message_id": 7, "chat": {"id": CHAT}}, "data": f"cr:ed:{i}"}
    link = tb.link_of(s)
    assert tb.handle_callback(s, bot, link, {"payload": {"callback_query": q}, "id": 1}, NOW) == "comment edit asked"
    msg = {"message_id": 8, "chat": {"id": CHAT}, "from": {"id": WAN}, "text": "Tak, toner had lain. Saya semak dulu ya."}
    said = tb.handle_message(s, bot, link, {"payload": {"message": msg}, "id": 2}, lambda: None, NOW)
    row = s.tables[cr.TABLE][0]
    assert said == "comment edited" and row["draft"] == msg["text"] and row["draft_no"] == 2 and row["status"] == "waiting"
    assert not http.posted() and data(bot, "cr:ok")[-1] == f"cr:ok:{i}:2"
    assert cr.typed(s, bot, CHAT, 9, i, "x" * 501) == "comment too long"


def test_a_plan_without_inbox_is_said_once():
    s, http, bot = st(), HTTP([], listing=403), Bot()
    assert "inbox_required" in go(s, http, bot=bot)
    go(s, http, bot=bot, now=NOW + timedelta(hours=2))
    assert len(bot.sent()) == 1 and "belum ada Inbox" in bot.sent()[0]["text"]


def test_leads_come_first_and_the_rest_wait_for_komen():
    s, bot = st(), Bot()
    s.tables[cr.TABLE] = [{"id": i, "comment_id": str(i), "body": "b", "author": f"u{i}", "status": "waiting", "draft": "d",
                           "draft_no": 1, "kind": "lead" if i == 7 else "praise", "told_at": None,
                           "created_at": NOW.isoformat()} for i in range(1, 8)]
    assert cr.tell(s, bot, CHAT, NOW) == 5 and "@u7" in bot.sent()[0]["text"]
    assert cr.tell(s, bot, CHAT, NOW) == 2
    assert cr.tell(s, bot, CHAT, NOW, again=True) == 5 and "2 lagi" in bot.sent()[-1]["text"]


def test_a_week_old_card_closes_and_a_send_cut_off_waits_again():
    s = st()
    s.tables[cr.TABLE] = [{"id": 1, "status": "waiting", "created_at": (NOW - timedelta(days=8)).isoformat()},
                          {"id": 2, "status": "sending", "created_at": NOW.isoformat()}]
    cr.tidy(s, NOW)
    assert [r["status"] for r in s.tables[cr.TABLE]] == ["skipped", "waiting"]


def test_dry_writes_and_sends_nothing():
    s, bot = st(), Bot()
    before = len(s.tables[db.SETTINGS])
    said = cr.run(s, NOW, dry=True, hub=Hub(HTTP([comment(1)])), bot=bot)
    assert "1 new (dry" in said and not s.tables[cr.TABLE] and not bot.sent() and len(s.tables[db.SETTINGS]) == before
