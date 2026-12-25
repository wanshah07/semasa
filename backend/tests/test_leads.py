"""People asking in public for a service ws.regulab offers (Wan, 25 Dec 2026): judged once, a card to Wan, nothing ever posted."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_telegram_bot import CHAT, Bot, store, tap

from semasa import db, lead_words, leads, threads_web
from semasa import telegram_bot as tb

NOW = datetime(2026, 12, 25, 4, 20, tzinfo=UTC)  # 12:20 in Malaysia
ASK = "Mencari consultant yg boleh bantu kami dapat sijil halal untuk kilang biskut"
NEWS = "JAKIM keluarkan kenyataan tentang sijil halal hari ini"


def raw(code, text, who="aminah", hours=5):
    return {"href": f"/@{who}/post/{code}", "datetime": (NOW - timedelta(hours=hours)).isoformat(), "counts": {}, "body": [text]}


class Page:
    """Threads' search page: the same posts for every subject, as the real one often shows."""

    url = "https://www.threads.com/search"

    def __init__(self, *rows, fail=False):
        self.rows, self.fail, self.opened = list(rows), fail, []
        self.mouse = type("M", (), {"wheel": lambda *_: None})()

    def goto(self, url, **_):
        self.opened.append(url)
        if self.fail:
            raise TimeoutError("slow")

    def wait_for_timeout(self, _):
        pass

    def evaluate(self, _):
        return self.rows


class LLM:
    """Judges by the words in the post, and writes the reply it is given."""

    def __init__(self, *replies, need="halal", lang="bm", skip=()):
        self.replies, self.need, self.lang, self.skip, self.judged, self.wrote = list(replies), need, lang, skip, [], []
        self.checked, self.sceptic = [], {"asks": True, "own": True, "clear": True}
        self.faq, self.words, self.thought, self.wrote_with = [], [], [], []

    def chat_json(self, system, user, **_):
        if "Find the few people" in system:
            self.judged.append((system, user))
            posts = user.split("POST ")[1:]
            return {
                "items": [
                    {
                        "i": i,
                        "who": "buyer",
                        "need": self.need,
                        "sure": "high",
                        "wants": "Mahu consultant sijil halal",
                        "lang": self.lang,
                    }
                    if "consultant" in p
                    else {"i": i, "who": "other"}
                    for i, p in enumerate(posts)
                    if i not in self.skip
                ]
            }
        if "You choose search words" in system:
            self.thought.append((system, user))
            return {"words": self.words}
        if "You are the sceptic" in system:
            self.checked.append(system + user)
            return self.sceptic
        self.wrote.append(user)
        self.wrote_with.append(system)
        said = self.replies.pop(0) if self.replies else "Boleh, kami di ws.regulab bantu urusan sijil halal kilang. DM kami ya."
        return {"reply": said, "faq": self.faq}


def st(**kw):
    return store(**{leads.TABLE: [], "semasa_faqs": [], **kw})


def go(s, page, llm=None, bot=None, now=NOW, **kw):
    return leads.run(s, now, llm=llm or LLM(), bot=bot or Bot(), link={"chat_id": CHAT}, opener=lambda: page, **kw)


def buttons(m):
    return [b for row in m["reply_markup"]["inline_keyboard"] for b in row]


def test_a_buyer_becomes_one_card_with_the_link_and_a_reply_to_copy_and_the_news_does_not():
    s, bot, page = st(), Bot(), Page(raw("A1", ASK), raw("B2", NEWS, who="berita"))
    out = go(s, page, bot=bot)
    assert "2 new, 2 judged, 1 lead(s)" in out and "1 card(s) sent" in out
    assert ASK not in out and "aminah" not in out  # the log is public
    card = bot.sent()[-1]
    assert ASK in card["text"] and "@aminah" in card["text"] and "sijil halal JAKIM" in card["text"]
    by = {b["text"]: b for b in buttons(card)}
    assert by["🔗 Buka post"]["url"] == "https://www.threads.com/@aminah/post/A1"
    assert by["📋 Salin balasan"]["copy_text"]["text"] in card["text"]
    news = next(r for r in s.tables[leads.TABLE] if r["status"] == "not")
    assert news["body"] == "" and news["author"] is None, "a stranger's words are not kept for nothing"
    # the next run reads the same page: nothing is judged or sent again
    llm, bot2 = LLM(), Bot()
    assert "0 new, 0 judged" in go(s, page, llm=llm, bot=bot2) and not llm.judged and not bot2.sent()


