"""Two-way Telegram (Wan, 23 Dec 2026): a plain message does what it asks, through the functions the buttons use, and never
approves, rejects or posts."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_telegram_bot import CHAT, LINK, PIC, Bot, inbox, msg, post, store, tap

from semasa import db
from semasa import telegram_bot as tb
from semasa import telegram_talk as talk
from semasa import telegram_tools as tt

NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)  # 20:00 MYT, a Saturday
P1, P2 = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
OTHER = {
    "bm": {
        "facebook": "Label krim wajib ada senarai ramuan.",
        "instagram": "Label krim wajib ada senarai ramuan.",
        "threads": "Label krim wajib ada senarai ramuan.",
    }
}


class LLM:
    """The router's model: gives the choice it was told to, and keeps what it was asked."""

    def __init__(self, **choice):
        self.choice, self.asked = choice, []

    def chat_json(self, system, user, **kw):
        self.asked.append(user)
        return self.choice

    def chat_text(self, system, user, **kw):
        self.asked.append(user)
        return "jawapan"


def drafts(**kw):
    return [
        post(P1),
        post(P2, hook="Label krim pemutih", text=OTHER, date="2026-11-10", slot="13:00", media_ids=[], decisions=[], **kw),
    ]


def say(text, choice, st=None, reply_to=None, now=NOW):
    st = st or store(**{db.POSTS: drafts()})
    row = msg(1, text)
    if reply_to:
        row["payload"]["message"]["reply_to_message"] = {"message_id": reply_to}
    st.tables[tb.INBOX] = [row]
    bot, llm = Bot(), LLM(**choice)
    tb.run(st, bot, now, llm_factory=lambda _s: llm, webhook=False, push=False)
    return st, bot, llm, inbox(st)[1]["note"]


def by(st, pid):
    return next(p for p in st.tables[db.POSTS] if p["id"] == pid)


def test_a_change_asked_in_words_goes_to_the_rewriter_and_nothing_else_moves():
    st, bot, llm, note = say(
        "tukar hook draf label krim jadi soalan", {"do": "revise", "posts": ["bbbbbbbb"], "note": "tukar hook jadi soalan"}
    )
    assert by(st, P2)["revise_state"] == "new" and by(st, P2)["revise_note"] == "tukar hook jadi soalan"
    assert by(st, P2)["status"] == "draft" and "revise_state" not in by(st, P1)
    assert note.startswith("acted: revise: 1/1") and "Label krim pemutih" in bot.sent()[-1]["text"]
    assert "Label krim pemutih" in llm.asked[0] and st.rpcs == []


def test_a_reply_to_a_card_means_that_draft():
    st = store(**{db.POSTS: drafts(), tb.SENT: [{"post_id": P2, "message_id": 777, "version": "v"}]})
    st, _bot, llm, _note = say("pendekkan sikit", {"do": "revise", "posts": [], "note": "pendekkan sikit"}, st, reply_to=777)
    assert by(st, P2)["revise_state"] == "new" and "REPLYING TO: bbbbbbbb" in llm.asked[0]


@pytest.mark.parametrize("word", ["approve", "reject"])
def test_approving_in_words_only_brings_the_card_with_its_button(word):
    st, bot, _llm, _note = say("luluskan yang label krim", {"do": word, "posts": ["bbbbbbbb"]})
    assert st.rpcs == [] and all(p["status"] == "draft" for p in st.tables[db.POSTS]), "the gate is Wan's own tap"
    card = bot.sent()[-1]
    assert "Label krim" in card["text"] and "Tekan" in card["text"]


def test_no_draft_named_asks_with_buttons_and_the_tap_finishes_it():
    st, bot, _llm, note = say("ubah kapsyen, buat lebih pendek", {"do": "revise", "posts": [], "note": "lebih pendek"})
    assert "asked which" in note
    keys = [b[0]["callback_data"] for b in bot.sent()[-1]["reply_markup"]["inline_keyboard"]]
    assert keys == [f"tk:{P1}", f"tk:{P2}"]
    st.tables[tb.INBOX] = [tap(2, f"tk:{P2}")]
    tb.run(st, bot, NOW, webhook=False, push=False)
    assert by(st, P2)["revise_note"] == "lebih pendek" and "revise_state" not in by(st, P1)
    st.tables[tb.INBOX] = [tap(3, f"tk:{P1}")]  # the same question tapped again does nothing
    tb.run(st, bot, NOW, webhook=False, push=False)
    assert "revise_state" not in by(st, P1)


