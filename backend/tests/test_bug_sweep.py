"""The 12 Dec 2026 bug sweep (Wan: "run all deeply to find any bugs", then "yes open PR to fix all bugs"). One test or more
for each fault found live or reproduced:

  1. a draft approved while its carousel was still drawing never got its pictures (two approved posts, 22 and 24 Dec)
  2. a post every channel refused moved to a new slot for ever; an unconfirmed LinkedIn send moved and was sent twice
  3. a Threads chain written with `---` was not recognised in Zernio, so a timed-out create was sent again
  4. the slot check called a LinkedIn post on hold "missed" every day
  5. an old Single card button redrew the card of an approved, scheduled or posted post
  6. ws.regulab's own chain replies were counted as Threads comments
  7. a tap left `working` by a run that died was never tried again; a throttled Telegram call was dropped
"""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakestore import FakeStore  # noqa: E402
from test_art_guard import SLIDES, fresh, job  # noqa: E402
from test_telegram_bot import LINK, NOW, Bot, post, store, tap  # noqa: E402

from semasa import art_guard, db, metrics, publisher, rollforward, senders, slotcheck  # noqa: E402
from semasa import telegram_bot as tb  # noqa: E402
from semasa import telegram_catalogue as cat  # noqa: E402

# ---- 1 · artwork still drawing -------------------------------------------------------------------------------------------

CARD = {"id": "c1", "post_id": "p1", "status": "done", "mode": "prompt", "type": "image", "provider": "openai",
        "generated_media_url": "https://x/card.jpg", "meta": {}}


def test_a_first_picture_is_not_ready_while_the_carousel_is_still_drawing():
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [CARD, job("j1", status="processing")]})
    got = art_guard.art_state(st, st.tables[db.POSTS][0], NOW)
    assert got["state"] == "drawing" and got["pictures"] == 1, "the finished card is counted, and the draft still waits"
    assert tb.push_new_drafts(st, Bot(), LINK, NOW) == 0, "so it is not announced with an Approve button yet"


def test_a_finished_carousel_not_yet_attached_is_still_ready():
    done = job("j1", status="done", meta={"slides": [{"title": "a"}], "slide_urls": SLIDES})
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [done]})
    assert art_guard.art_state(st, st.tables[db.POSTS][0], NOW)["state"] == "ready"


def test_the_approval_check_names_artwork_that_is_still_drawing_or_missing():
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [job("j1", status="processing")]})
    _flags, hard = tb.scan(st, st.tables[db.POSTS][0], NOW)
    assert "gambar belum siap dijana" in hard
    st = store(**{db.POSTS: [fresh()], db.MEDIA: [job("j1", status="error")]})
    _flags, hard = tb.scan(st, st.tables[db.POSTS][0], NOW)
    assert any(h.startswith("gambar tiada") for h in hard)


def test_a_draft_with_its_artwork_attached_is_not_blocked_by_this_check():
    st = store(**{db.POSTS: [post("p1")]})
    _flags, hard = tb.scan(st, st.tables[db.POSTS][0], NOW)
    assert not any("gambar" in h for h in hard)


def test_finished_artwork_for_a_post_already_approved_with_no_picture_is_reported_not_dropped_in_silence():
    st = FakeStore(**{db.POSTS: [{"id": "p1", "status": "approved", "media_ids": []}], db.MEDIA: [], db.LOG: []})
    db.attach_slides_to_draft(st, "p1", "j1")
    assert st.tables[db.POSTS][0]["media_ids"] == [], "an approved post is still never changed by the worker"
    rows = st.tables[db.LOG]
    assert len(rows) == 1 and rows[0]["event"] == "media.art_left_off" and rows[0]["ref_id"] == "p1"
    st = FakeStore(**{db.POSTS: [{"id": "p1", "status": "approved", "media_ids": ["m0"]}], db.MEDIA: [], db.LOG: []})
    db.attach_media_to_draft(st, "p1", "j2")
    assert st.tables[db.LOG] == [], "a redraw queued for a post that has its art is the ordinary case: no warning"


# ---- 2 · roll-forward ----------------------------------------------------------------------------------------------------

REFUSED = {"fingerprint": "f", "message": "threads takes a carousel; this post is words only", "at": "x"}


def _missed(**kw):
    return {"id": "p1", "stream": "regulab", "status": "approved", "date": "2026-11-06", "slot": "08:00", "published": {},
            "errors": {}, **kw}