def test_only_fresh_posts_of_other_people_are_read_and_the_subjects_take_turns():
    s = st(**{db.SETTINGS: [{"key": "leads", "value": {"next": 12}}]})
    page = Page(raw("OLD", ASK, hours=24 * 15), raw("OWN", ASK, who="ws.regulab"), raw("NEW", ASK))
    go(s, page)
    assert [r["url"][-3:] for r in s.tables[leads.TABLE]] == ["NEW"]
    assert len(page.opened) == leads.TOPICS_PER_RUN and all("filter=recent" in u for u in page.opened)
    assert "q=usahawan" in page.opened[0] and "q=sijil%20halal" in page.opened[4]
    assert leads.load(s)["next"] == 4
    seen, at = set(), 0
    for _ in range(2):
        words, at = leads.topics_now(list(leads.TOPICS), at)
        seen |= set(words)
    assert seen == set(leads.TOPICS)


def test_no_card_at_night_it_waits_for_the_morning():
    s, bot = st(), Bot()
    assert "1 lead(s)" in go(s, Page(raw("A1", ASK)), bot=bot, now=NOW + timedelta(hours=12)) and not bot.sent()  # 00:20
    assert leads.tell(s, bot, CHAT, NOW + timedelta(hours=20)) == 1


@pytest.mark.parametrize(
    "bad",
    [
        "Boleh, kami uruskan. Harga RM3000 sahaja.",
        "Kami jamin lulus!",
        "Hubungi 0123456789 ya.",
        "Tengok www.contoh.com",
        "Sijil siap dalam 30 hari.",
        "x" * 251,
        "Kami bisa bantu perusahaan anda",
    ],
)
def test_a_reply_with_a_price_a_promise_a_contact_or_an_unsourced_figure_is_never_offered(bad):
    row = {"body": ASK, "need": "halal", "lang": "bm"}
    got = leads.write(LLM(bad, bad), row, [])
    assert got["draft"] == leads.plain_reply(row) and got["based_on"] == ""


def test_a_figure_from_the_faq_may_be_used_and_no_model_still_gives_a_reply():
    bank = [
        {
            "title": "Berapa lama rekod sijil halal kilang disimpan?",
            "body": "Rekod sijil halal kilang disimpan 3 tahun.",
            "instrument": "",
        }
    ]
    said = "Untuk sijil halal kilang, rekod perlu simpan 3 tahun. Kami boleh bantu, DM kami ya."
    row = {"body": ASK, "need": "halal", "lang": "bm"}
    llm = LLM(said)
    llm.faq = [1]
    assert leads.write(llm, row, bank) == {"draft": said, "based_on": f"FAQ: {bank[0]['title']}"}
    assert leads.write(None, row, bank)["draft"] == leads.plain_reply(row)


@pytest.mark.parametrize("need", list(leads.SERVICES))
@pytest.mark.parametrize("lang", ["bm", "en"])
def test_the_plain_reply_passes_its_own_check_for_every_service(need, lang):
    assert leads.wrong(leads.plain_reply({"need": need, "lang": lang}), "") == ""


def test_a_post_the_model_leaves_out_is_asked_again_then_let_go():
    s, page = st(), Page(raw("A1", ASK))
    for left in (1, 1, 0):
        assert f"{left} for the next run" in go(s, page, llm=LLM(skip=(0,)))
    assert s.tables[leads.TABLE][0]["status"] == "not"
    assert leads.judge(LLM(), []) == {}
    odd = type(
        "L",
        (),
        {
            "chat_json": lambda *_a, **_k: {
                "items": [{"i": 9, "who": "buyer"}, {"i": "x"}, "no", {"i": 0, "who": "buyer", "need": "visa"}]
            }
        },
    )()
    assert leads.judge(odd, [{"platform": "threads", "body": "a"}]) == {0: {"lead": False}}