def test_many_drafts_are_changed_only_after_a_yes():
    many = [
        post(f"{i}{i}{i}{i}{i}{i}{i}{i}-0000-4000-8000-00000000000{i}", hook=f"Draf {i}", date=f"2026-11-1{i}")
        for i in range(1, 6)
    ]
    st, bot, _l, note = say(
        "pendekkan semua draf", {"do": "revise", "posts": ["all"], "note": "pendekkan"}, store(**{db.POSTS: many})
    )
    assert "asked to confirm 5" in note and not any(p.get("revise_state") for p in st.tables[db.POSTS])
    st.tables[tb.INBOX] = [tap(2, "tk:go")]
    tb.run(st, bot, NOW, webhook=False, push=False)
    assert all(p["revise_state"] == "new" for p in st.tables[db.POSTS])


def test_no_means_no():
    st, bot, _l, _n = say("ubah kapsyen", {"do": "revise", "posts": [], "note": "x"})
    st.tables[tb.INBOX] = [tap(2, "tk:no")]
    tb.run(st, bot, NOW, webhook=False, push=False)
    assert not any(p.get("revise_state") for p in st.tables[db.POSTS]) and tt.chat_state(st)["act"] is None


@pytest.mark.parametrize("status", ["approved", "scheduled"])
@pytest.mark.parametrize("do", ["revise", "move", "fix", "redraw"])
def test_an_approved_post_is_never_changed_from_a_message(status, do):
    st = store(**{db.POSTS: [post(P1, status=status)]})
    before = dict(by(st, P1))
    _st, bot, _l, note = say("tukar yang ni", {"do": do, "posts": ["aaaaaaaa"], "note": "x", "date": "2026-11-12"}, st)
    assert by(st, P1) == before and "approved already" in note and "🔒" in bot.sent()[-1]["text"]


def test_a_draft_moves_to_a_free_slot_and_its_card_comes_back():
    st, bot, _l, note = say(
        "pindah draf label ke 12 Nov jam 1", {"do": "move", "posts": ["bbbbbbbb"], "date": "2026-11-12", "slot": "13:00"}
    )
    assert (by(st, P2)["date"], by(st, P2)["slot"]) == ("2026-11-12", "13:00") and note.startswith("acted: moved")
    assert by(st, P2)["decisions"][-1]["by"] == "telegram" and "Dipindah" in bot.sent()[-1]["text"]


@pytest.mark.parametrize("date,slot,why", [("2026-11-09", "08:00", "dipegang"), ("2026-11-01", "08:00", "lepas")])
def test_a_draft_never_moves_onto_another_post_or_into_the_past(date, slot, why):
    st, bot, _l, _n = say("pindah", {"do": "move", "posts": ["bbbbbbbb"], "date": date, "slot": slot})
    assert by(st, P2)["date"] == "2026-11-10" and why in bot.sent()[-1]["text"]


def test_an_id_the_model_made_up_changes_nothing():
    st, _b, _l, note = say("ubah yang tu", {"do": "revise", "posts": ["cafebabe"], "note": "x"})
    assert "asked which" in note and not any(p.get("revise_state") for p in st.tables[db.POSTS])


@pytest.mark.parametrize(
    "choice", [{"do": "none"}, {"do": "delete", "posts": ["aaaaaaaa"]}, {"do": "revise", "sure": False, "note": "x"}, None]
)
def test_a_question_or_an_unsure_choice_is_answered_as_before(choice):
    st, bot, _l, note = say("macam mana nak tukar label?", choice or {})
    assert note.startswith("answered: jawapan") and not any(p.get("revise_state") for p in st.tables[db.POSTS])


def test_a_plain_question_never_asks_the_router():
    _st, _b, llm, note = say("apa beza notifikasi dan pendaftaran?", {"do": "revise", "posts": ["aaaaaaaa"], "note": "x"})
    assert note.startswith("answered") and len(llm.asked) == 1


def test_a_poster_asked_in_words_becomes_an_idea():
    st, _b, _l, note = say("buat poster pasal had paraben", {"do": "poster", "topic": "had paraben"})
    idea = st.tables[db.IDEAS][-1]
    assert idea["brief"]["format"] == "poster" and idea["source_title"] == "had paraben" and note == "acted: poster idea"


# ---- what was asked comes back


def test_the_rewritten_draft_comes_back_once():
    st, bot, _l, _n = say("tukar hook", {"do": "revise", "posts": ["aaaaaaaa"], "note": "x"})
    n = len(bot.sent())
    assert talk.follow_up(st, bot, LINK, NOW) == 0 and len(bot.sent()) == n, "still being written"
    by(st, P1).update(revise_state=None, revise_note=None)
    assert talk.follow_up(st, bot, LINK, NOW) == 1 and "Siap ditulis semula" in bot.sent()[-1]["text"]
    assert talk.follow_up(st, bot, LINK, NOW) == 0


def test_a_rewrite_that_failed_says_why():
    st, bot, _l, _n = say("tukar hook", {"do": "revise", "posts": ["aaaaaaaa"], "note": "x"})
    by(st, P1).update(revise_state="error", revise_error="the writer did not answer")
    talk.follow_up(st, bot, LINK, NOW)
    assert "the writer did not answer" in bot.sent()[-1]["text"] and tt.chat_state(st)["watch"] == []


