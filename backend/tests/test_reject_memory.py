"""Rejections outlive the 72 hour purge, and Wan's reasons nudge (never block) where autofill writes from."""
from datetime import UTC, datetime
from pathlib import Path

from fakestore import FakeStore

from semasa import archive, autofill, db, reject_memory

NOW = datetime(2026, 12, 22, 8, 0, tzinfo=UTC)
OLD = "2026-12-18T00:00:00+00:00"
URL = "guide://drgd-app-22#a-p17"


def _store(**extra):
    base = {db.POSTS: [], db.IDEAS: [], db.MEDIA: [], db.SETTINGS: [], db.LOG: []}
    base.update(extra)
    return FakeStore(**base)


def test_a_purged_rejection_is_still_remembered_by_autofill():
    st = _store(**{db.POSTS: [{"id": "p1", "idea_id": "i1", "status": "rejected", "rejected_at": OLD, "media_ids": [],
                               "published": {}, "hook": "Valproate"}],
                   db.IDEAS: [{"id": "i1", "source_url": URL, "source_title": "Valproate dan kehamilan", "source_summary": "x"}]})
    archive.purge_rejected(st, NOW)
    assert st.tables[db.POSTS] == []
    assert ("Valproate dan kehamilan", "x", URL) in autofill.rejected_stories(st)
    again = {"id": "i2", "source_url": URL, "source_title": "Tajuk lain", "source_summary": ""}
    assert "rejected it" in autofill.rejected_source_match(st, again)
    # a second rejected page of the same document blocks the whole document, although the first post is gone
    st.tables[db.POSTS] = [{"id": "p2", "idea_id": "i3", "status": "rejected"}]
    st.tables[db.IDEAS].append({"id": "i3", "source_url": "guide://drgd-app-22#a-p20", "source_title": "Lain"})
    assert "drgd-app-22" in autofill.rejected_docs(st)


def _reason(idea, url, code, at="2026-12-20T00:00:00+00:00"):
    return {"event": reject_memory.REASON_EVENT, "at": at, "detail": {"idea_id": idea, "source_url": url, "reason": code}}


def test_a_site_is_cold_after_three_weak_or_off_topic_rejections():
    st = _store(**{db.LOG: [
        _reason("a", "https://en.wikipedia.org/wiki/1", "topic"), _reason("b", "https://en.wikipedia.org/wiki/2", "src"),
        _reason("c", "https://en.wikipedia.org/wiki/3", "topic"),
        _reason("d", "https://pubmed.ncbi.nlm.nih.gov/1", "design"), _reason("e", "https://pubmed.ncbi.nlm.nih.gov/2", "words"),
        _reason("f", "https://pubmed.ncbi.nlm.nih.gov/3", "dup"),
        _reason("g", "https://old.example/1", "src", "2026-10-01T00:00:00+00:00"),
        _reason("h", "https://old.example/2", "src", "2026-10-01T00:00:00+00:00"),
        _reason("i", "https://old.example/3", "src", "2026-10-01T00:00:00+00:00")]})
    assert reject_memory.cold_hosts(st, NOW) == {"en.wikipedia.org"}


def test_cold_sites_go_last_inside_their_rank_and_never_below_a_lower_one():
    pool = [{"id": 1, "section": "regulatory", "url": "https://en.wikipedia.org/a", "title": "recall"},
            {"id": 2, "section": "regulatory", "url": "https://npra.gov.my/a", "title": "recall"},
            {"id": 3, "section": "reddit", "url": "https://reddit.com/a", "title": "x"}]
    assert [x["id"] for x in autofill.demote_cold(pool, {"en.wikipedia.org"})] == [2, 1, 3]
    assert autofill.demote_cold(pool, set()) == pool


def test_every_reason_button_fits_telegrams_callback_limit():
    for row in reject_memory.buttons("0b479118-fc4a-4438-bb9c-3bfd9c822bfa"):
        assert all(len(b["callback_data"].encode()) <= 64 for b in row)


def test_the_credit_alert_run_has_the_telegram_token():
    wf = (Path(__file__).parents[2] / ".github/workflows/api-credit.yml").read_text(encoding="utf-8")
    assert "TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}" in wf