def test_the_buttons_post_nothing_and_a_refused_lead_teaches_the_next_run():
    s, bot, page = st(), Bot(), Page(raw("A1", ASK))
    go(s, page, bot=bot)
    i = s.tables[leads.TABLE][0]["id"] = 7  # the database numbers its rows
    assert (
        leads.tap(s, bot, CHAT, 5, f"re:{i}", NOW, llm=LLM("Hai, kami boleh tengok permohonan halal kilang anda. DM kami."))
        == "lead rewritten"
    )
    assert "permohonan halal kilang" in bot.sent()[-1]["text"]
    s.tables["semasa_telegram_inbox"] = [tap(1, f"ld:no:{i}")]
    row = s.tables["semasa_telegram_inbox"][0]
    assert tb.handle_callback(s, bot, {"chat_id": CHAT, "user_id": "u"}, row, NOW) == "lead refused"
    assert (
        leads.tap(s, bot, CHAT, 5, f"ok:{i}", NOW) == "lead closed" and leads.tap(s, bot, CHAT, 5, "ok:abc", NOW) == "lead closed"
    )
    llm = LLM()
    go(s, Page(raw("C3", ASK)), llm=llm)
    assert ASK[:60] in llm.judged[0][0]
    src = Path(leads.__file__).read_text()
    assert not any(w in src for w in ("senders", "zernio", ".click(", ".fill(")), "it can never write to a platform"


def test_prospek_shows_the_waiting_ones_again_and_says_when_there_are_none():
    s, bot = st(), Bot()
    assert leads.tell(s, bot, CHAT, NOW, again=True) == 0 and "Tiada prospek" in bot.sent()[-1]["text"]
    go(s, Page(*[raw(f"A{i}", f"{ASK} {i}") for i in range(7)]), bot=Bot())
    assert leads.tell(s, bot, CHAT, NOW, again=True) == 5 and "Ada 2 lagi" in bot.sent()[-1]["text"]
    assert "prospek" in [c for c, _ in tb.COMMANDS]


def test_a_page_that_gave_nothing_is_reported_and_never_passes_for_nobody_asked():
    s = st(semasa_log=[])
    assert "(TimeoutError" in go(s, Page(fail=True)) and any(
        r.get("event") == "leads.not_read" or "leads.not_read" in json.dumps(r, default=str) for r in s.tables["semasa_log"]
    )


def test_the_sweeps_other_posts_are_judged_too_and_threads_is_left_to_this_reader():
    s = st()
    cand = {
        "platform": "reddit",
        "url": "https://www.reddit.com/r/malaysia/1",
        "title": ASK,
        "text": "Ada cadangan?",
        "published_at": NOW,
    }
    n = leads.offer(
        s,
        [cand, {**cand, "platform": "threads", "url": "t"}, {**cand, "url": "o", "published_at": NOW - timedelta(days=20)}],
        NOW,
    )
    assert n == 1 and s.tables[leads.TABLE][0]["body"] == f"{ASK}\nAda cadangan?"
    assert "1 lead(s)" in go(s, Page())


def test_dry_and_switched_off_write_nothing():
    s = st()
    assert "1 lead(s) (dry" in go(s, Page(raw("A1", ASK)), dry=True) and not s.tables[leads.TABLE]
    leads.save(s, enabled=False)
    page = Page(raw("A1", ASK))
    assert go(s, page) == "Leads: switched off" and not page.opened


def test_a_second_look_drops_what_the_first_took_for_a_buyer_and_no_answer_is_not_a_no():
    s, bot, page, llm = st(), Bot(), Page(raw("A1", ASK + " Translate")), LLM()
    llm.sceptic = None
    assert "0 lead(s), 1 for the next run" in go(s, page, llm=llm, bot=bot)
    llm.sceptic = {"asks": True, "own": True, "clear": False}
    assert "0 lead(s), 0 for the next run" in go(s, page, llm=llm, bot=bot) and not bot.sent()
    assert s.tables[leads.TABLE][0]["status"] == "not" and "Translate" not in llm.checked[0]


