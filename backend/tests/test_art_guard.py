"""The Telegram artwork guard (Wan, 7 Dec 2026: "why the draft issue to telegram do not have carousel or single card, make it
guard"): a draft is never announced without its carousel or card, a failed picture job is put back to draw (a few a run, twice
each), the drafts that stay without are said once. A draft is announced ONCE and never repeated (Wan, 9 Dec 2026)."""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_telegram_bot import LINK, NOW, Bot, post, store  # noqa: E402

from semasa import art_guard, db  # noqa: E402
from semasa import telegram_bot as tb  # noqa: E402
from semasa import telegram_catalogue as cat  # noqa: E402

SLIDES = ["https://x/1.jpg", "https://x/2.jpg", "https://x/3.jpg"]


def job(id_="j1", status="error", post_id="p1", **kw):
    return {"id": id_, "post_id": post_id, "status": status, "mode": "slides", "type": "image", "provider": "semasa",
            "attempts": 3, "error": "ArtError: 403", "meta": {"slides": [{"title": "a"}, {"title": "b"}]}, "created_at": "x",
            **kw}


def fresh(**kw):
    return post("p1", media_ids=[], created_at=(NOW - timedelta(hours=5)).isoformat(), **kw)


def test_a_draft_whose_only_job_errored_is_not_announced_and_is_put_back_to_draw_then_said_once():
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [job()]})
    bot = Bot()
    assert tb.push_new_drafts(st, bot, LINK, NOW) == 0
    assert st.tables[tb.SENT] == [], "nothing claimed: it is announced the day its picture exists"
    row = st.tables[db.MEDIA][0]
    assert row["status"] == "pending" and row["meta"]["guard_retries"] == 1, "the failed job goes back to draw"
    assert bot.sent() == [], "a job the guard is retrying is not alarming news yet"
    row["status"] = "error"                      # the maker fails again
    assert tb.push_new_drafts(st, bot, LINK, NOW) == 0 and row["meta"]["guard_retries"] == 2
    row["status"] = "error"
    assert tb.push_new_drafts(st, bot, LINK, NOW) == 0 and row["meta"]["guard_retries"] == 2 and row["status"] == "error"
    alert = [m["text"] for m in bot.sent()]
    assert len(alert) == 1 and "tiada carousel atau kad tunggal" in alert[0], "one line, once"
    later = NOW + timedelta(hours=1)
    assert tb.push_new_drafts(st, bot, LINK, later) == 0 and len(bot.sent()) == 1, "not repeated inside 12 hours"


def test_the_guard_puts_back_only_a_few_jobs_a_run_and_never_for_a_slot_already_gone():
    posts = [fresh() | {"id": f"p{i}", "date": "2026-11-09"} for i in range(6)]
    jobs = [job(f"j{i}", post_id=f"p{i}") for i in range(6)]
    gone = fresh() | {"id": "old", "date": "2026-11-01"}
    st = store(**{db.POSTS: [*posts, gone], db.MEDIA: [*jobs, job("jo", post_id="old")]})
    art_guard.hold(st, [*posts, gone], NOW)
    pending = [r["id"] for r in st.tables[db.MEDIA] if r["status"] == "pending"]
    assert len(pending) == art_guard.REQUEUE_PER_RUN and "jo" not in pending


def test_a_draft_with_its_carousel_is_announced_once_and_never_sent_again_even_when_it_waits_for_days():
    """Wan, 9 Dec 2026: "remove feature that need to repeat message in telegram if not yet approved"."""
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [job(status="done", meta={"slide_urls": SLIDES})]})
    bot = Bot()
    assert tb.push_new_drafts(st, bot, LINK, NOW) == 1
    assert len([c for c in bot.calls if c[0] == "sendPhoto"]) == 3
    assert st.tables[tb.SENT][0]["artwork"] == 3
    sent = len(bot.calls)
    for hours in (1, 5, 13, 29, 53, 77):          # a run every few hours for three days: the draft is still unanswered
        assert tb.push_new_drafts(st, bot, LINK, NOW + timedelta(hours=hours)) == 0
    assert len(bot.calls) == sent, "nothing is sent again"
    assert not hasattr(tb, "remind_pending_drafts") and not hasattr(art_guard, "resend_with_artwork")


def test_single_card_never_rewrites_a_multi_slide_carousel_job():
    carousel = job("j1", status="done", meta={"slides": [{"title": "a"}, {"title": "b"}, {"title": "c"}], "slide_urls": SLIDES})
    st = store(**{db.POSTS: [post("p1", idea_id=None)], db.MEDIA: [carousel], db.IDEAS: []})
    said = cat.requeue_single(st, "p1", "classic", "none", LINK)
    assert st.tables[db.MEDIA][0]["status"] == "done" and "design" not in st.tables[db.MEDIA][0]["meta"], "carousel untouched"
    ideas = st.tables[db.IDEAS]
    assert len(ideas) == 1 and ideas[0]["brief"]["format"] == "card" and ideas[0]["brief"]["from_post"] == "p1"
    assert "Single card sent to the writer" in said
    one = job("j2", status="done", post_id="p2", meta={"slides": [{"title": "a"}], "design": "poster"})
    st = store(**{db.POSTS: [post("p2")], db.MEDIA: [one]})
    assert "queued" in cat.requeue_single(st, "p2", "classic", "none", LINK)
    assert st.tables[db.MEDIA][0]["status"] == "pending" and st.tables[db.MEDIA][0]["meta"]["design"] == "card"