def test_a_post_every_channel_refused_is_not_moved_to_another_slot(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["threads", "facebook"])
    assert rollforward.blocked_for_good(_missed(errors={"threads": REFUSED, "facebook": REFUSED}), {}) is True
    assert rollforward.blocked_for_good(_missed(errors={"threads": REFUSED}), {}) is False, "one channel can still go"
    assert rollforward.blocked_for_good(_missed(), {}) is False


def test_an_unconfirmed_send_is_never_moved_so_it_cannot_go_out_twice(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["linkedin"])
    rec = {"fingerprint": "f", "message": "never heard back", "unconfirmed": True, "at": "x"}
    assert rollforward.blocked_for_good(_missed(stream="linkedin", errors={"linkedin": rec}), {}) is True


def test_an_outage_that_gave_up_still_earns_a_new_slot(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["threads"])
    rec = {"fingerprint": "f", "kind": "transient", "gave_up": True, "message": "timeout", "at": "x"}
    assert rollforward.blocked_for_good(_missed(errors={"threads": rec}), {}) is False


def test_roll_missed_leaves_a_refused_post_where_it_is(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["threads"])
    monkeypatch.setattr(rollforward, "tell", lambda *a, **k: True)
    posts = [_missed(errors={"threads": REFUSED})]
    st = FakeStore(**{db.POSTS: list(posts), db.LOG: []})
    brand = {"brand": {"regulab": {"slots": ["08:00", "13:00"]}}}
    assert rollforward.roll_missed(st, posts, brand, NOW) == []
    assert (posts[0]["date"], posts[0]["slot"]) == ("2026-11-06", "08:00")


# ---- 3 · a Threads chain already in Zernio -------------------------------------------------------------------------------

class _Held:
    def __init__(self, text, due):
        self.rows = [{"id": "z1", "status": "scheduled", "text": text, "dueAt": due.isoformat()}]

    def posts(self, _channels, _since, _until):
        return self.rows


def test_a_chain_written_with_separator_lines_is_recognised_as_this_post():
    caption = "Notifikasi bukan kelulusan.\n---\nNPRA semak selepas produk dijual.\n---\nSimpan PIF anda."
    due = NOW + timedelta(hours=5)
    as_zernio_reads_it = "\n\n".join(senders.thread_levels(caption))        # the chain's posts, joined with a blank line
    assert "---" not in as_zernio_reads_it and "---" in caption
    view = publisher._BufferView(_Held(as_zernio_reads_it, due), NOW)
    assert view.find("acc", caption, due, "p1") is not None, "so a create that landed is adopted, not sent again"
    other = publisher._BufferView(_Held("Lain sama sekali.", due), NOW)
    assert other.find("acc", caption, due, "p1") is None


# ---- 4 · the slot check and LinkedIn on hold -----------------------------------------------------------------------------

SC_NOW = datetime(2026, 11, 11, 3, 0, tzinfo=UTC)


def _sc_post(**kw):
    return {"id": "p1", "stream": "linkedin", "status": "approved", "date": "2026-11-11", "slot": "08:00", "hook": "Hook",
            "lang": "en", "text": {"en": {"linkedin": "Words."}}, "media_ids": [], "published": {}, "errors": {}, **kw}


def test_a_linkedin_post_on_hold_is_not_reported_as_a_missed_slot(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["linkedin"])
    st = FakeStore(semasa_posts=[_sc_post()], semasa_log=[], semasa_settings=[])
    assert slotcheck.problems(st, None, SC_NOW, {"linkedin": {"paused": True}}) == []
    got = slotcheck.problems(st, None, SC_NOW, {})
    assert len(got) == 1 and got[0]["kind"] == "missed", "with the hold lifted it is named as before"


def test_a_refused_post_is_reported_with_its_own_reason_not_as_one_the_publisher_will_move(monkeypatch):
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["threads"])
    st = FakeStore(semasa_posts=[_sc_post(stream="regulab", errors={"threads": REFUSED})], semasa_log=[], semasa_settings=[])
    got = slotcheck.problems(st, None, SC_NOW, {})
    assert "words only" in got[0]["message"] and "stays where it is" in got[0]["message"]
    assert "moves it to the next free slot" not in got[0]["message"]


# ---- 5 · Single card on a post that is no longer a draft ------------------------------------------------------------------

