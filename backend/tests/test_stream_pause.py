"""LinkedIn on hold (Wan, 7 Dec 2026: "Stop and pause all draft and queue for linkedn until I inform"): one settings row stops
every LinkedIn idea, picture, Telegram message and hand-over, touches no status, and lifting it carries on as before."""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakestore import FakeStore  # noqa: E402
from test_publisher import CAP, FakeLinkedIn, _li, _live  # noqa: E402
from test_telegram_bot import LINK, NOW, Bot, post, store  # noqa: E402

from semasa import db, ideas, publisher, stream_pause  # noqa: E402
from semasa import telegram_bot as tb  # noqa: E402

HOLD = {"key": "linkedin", "value": {"paused": True}}


def test_the_switch_reads_the_row_and_defaults_to_off():
    assert stream_pause.linkedin_paused(FakeStore(**{db.SETTINGS: []})) is False
    assert stream_pause.linkedin_paused(FakeStore(**{db.SETTINGS: [HOLD]})) is True
    assert stream_pause.linkedin_paused(settings={"linkedin": {"paused": True}}) is True
    assert stream_pause.linkedin_paused(settings={"linkedin": {"slots": ["06:00"]}}) is False
    assert stream_pause.held({"stream": "linkedin"}) and stream_pause.held({"meta": {"stream": "linkedin"}})
    assert not stream_pause.held({"stream": "regulab"}) and not stream_pause.held({"meta": {}})


def test_no_linkedin_idea_is_written_and_no_linkedin_picture_is_drawn_while_on_hold():
    rows = [{"id": "i1", "status": "new", "stream": "linkedin", "created_at": "1"},
            {"id": "i2", "status": "new", "stream": "regulab", "created_at": "2"},
            {"id": "i3", "status": "new", "stream": None, "created_at": "3"}]
    st = FakeStore(**{db.IDEAS: [dict(r) for r in rows], db.SETTINGS: [HOLD]})
    assert [r["id"] for r in ideas.claim(st, 3)] == ["i2", "i3"]
    assert st.tables[db.IDEAS][0]["status"] == "new", "left waiting, not dropped"
    jobs = [{"id": "m1", "status": "pending", "created_at": "1", "meta": {"stream": "linkedin"}},
            {"id": "m2", "status": "pending", "created_at": "2", "meta": {"stream": "regulab"}}]
    st = FakeStore(**{db.MEDIA: [dict(j) for j in jobs], db.SETTINGS: [HOLD]})
    assert [r["id"] for r in db.claim_pending(st, 5)] == ["m2"] and st.tables[db.MEDIA][0]["status"] == "pending"
    st = FakeStore(**{db.MEDIA: [dict(j) for j in jobs], db.SETTINGS: []})
    assert len(db.claim_pending(st, 5)) == 2, "lifted: drawn as before"


def test_an_approved_linkedin_post_is_not_handed_over_while_on_hold_and_goes_when_lifted():
    st, li = _live(_li(date="2026-09-24", slot="06:00")), FakeLinkedIn()
    st.tables["semasa_settings"].append(HOLD)
    when = datetime(2026, 9, 23, 22, 30, tzinfo=UTC)          # 06:30 MYT on the post's day
    publisher.run(st, when, clients={"linkedin": li})
    assert li.sent == [] and st.tables["semasa_posts"][0]["status"] == "approved", "status untouched"
    st.tables["semasa_settings"].remove(HOLD)
    publisher.run(st, when, clients={"linkedin": li})
    assert li.sent == [(CAP, ["https://cdn/m1.png"])]


def test_telegram_announces_and_reminds_no_linkedin_draft_while_on_hold():
    li = post("l1", stream="linkedin", lang="en", text={"en": {"linkedin": "A LinkedIn draft for peers."}})
    st = store(**{db.POSTS: [li, post("p1")], db.SETTINGS: [HOLD]})
    bot = Bot()
    assert tb.push_new_drafts(st, bot, LINK, NOW) == 1
    assert all("LinkedIn" not in m["text"] for m in bot.sent())
    sent = [{"post_id": "l1", "version": "x", "chat_id": LINK["chat_id"], "message_id": 5,
             "sent_at": (NOW - timedelta(hours=9)).isoformat()}]
    st = store(**{db.POSTS: [li], tb.SENT: sent, db.SETTINGS: [HOLD]})
    assert tb.remind_pending_drafts(st, Bot(), LINK, NOW) == 0
