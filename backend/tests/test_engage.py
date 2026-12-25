"""Posts to comment on before our own goes out (Wan, 25 Dec 2026): from the FAQ only, nothing sold, nothing ever posted."""

from __future__ import annotations

import inspect
from datetime import UTC, datetime, timedelta

import pytest
from test_telegram_bot import CHAT, Bot, store

from semasa import db, engage, leads

NOW = datetime(2026, 12, 25, 3, 10, tzinfo=UTC)  # 11:10 in Malaysia, a post is due at 11:45
FAQ = {
    "id": 1,
    "status": "ready",
    "needs_check": False,
    "instrument": "MPPHM 2020",
    "question_bm": "Siapa perlu lantik Eksekutif Halal untuk kilang makanan?",
    "answer_bm": "Kilang makanan sederhana dan besar perlu melantik Eksekutif Halal untuk menguruskan audit halal.",
}
ASKS = "Adakah kilang makanan perlu melantik Eksekutif Halal?"
SAID = "Kilang makanan sederhana dan besar memang perlu ada Eksekutif Halal untuk urus audit."


def post(i, body="Baru tahu kilang makanan kena ada eksekutif halal bila nak buat audit halal", hours=2, who=None):
    at = (NOW - timedelta(hours=hours)).isoformat()
    who = who or f"orang{i}"
    url = f"https://www.threads.com/@{who}/post/{i}"
    return {"platform": "threads", "url": url, "author": who, "body": body, "posted_at": at}


class LLM:
    def __init__(self, *comments, picks=(0, 1, 2, 3, 4), enough=True, faq=(1,)):
        self.comments, self.picks, self.enough, self.faq = list(comments), list(picks), enough, list(faq)
        self.asked, self.wrote = [], []

    def chat_json(self, system, user, **_):
        if "You choose public posts" in system:
            self.asked.append(user)
            return {"picks": [{"i": i, "question": ASKS, "words": "Eksekutif Halal, kilang"} for i in self.picks]}
        self.wrote.append(user)
        return {"enough": self.enough, "comment": self.comments.pop(0) if self.comments else SAID, "faq": self.faq}


def st(slot="11:45", **kw):
    mine = {"id": "p1", "stream": "regulab", "status": "scheduled", "date": "2026-12-25", "slot": slot, "channels": None}
    return store(**{db.POSTS: [{**mine, **kw.pop("post", {})}], "semasa_faqs": [FAQ], leads.TABLE: [], **kw})


def go(s, posts, llm=None, bot=None, now=NOW):
    bot = bot or Bot()
    return int(engage.run(s, llm or LLM(), bot, CHAT, posts, now).split()[0]), bot


def test_three_posts_come_in_one_message_with_a_comment_to_copy_each():
    s = st()
    n, bot = go(s, [post(i) for i in range(6)])
    assert n == 3 and len(bot.sent()) == 1
    m = bot.sent()[0]
    assert "keluar jam 11:45" in m["text"] and m["text"].count("✍️") == 3 and "FAQ: Siapa perlu lantik" in m["text"]
    rows = m["reply_markup"]["inline_keyboard"]
    assert [len(r) for r in rows] == [2, 2, 2]
    assert rows[0][0]["copy_text"]["text"] in m["text"] and rows[0][1]["url"].startswith("https://www.threads.com/@")
    kept = engage.load(s)
    assert len(kept["urls"]) == 3 and "orang0" not in str({k: v for k, v in kept.items() if k != "urls"})


def test_a_post_is_offered_once_and_a_card_comes_twice_a_day_three_hours_apart():
    s = st()
    posts = [post(i) for i in range(8)]
    go(s, posts)
    assert go(s, posts)[0] == 0, "the same half hour"
    s.tables[db.POSTS][0]["slot"] = "16:00"
    later = NOW + timedelta(hours=4)
    n, bot = go(s, posts, now=later)
    urls = engage.load(s)["urls"]
    assert n == 3 and len(set(urls)) == 6
    s.tables[db.POSTS][0]["slot"] = "20:00"
    assert go(s, [post(20)], now=later + timedelta(hours=4))[0] == 0, "two a day"


