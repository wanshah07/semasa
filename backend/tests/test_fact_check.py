"""The fact checker (Wan, 23 Dec 2026): held to the source's own words, blocks only over a figure or a contradiction, and Wan can
approve with risk by his own tap."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fakestore import FakeStore
from test_telegram_bot import CHAT, LINK, PIC, Bot, post, store, tap

from semasa import compliance, db
from semasa import fact_check as fc
from semasa import telegram_bot as tb

NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
SOURCE = (
    "Salicylic acid is restricted to a maximum concentration of 2.0% in rinse-off products. The notification fee is RM50 for "
    "each product and it is valid for two years. The rule applies from 1 January 2026 to every cosmetic notification holder."
)


def item(words, verdict="supported", quote="", why=""):
    return {"words": words, "verdict": verdict, "quote": quote, "why": why}


def judged(said, *items, whole=True):
    return fc.judge({"items": list(items)}, said, SOURCE, whole)


def test_a_contradiction_with_the_sources_own_sentence_is_a_risk():
    got = judged(
        "Had salicylic acid ialah 3%.",
        item(
            "Had salicylic acid ialah 3%",
            "contradicted",
            "restricted to a maximum concentration of 2.0% in rinse-off products",
            "Sumber kata 2.0%.",
        ),
    )
    assert [(g["level"], g["verdict"]) for g in got] == [("risk", "contradicted")] and "2.0%" in got[0]["quote"]


def test_a_figure_the_model_passed_without_a_real_quote_is_not_accepted():
    got = judged("Fi notifikasi RM75.", item("Fi notifikasi RM75", "supported", "The fee is RM75 as printed in the schedule"))
    assert got[0]["level"] == "risk" and got[0]["verdict"] == "not_in_source" and got[0]["quote"] == ""


def test_a_figure_nobody_mentioned_is_found():
    got = judged(
        "Sah dua tahun.\nDenda sampai RM10,000 menanti.\n#kosmetik2027",
        item("Sah dua tahun", "supported", "it is valid for two years"),
    )
    assert len(got) == 1 and "10000" in got[0]["why"] and got[0]["words"] == "Denda sampai RM10,000 menanti."


def test_what_the_source_says_is_not_reported():
    assert (
        judged(
            "1. Had 2% untuk salicylic acid.\n2. Fi RM50, sah dua tahun.\nDefinisi: 99 = x",
            item("Fi RM50", "supported", "The notification fee is RM50 for each product"),
        )
        == []
    )
    assert judged("Had 2.0% saja.") == []


def test_words_the_post_does_not_say_are_dropped():
    assert judged("Sah dua tahun.", item("Produk dibatalkan NPRA", "contradicted", "it is valid for two years")) == []


def test_a_source_read_in_part_only_gives_a_note():
    assert [g["level"] for g in judged("Fi RM75.", item("Fi RM75", "not_in_source"), whole=False)] == ["note"]
    assert [g["level"] for g in judged("Wajib simpan rekod.", item("Wajib simpan rekod", "not_in_source"))] == ["note"], (
        "no figure in it"
    )


@pytest.mark.parametrize(
    "a,b", [("21,397", "21397"), ("0,018%", "0.018 %"), ("RM10,000", "RM 10000"), ("5.3a", "Klausa 5.3")]
)
def test_the_same_figure_written_two_ways(a, b):
    assert fc.figures(a) == fc.figures(b)


# ---- the run


class LLM:
    last_model = "checker-1"
    links = ()

    def __init__(self, *items, answer=True):
        self.items, self.answer, self.asked = list(items), answer, 0

    def chat_json(self, system, user, **kw):
        self.asked += 1
        return {"items": self.items} if self.answer else None


def world(**kw):
    p = {
        **post("p1", hook="Had salicylic acid ialah 3%", idea_id="i1", media_ids=["m0"]),
        "fact_check": None,
        "decisions": [],
        "text": {"bm": {k: "Had salicylic acid ialah 3% untuk bilasan." for k in ("facebook", "instagram", "threads")}},
        **kw,
    }
    idea = {
        "id": "i1",
        "source_name": "FAQ Semasa",
        "source_url": None,
        "source_title": "Salicylic acid",
        "brief": {"model": "writer-1"},
        "source_summary": SOURCE + " " + "It is printed in the annex for every product type. " * 5,
    }
    return store(**{db.POSTS: [p], db.IDEAS: [idea], db.MEDIA: [PIC]})


WRONG = item(
    "Had salicylic acid ialah 3%",
    "contradicted",
    "restricted to a maximum concentration of 2.0% in rinse-off products",
    "Sumber kata 2.0%.",
)


def test_a_draft_is_checked_once_per_version_of_its_words():
    st, llm = world(), LLM(WRONG)
    assert "1 draft" in fc.run(st, llm, now=NOW) and llm.asked == 1
    p = st.tables[db.POSTS][0]
    assert p["fact_check"]["items"][0]["level"] == "risk" and p["status"] == "draft"
    fc.run(st, llm, now=NOW)
    assert llm.asked == 1, "the same words are not paid for twice"
    p["text"]["bm"]["instagram"] = "Had salicylic acid ialah 2% untuk bilasan yang dibilas."
    fc.run(st, llm, now=NOW)
    assert llm.asked == 2


def test_no_answer_never_blocks_and_stops_after_three_tries():
    st, llm = world(), LLM(answer=False)
    for _ in range(5):
        fc.run(st, llm, now=NOW)
    assert llm.asked == fc.TRIES and compliance.fact_flags(st.tables[db.POSTS][0]) == []


@pytest.mark.parametrize("status", ["approved", "scheduled", "posted"])
def test_an_approved_post_is_never_checked(status):
    st, llm = world(status=status), LLM(WRONG)
    fc.run(st, llm, now=NOW)
    assert llm.asked == 0 and st.tables[db.POSTS][0]["fact_check"] is None


def test_the_other_model_is_asked_first():
    from test_design import _settings  # noqa: F401 - only proves the module path; the links are set by hand below

    from semasa.config import LLMSettings
    from semasa.llm import LLM as Real

    real = Real(LLMSettings(provider="openai", api_key="k", base_url="https://a.my/v1", model="writer-1", timeout=5))
    real.links = [{"label": "primary", "model": "writer-1"}, {"label": "b", "model": "other-2"}]
    other, second = fc.second_model(real, "writer-1")
    assert second and [x["model"] for x in other.links] == ["other-2", "writer-1"] and real.links[0]["model"] == "writer-1"


# ---- approve with risk


def checked_world():
    st = world()
    fc.run(st, LLM(WRONG), now=NOW)
    bot = Bot()
    mid = tb.send_draft(st, bot, CHAT, st.tables[db.POSTS][0], NOW)
    return st, bot, mid


def press(st, bot, data, mid, n=5):
    st.tables[tb.INBOX] = [tap(n, data, message_id=mid)]
    tb.run(st, bot, NOW, webhook=False, push=False)
    return st.tables[tb.INBOX][0]["note"]


def test_the_card_names_the_problem_and_offers_the_risk_button():
    st, bot, _mid = checked_world()
    card = bot.sent()[-1]
    keys = [b.get("callback_data") for r in card["reply_markup"]["inline_keyboard"] for b in r]
    assert "okr:p1" in keys and "ok:p1" not in keys and "Sumber kata 2.0%" in card["text"] and "🔎" in card["text"]


def test_the_ordinary_approve_still_stops_and_the_risk_tap_goes_through_the_gate():
    st, bot, mid = checked_world()
    assert press(st, bot, "ok:p1", mid) == "blocked" and st.rpcs == []
    assert press(st, bot, "okr:p1", mid, 6).startswith("approved")
    p = st.tables[db.POSTS][0]
    assert p["status"] == "approved" and p["fact_check"]["accepted"][0]["by"] == "telegram"
    assert p["decisions"][-1]["action"] == "risk accepted" and "3%" in p["decisions"][-1]["note"]
    assert st.rpcs[-1][1]["p_hard_flags"] == 0


def test_risk_covers_only_the_fact_checker():
    st, bot, mid = checked_world()
    st.tables[db.POSTS][0]["citation"] = "[SAHKAN: nombor rujukan]"
    assert press(st, bot, "okr:p1", mid) == "blocked"
    assert "accepted" not in st.tables[db.POSTS][0]["fact_check"] and st.rpcs == []


def test_a_statement_accepted_once_does_not_cover_another():
    p = {
        **post("p1", hook="Had 3% dan fi RM75"),
        "fact_check": {
            "key": "k",
            "items": [{"words": "Had 3%", "level": "risk", "why": "a"}, {"words": "fi RM75", "level": "risk", "why": "b"}],
            "accepted": [{"words": "Had 3%"}],
        },
    }
    flags = compliance.fact_flags(p)
    assert [f["hard"] for f in flags] == [False, True] and compliance.risks(flags) == ["fi RM75"]


def test_nothing_in_the_worker_accepts_a_risk_by_itself():
    from pathlib import Path

    src = Path(fc.__file__).parent
    users = [f.name for f in src.glob("*.py") if "fact_check.accept(" in f.read_text(encoding="utf-8")]
    assert users == ["telegram_bot.py"]


def test_before_the_column_exists_nothing_is_done():
    st = FakeStore(**{db.POSTS: [post("p1")]})
    assert "106" in fc.run(st, LLM(WRONG), now=NOW) and LINK