def test_single_card_never_redraws_the_picture_of_a_post_that_is_not_a_draft():
    card = {"id": "m1", "post_id": "p1", "mode": "slides", "status": "done", "created_at": "x",
            "meta": {"slides": [{"title": "a"}], "design": "card", "look": "paper"}}
    for status in ("approved", "scheduled", "posted"):
        st = store(**{db.POSTS: [post("p1", status=status)], db.MEDIA: [dict(card, meta=dict(card["meta"]))]})
        said = cat.requeue_single(st, "p1", "neon", "post")
        row = st.tables[db.MEDIA][0]
        assert row["status"] == "done" and row["meta"]["look"] == "paper", status
        assert "no longer a draft" in said
    st = store(**{db.POSTS: [post("p1")], db.MEDIA: [dict(card, meta=dict(card["meta"]))]})
    cat.requeue_single(st, "p1", "neon", "post")
    assert st.tables[db.MEDIA][0]["status"] == "pending" and st.tables[db.MEDIA][0]["meta"]["look"] == "neon"


# ---- 6 · ws.regulab's own Threads replies ---------------------------------------------------------------------------------

CHAIN = "Satu.\n---\nDua.\n---\nTiga."


def _row(comments, post_id="p1", channel="threads"):
    return {"channel": channel, "post_id": post_id, "comments": comments, "metrics": [{"type": "comments", "value": comments}]}


def test_the_chains_own_replies_are_taken_out_of_the_threads_comment_count():
    st = FakeStore(**{db.POSTS: [{"id": "p1", "stream": "regulab", "lang": "bm", "text": {"bm": {"threads": CHAIN}}}]})
    assert len(senders.thread_levels(CHAIN)) == 3
    rows = [_row(2), _row(5), _row(1), _row(3, channel="instagram"), _row(4, post_id=None)]
    assert metrics.own_replies(st, rows) == 2
    assert [r["comments"] for r in rows] == [0, 3, 1, 3, 4], "fewer than the chain holds, another channel, no post: untouched"
    assert {"type": "ownReplies", "value": 2} in rows[1]["metrics"]
    assert {"type": "comments", "value": 5} in rows[1]["metrics"], "the platform's own figure stays in the raw list"


def test_a_caption_of_one_post_has_no_reply_of_its_own_to_take_off():
    st = FakeStore(**{db.POSTS: [{"id": "p1", "stream": "regulab", "lang": "bm", "text": {"bm": {"threads": "Satu ayat."}}}]})
    rows = [_row(3)]
    assert metrics.own_replies(st, rows) == 0 and rows[0]["comments"] == 3


# ---- 7 · Telegram: a dead run's taps, and a throttled call ----------------------------------------------------------------

def test_a_tap_left_working_by_a_run_that_died_is_given_back_and_a_fresh_claim_is_not():
    old = {**tap(1, "ok:p1"), "status": "working", "claimed_at": (datetime.now(UTC) - timedelta(minutes=40)).isoformat()}
    live = {**tap(2, "ok:p2"), "status": "working", "claimed_at": datetime.now(UTC).isoformat()}
    st = store(**{tb.INBOX: [old, live]})
    got = tb.claim(st)
    assert [r["id"] for r in got] == [1], "the stale one is claimed again; the one another run holds is left alone"
    assert st.tables[tb.INBOX][0]["status"] == "working" and st.tables[tb.INBOX][0]["claimed_at"] > old["claimed_at"]


class _Reply:
    def __init__(self, body):
        self.body, self.status_code = body, 200

    def json(self):
        return self.body


class _Http:
    def __init__(self, *bodies):
        self.bodies, self.calls = list(bodies), 0

    def post(self, _url, **_kw):
        self.calls += 1
        return _Reply(self.bodies.pop(0))


THROTTLED = {"ok": False, "error_code": 429, "description": "Too Many Requests", "parameters": {"retry_after": 3}}


def test_a_throttled_call_waits_as_telegram_says_and_is_sent_once_more():
    http = _Http(THROTTLED, {"ok": True, "result": {"message_id": 9}})
    bot = tb.Bot("123:ABC", session=http)
    slept: list[float] = []
    bot.sleep = slept.append
    assert bot.call("sendMessage", chat_id=1, text="x") == {"message_id": 9}
    assert slept == [3.0] and http.calls == 2


def test_a_call_throttled_twice_is_an_error_and_the_wait_is_capped():
    http = _Http({**THROTTLED, "parameters": {"retry_after": 900}}, THROTTLED)
    bot = tb.Bot("123:ABC", session=http)
    slept: list[float] = []
    bot.sleep = slept.append
    try:
        bot.call("sendMessage", chat_id=1, text="x")
    except tb.TelegramError as exc:
        assert "Too Many Requests" in str(exc)
    else:
        raise AssertionError("a second 429 must raise")
    assert slept == [tb.RETRY_AFTER_MAX] and http.calls == 2