def test_a_draft_poster_is_drawn_again_in_the_house_design():
    media = [
        {
            "id": "m9",
            "post_id": P1,
            "mode": "slides",
            "status": "done",
            "created_at": "2026-11-07",
            "meta": {"design": "poster", "look": "hand", "slides": [{"title": "a"}]},
        }
    ]
    st = store(**{db.POSTS: drafts(), db.MEDIA: [PIC, *media]})
    say("lukis semula", {"do": "redraw", "posts": ["aaaaaaaa"]}, st)
    got = next(m for m in st.tables[db.MEDIA] if m["id"] == "m9")
    assert got["status"] == "pending" and got["meta"]["look"] == "teal"


# ---- the report at 8 and 8


def at(h, m=5, day=8):
    return datetime(2026, 11, day, h, m, tzinfo=UTC) - timedelta(hours=8)


def test_the_report_comes_once_at_each_hour():
    st, bot = store(**{db.POSTS: drafts()}), Bot()
    assert not talk.send_digest(st, bot, LINK, at(7, 55))
    assert talk.send_digest(st, bot, LINK, at(8, 5)) and "Laporan" in bot.sent()[-1]["text"]
    assert not talk.send_digest(st, bot, LINK, at(10, 5)), "once an hour set, once a day"
    assert talk.send_digest(st, bot, LINK, at(20, 5)) and not talk.send_digest(st, bot, LINK, at(22, 5))
    assert talk.send_digest(st, bot, LINK, at(8, 5, day=9))


def test_the_morning_report_carries_the_planner_and_goes_out_without_it(monkeypatch):
    calls = []

    def answer(status=200, lines=("⚠️ Lewat (1):", "• 02/11 Bayar Telco")):
        def post(url, **kw):
            calls.append((url, kw))
            return SimpleNamespace(status_code=status, json=lambda: {"lines": list(lines)})
        return post
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    st, bot = store(**{db.POSTS: drafts(), "semasa_planner": [{"key": "digest", "value": {"key": "k1"}}]}), Bot()
    monkeypatch.setattr(talk.requests, "post", answer())
    assert talk.send_digest(st, bot, LINK, at(8, 5)) and "Bayar Telco" in bot.sent()[-1]["text"]
    assert calls[0][0].endswith("/functions/v1/semasa-calendar") and calls[0][1]["headers"] == {"x-semasa-planner": "k1"}
    assert talk.send_digest(st, bot, LINK, at(20, 5))
    assert "Perancang" not in bot.sent()[-1]["text"], "the evening report has no planner"
    monkeypatch.setattr(talk.requests, "post", answer(status=500))
    assert talk.send_digest(st, bot, LINK, at(8, 5, day=9)) and "Perancang" not in bot.sent()[-1]["text"]
    monkeypatch.setattr(talk.requests, "post", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    assert talk.send_digest(st, bot, LINK, at(8, 5, day=10)), "a planner that is down never stops the report"


def test_a_report_missed_by_hours_is_skipped_and_it_can_be_stopped():
    st, bot = store(), Bot()
    assert not talk.send_digest(st, bot, LINK, at(12, 30))
    talk.set_digest(st, bot, CHAT, 1, [])
    assert not talk.send_digest(st, bot, LINK, at(20, 5))


def test_108_the_clock_wakes_this_workflow_when_a_report_is_due():
    # 24 Dec 2026: GitHub's schedule started nothing between 03:48 and noon MYT, so the 08:00 report never came
    root = Path(__file__).resolve().parents[2]
    sql = (root / "supabase" / "108_telegram_digest_clock.sql").read_text()
    flow = (root / ".github" / "workflows" / "telegram.yml").read_text()
    assert "semasa_clock_dispatch('telegram')" in sql and "types: [telegram]" in flow
    assert json.dumps(talk.DIGEST_TIMES) in sql, "with nothing saved, the clock and the bot use the same hours"
    assert f"key = '{talk.DIGEST_KEY}'" in sql and "'sent' ->> t) is distinct from v_today" in sql
    assert timedelta(minutes=60) < talk.DIGEST_LATE and "interval '60 minutes'" in sql, "the bot still accepts a late wake"
    assert "revoke execute on function public.semasa_clock_digest(timestamptz) from public, anon, authenticated" in sql


def test_a_question_nobody_answered_is_forgotten():
    st = store(**{db.POSTS: drafts()})
    tt.save_chat_state(st, {"pending": f"cat:post_edit:{P1}"})
    st.tables[db.SETTINGS][-1]["value"]["pending_at"] = "2026-11-01T00:00:00+00:00"
    _st, _b, _l, note = say("apa status hari ini?", {"do": "status"}, st)
    assert note == "acted: status" and by(st, P1)["text"] == post(P1)["text"], "the words were not taken as a new caption"