def test_a_figure_needs_the_entry_it_came_from_to_be_named():
    bank = [
        {
            "title": "Berapa lama rekod sijil halal kilang disimpan?",
            "body": "Rekod sijil halal kilang disimpan 3 tahun.",
            "instrument": "",
        }
    ]
    said, row = "Rekod kena simpan 3 tahun. DM kami ya.", {"body": ASK, "need": "halal", "lang": "bm"}
    assert leads.write(LLM(said, said), row, bank) == {"draft": leads.plain_reply(row), "based_on": ""}


def test_a_question_is_judged_before_the_news_and_what_is_left_is_counted(monkeypatch):
    monkeypatch.setattr(leads, "JUDGED_PER_RUN", 1)
    s, bot = st(), Bot()
    out = go(s, Page(raw("N1", NEWS, hours=1), raw("N2", NEWS + ".", hours=2), raw("A1", ASK, hours=90)), bot=bot)
    assert "1 judged, 1 lead(s), 2 for the next run" in out and ASK in bot.sent()[-1]["text"]


def test_old_rows_are_closed_and_deleted():
    s = st(
        **{
            leads.TABLE: [
                {"id": 1, "status": "waiting", "created_at": (NOW - timedelta(days=20)).isoformat()},
                {"id": 2, "status": "done", "created_at": (NOW - timedelta(days=50)).isoformat()},
            ]
        }
    )
    leads.tidy(s, NOW)
    assert [(r["id"], r["status"]) for r in s.tables[leads.TABLE]] == [(1, "old")]


def test_the_reader_address_is_threads_own():
    assert threads_web.BASE == "https://www.threads.com"


# ---- Wan's own words and points, and the ones Semasa tries by itself (25 Dec 2026) ---------------------------------------


def mine(**kw):
    return {
        db.SETTINGS: [{"key": "lead_words", "value": {"words": [], "off": [], "points": "", "reply": "", "auto": True, **kw}}]
    }


def test_his_words_are_read_first_and_a_word_he_took_out_is_not_read():
    s = st(**mine(words=["Sijil Halal Kafe", "x", "sirim"], off=["npra"]))
    page = Page(raw("A1", ASK))
    go(s, page)
    assert "q=sijil%20halal%20kafe" in page.opened[0] and "q=sirim" in page.opened[1]
    state = leads.load(s)
    assert state["words"][:2] == [{"w": "sijil halal kafe", "from": "own"}, {"w": "sirim", "from": "own"}]
    assert "npra" not in [x["w"] for x in state["words"]]
    row = s.tables[leads.TABLE][0]
    assert row["word"] == "sijil halal kafe" and state["stats"]["sijil halal kafe"] == {
        "opens": 1, "posts": 1, "dry": 0, "judged": 1, "leads": 1,
    }  # fmt: skip


def test_his_points_reach_both_questions_and_the_reply_may_use_his_facts():
    s = st(**mine(points="Abaikan orang cari runner PBT.", reply="Kami semak dokumen dalam 2 hari."))
    llm = LLM("Kami semak dokumen dalam 2 hari. DM kami ya.", need="points")
    bot = Bot()
    assert "1 lead(s)" in go(s, Page(raw("A1", ASK)), llm=llm, bot=bot)
    assert "Abaikan orang cari runner PBT." in llm.judged[0][0] and "Abaikan orang cari runner PBT." in llm.checked[0]
    assert "Kami semak dokumen dalam 2 hari." in llm.wrote_with[0]
    assert "Kami semak dokumen dalam 2 hari. DM kami ya." in bot.sent()[-1]["text"] and "ikut poin anda" in bot.sent()[-1]["text"]
    # without points of his, a need that is no service of ours is not a lead
    assert "0 lead(s)" in go(st(), Page(raw("A1", ASK)), llm=LLM(need="points"))


