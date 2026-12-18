"""MBOT CPD reader (18 Dec 2026): posts from MBOT's Facebook page, flagged for CPD, written to a file for Wan and nowhere else."""

import json
from datetime import UTC, datetime

from semasa import mbot_cpd

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
LINK = "https://www.facebook.com/LembagaTeknologisMalaysia/posts/pfbid0abc123"


def raw(message, alts=(), when="2d", href=LINK):
    return {"text": f"Malaysia Board Of Technologists {message}", "message": message, "lines": message, "href": href,
            "when": when, "alts": list(alts)}


def test_cpd_and_session_are_flagged_from_words_or_the_poster():
    assert mbot_cpd.classify("Jom sertai webinar ini, 5 mata CPD", "") == {"cpd": True, "session": True}
    assert mbot_cpd.classify("Tahniah kepada penerima anugerah", "") == {"cpd": False, "session": False}
    assert mbot_cpd.classify("Daftar sekarang!", "May be an image of text that says 'CPD POINTS: 3'")["cpd"] is True
    assert mbot_cpd.classify("Opening hours update", "")["cpd"] is False
    assert mbot_cpd.classify("PCPDX ruling", "")["cpd"] is False        # CPD as a word, not inside another one


def test_a_post_keeps_its_link_time_words_and_poster_text():
    poster = ["May be an image of text that says 'WEBINAR 23 DEC'"]
    p = mbot_cpd.to_post(raw("Webinar: AI in manufacturing. 2 CPD points. Register now.", poster), NOW)
    assert p["permalink"] == LINK and p["id"] == "pfbid0abc123"
    assert p["posted_at"] == "2026-12-16T12:00:00+00:00"
    assert "2 CPD points" in p["text"] and "WEBINAR 23 DEC" in p["image_text"]
    assert p["cpd"] and p["session"]


def test_a_poster_with_a_short_caption_is_kept_by_its_picture_text():
    p = mbot_cpd.to_post(raw("Jom!", ["May be an image of text that says 'BENGKEL TVET, 10 CPD, 8 JAN 2027'"]), NOW)
    assert p is not None and p["text"] == "Jom!" and p["cpd"]


def test_a_block_with_no_link_or_no_words_is_not_a_post():
    assert mbot_cpd.to_post(raw("Webinar with 2 CPD points this Friday", href=""), NOW) is None
    assert mbot_cpd.to_post(raw("Hi"), NOW) is None


def test_with_no_saved_login_the_report_says_so_and_reads_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(mbot_cpd.social_web, "storage_state_path", lambda: None)
    out = tmp_path / "r.json"
    assert mbot_cpd.main(["--out", str(out)]) == 1
    got = json.loads(out.read_text())
    assert got["ok"] is False and "PW_STORAGE_STATE_B64" in got["error"] and got["posts"] == []


def test_the_reader_writes_nowhere_but_its_file():
    src = open(mbot_cpd.__file__, encoding="utf-8").read()
    for word in ("db.", "store", "supabase", "telegram", "brain", "intake"):
        assert f"import {word}" not in src and f"from .{word}" not in src


def test_a_session_needs_both_facebook_session_cookies():
    fb = [{"name": "c_user", "domain": ".facebook.com"}, {"name": "xs", "domain": ".facebook.com"}]
    assert mbot_cpd.signed_in(fb) is True
    assert mbot_cpd.signed_in(fb[:1] + [{"name": "datr", "domain": ".facebook.com"}]) is False
    assert mbot_cpd.signed_in([{"name": "c_user", "domain": ".instagram.com"}, fb[1]]) is False


def test_its_own_facebook_secret_is_used_when_it_holds_facebook_cookies(monkeypatch):
    import base64

    state = {"cookies": [{"name": "c_user", "value": "1", "domain": ".facebook.com", "path": "/"},
                         {"name": "xs", "value": "2", "domain": ".facebook.com", "path": "/"},
                         {"name": "sessionid", "value": "3", "domain": ".instagram.com", "path": "/"}]}
    monkeypatch.setenv(mbot_cpd.OWN_SECRET, base64.b64encode(json.dumps(state).encode()).decode())
    monkeypatch.setattr(mbot_cpd.social_web, "storage_state_path", lambda: "SWEEP")
    path = mbot_cpd.state_path()
    assert path != "SWEEP"
    got = json.loads(open(path, encoding="utf-8").read())
    assert [c["name"] for c in got["cookies"]] == ["c_user", "xs"]        # Facebook's cookies only


def test_without_its_own_secret_the_sweeps_login_is_used(monkeypatch):
    monkeypatch.delenv(mbot_cpd.OWN_SECRET, raising=False)
    monkeypatch.setattr(mbot_cpd.social_web, "storage_state_path", lambda: "SWEEP")
    assert mbot_cpd.state_path() == "SWEEP"