@pytest.mark.parametrize(
    "mine",
    [
        {"slot": "13:00"},  # not within the hour
        {"slot": "11:15"},  # too close to be worth it
        {"status": "draft"},  # not approved: it may never go out
        {"stream": "linkedin"},
        {"channels": ["instagram"]},
        {"date": "2026-12-26"},
    ],
)
def test_no_card_without_a_post_of_ours_due_on_threads(mine):
    llm = LLM()
    assert go(st(post=mine), [post(1)], llm)[0] == 0 and not llm.asked


def test_old_and_short_posts_never_reach_the_model():
    llm = LLM()
    rows = [post(1, hours=40), post(2, body="audit halal")]
    assert go(st(), rows, llm)[0] == 0 and not llm.asked
    llm = LLM()
    go(st(), [post(1, who="sama"), post(2, who="sama", hours=3)], llm)
    assert llm.asked[0].count("POST ") == 1, "one post a person"


@pytest.mark.parametrize(
    "bad",
    [
        "Kami boleh bantu, DM kami ya.",
        "Boleh rujuk www.kkmhalalconsultant.com untuk senarai penuh.",
        "Audit ambil masa 45 hari sahaja.",
        "Upah konsultan RM 500 sahaja.",
        "Dijamin lulus audit kalau ada eksekutif.",
        "a" * 260,
    ],
)
def test_a_comment_that_sells_promises_or_invents_a_figure_is_dropped_never_replaced(bad):
    n, bot = go(st(), [post(1)], LLM(bad, bad))
    assert n == 0 and not bot.sent()
    n, bot = go(st(), [post(1)], LLM(bad, SAID))
    assert n == 1 and bad not in bot.sent()[0]["text"]


def test_the_question_under_a_chatty_post_finds_the_entry_not_its_common_words():
    def entry(title, body):
        return {"title": title, "body": body, "instrument": ""}

    bank = [
        entry("Adakah penimbang di kilang perlu dicop metrologi?", "Ya, semua penimbang boleh dicop dan ada tarikh, dia sah."),
        entry("Bolehkah restoran memakai langsir merah?", "Boleh, ini tiada halangan, yang penting bersih dan ada jadual."),
        entry("Adakah permohonan SPHM bersifat wajib?", "Tidak, permohonan Sijil Pengesahan Halal Malaysia adalah sukarela."),
    ]
    chatty = "Tak ada halal jakim jadi dia tak sah lah, yang ini boleh ke tak, ada orang kena tegur"
    assert "SPHM" not in engage.lookup(bank, chatty)[0]["title"]
    got = engage.lookup(bank, "Adakah pensijilan halal wajib di Malaysia? SPHM permohonan sukarela")
    assert "SPHM" in got[0]["title"] and engage.lookup(bank, "zakat fitrah") == []
    llm = LLM()
    go(st(), [post(1, body=chatty)], llm)
    assert "Eksekutif Halal" in llm.wrote[0], "looked up by the question, not the post"


def test_no_comment_without_a_faq_entry_behind_it():
    assert go(st(), [post(1)], LLM(enough=False))[0] == 0
    assert go(st(), [post(1)], LLM(faq=()))[0] == 0
    assert go(st(), [post(1)], LLM(faq=(9,)))[0] == 0


def test_night_the_off_switch_and_no_model_send_nothing():
    assert go(st(), [post(1)], now=NOW + timedelta(hours=13))[0] == 0
    assert go(st(**{db.SETTINGS: [{"key": "engage", "value": {"enabled": False}}]}), [post(1)])[0] == 0
    assert engage.run(st(), None, Bot(), CHAT, [post(1)], NOW).startswith("0 ")


def test_the_module_cannot_write_to_a_platform():
    code = inspect.getsource(engage)
    assert not any(w in code for w in ("senders", "zernio", "requests", "httpx", "publisher"))


def test_a_prospect_waiting_on_a_card_is_not_offered_again_and_a_failure_never_stops_the_leads_run(monkeypatch):
    p = post(1)
    s = st(**{leads.TABLE: [{"id": 1, "url": p["url"], "status": "waiting"}]})
    assert leads.to_comment(s, LLM(), Bot(), CHAT, [p], NOW) == "0 to comment on (no posts or no model)"
    monkeypatch.setattr(engage, "run", lambda *_: 1 / 0)
    assert leads.to_comment(st(), LLM(), Bot(), CHAT, [p], NOW) == "0 to comment on (ZeroDivisionError)"