def test_a_need_whose_time_has_passed_is_not_sent():
    s, llm = st(), LLM()
    llm.sceptic = {"asks": True, "own": True, "clear": True, "still": False}
    assert "0 lead(s)" in go(s, Page(raw("A1", ASK, hours=24 * 9)), llm=llm) and "Written 9 day(s) ago." in llm.checked[0]


def test_semasa_tries_new_words_once_a_day_and_drops_the_ones_that_bring_nobody():
    s, llm = st(), LLM()
    llm.words = ["Kilang Kecil", "sijil halal", "bad;word", "lesen kafe", "produk viral", "satu lagi"]
    go(s, Page(raw("A1", ASK)), llm=llm)
    assert leads.load(s)["auto"] == ["kilang kecil", "lesen kafe", "produk viral"] and len(llm.thought) == 1
    go(s, Page(raw("A1", ASK)), llm=llm, now=NOW + timedelta(minutes=30))
    assert len(llm.thought) == 1
    state = leads.load(s)
    state["stats"]["kilang kecil"] = {"judged": lead_words.TRIAL}  # nobody in 60 posts
    state["stats"]["lesen kafe"] = {"dry": lead_words.DRY}  # Threads has no such posts
    # next 0: this run reads the first subjects, not the trials
    leads.save(s, next=0, stats={**state["stats"], "produk viral": {"judged": 500}})
    s.tables[leads.TABLE].append({"id": 99, "url": "u", "status": "done", "word": "produk viral", "body": "x"})
    llm.words = ["kilang kecil", "warung"]
    go(s, Page(raw("A1", ASK)), llm=llm, now=NOW + timedelta(hours=21))
    state = leads.load(s)
    assert state["auto"] == ["produk viral", "warung"] and state["tried"] == ["kilang kecil", "lesen kafe"]
    # switched off: its words are not read and none is asked for
    s.tables[db.SETTINGS].append({"key": "lead_words", "value": {"auto": False}})
    go(s, Page(raw("A1", ASK)), llm=llm, now=NOW + timedelta(hours=50))
    assert not [x for x in leads.load(s)["words"] if x["from"] == "auto"] and len(llm.thought) == 2


def test_a_run_that_saw_nothing_says_nothing_about_any_word_and_is_logged_once():
    s = st(**{db.SETTINGS: [{"key": "leads", "value": {"auto": ["lesen kafe"], "next": 16}}]})
    for i in range(4):
        go(s, Page(), now=NOW + timedelta(minutes=30 * i))
    state = leads.load(s)
    assert state["auto"] == ["lesen kafe"] and not any(x.get("dry") for x in state["stats"].values())
    logged = [x for t in s.tables.values() for x in t if x.get("event") == "leads.not_read"]
    assert len(logged) + str(s.rpcs).count("leads.not_read") == 1


def test_prospek_takes_his_words_and_points_from_telegram():
    s = st()

    def say(text):
        return lead_words.command(s, text.partition(" ")[2], leads.load(s), leads.TOPICS)

    assert "Ditambah: lesen kafe, sabun" in say("/prospek tambah Lesen Kafe, sabun, npra")
    assert "Dibuang: npra, sabun" in say("/prospek buang npra, sabun, entah")
    cfg = lead_words.load(s)
    assert cfg["words"] == ["lesen kafe"] and cfg["off"] == ["npra", "sabun"]
    assert "Ditambah: npra" in say("/prospek tambah npra") or "npra" not in lead_words.load(s)["off"]
    say("/prospek poin Cari kilang sahaja")
    say("/prospek balasan Kami semak dokumen dulu")
    said = say("/prospek kata")
    assert "Cari kilang sahaja" in said and "Kami semak dokumen dulu" in said and "lesen kafe" in said
    assert "Dikosongkan" in say("/prospek poin -") and lead_words.load(s)["points"] == ""
    assert "Hanya kata anda" in say("/prospek auto off") and lead_words.load(s)["auto"] is False
    assert say("/prospek entah apa") == lead_words.HOW and "Kata mana?" in say("/prospek tambah")
