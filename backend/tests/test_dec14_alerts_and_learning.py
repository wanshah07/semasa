"""14 Dec 2026 (Wan: "buat alert kredit, idea gagal, video akan lalui hermes nous terus ke zernio, buat no 6, fix 7"):
the credit and writer alert on Telegram, failed auto ideas that free their source, video slots left to Hermes, topic learning,
and a draft that never lands on a video slot."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fakestore import FakeStore

from semasa import autofill, credit_alert, db, health, ideas, topic_learning

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)


# ---- the credit and writer alert -----------------------------------------------------------------------------------------

def _status(rootsys_pct=17.8, writers=("rootsys",)):
    rows = [{"slug": "rootsys", "name": "rootsys", "role": "primary", "key_set": True, "chat_ok": "rootsys" in writers,
             "balance": {"credit": {"remaining": 1000, "total": 10000, "percent_left": rootsys_pct,
                                    "expires_at": "2027-01-08T18:24:17Z"}}},
            {"slug": "gemini", "name": "Gemini", "role": "primary", "key_set": True, "chat_ok": "gemini" in writers,
             "balance": {}},
            {"slug": "kiosapi", "name": "KiosAPI", "role": "image", "key_set": True, "chat_ok": True, "balance": {}}]
    return FakeStore(**{db.API_STATUS: rows, db.SETTINGS: []})


def test_a_low_gateway_and_a_lone_writer_are_told_once_and_not_every_fifteen_minutes():
    st, sent = _status(rootsys_pct=9.0), []
    lines = credit_alert.run(st, NOW, notify=lambda s, text: sent.append(text) or True)
    assert len(sent) == 1 and "rootsys: kredit hampir habis" in sent[0] and "masih menjawab: 1 (rootsys)" in sent[0]
    assert len(lines) == 2
    assert credit_alert.run(st, NOW + timedelta(minutes=15), notify=lambda s, t: sent.append(t) or True) == []
    assert len(sent) == 1, "the same state is not said again"
    credit_alert.run(st, NOW + timedelta(days=credit_alert.REMIND_DAYS), notify=lambda s, t: sent.append(t) or True)
    assert len(sent) == 2, "said again after REMIND_DAYS while it holds"


def test_a_picture_maker_is_not_a_writer_and_recovery_is_said_once():
    st, sent = _status(writers=()), []
    credit_alert.run(st, NOW, notify=lambda s, t: sent.append(t) or True)
    assert "masih menjawab: 0 (tiada)" in sent[0], "KiosAPI answers but draws pictures only"
    for r in st.tables[db.API_STATUS]:
        r["chat_ok"] = True
    credit_alert.run(st, NOW + timedelta(hours=1), notify=lambda s, t: sent.append(t) or True)
    assert "pulih" in sent[-1]
    credit_alert.run(st, NOW + timedelta(hours=2), notify=lambda s, t: sent.append(t) or True)
    assert len(sent) == 2


def test_nothing_is_remembered_when_telegram_could_not_be_reached():
    st = _status(rootsys_pct=9.0)
    assert credit_alert.run(st, NOW, notify=lambda s, t: False) == []
    sent = []
    credit_alert.run(st, NOW + timedelta(minutes=15), notify=lambda s, t: sent.append(t) or True)
    assert sent, "the next run tries again"


def test_a_healthy_gateway_with_two_writers_says_nothing():
    st, sent = _status(writers=("rootsys", "gemini")), []
    assert credit_alert.run(st, NOW, notify=lambda s, t: sent.append(t) or True) == [] and sent == []


# ---- failed ideas ---------------------------------------------------------------------------------------------------------

DID_NOT = "the writer did not answer (see the run log); press Cuba lagi"


def _idea(i, attempts=1, auto=True, age_days=0, error=DID_NOT):
    return {"id": i, "status": "error", "error": error, "attempts": attempts, "source_title": i,
            "updated_at": (NOW - timedelta(days=age_days)).isoformat(), "brief": {"auto": True} if auto else {}}


def test_an_auto_idea_out_of_tries_is_cleared_and_wans_own_and_a_young_one_are_kept():
    st = FakeStore(**{db.IDEAS: [_idea("spent", attempts=3), _idea("old", age_days=5), _idea("mine", attempts=3, auto=False),
                                 _idea("young"), _idea("nofit", attempts=3, error="the writer judged this headline no fit")]})
    said = health.drop_spent_ideas(st, NOW)
    assert sorted(r["id"] for r in st.tables[db.IDEAS]) == ["mine", "nofit", "young"]
    assert len(said) == 2


def test_no_idea_is_put_back_while_no_writer_answers(monkeypatch):
    st = FakeStore(**{db.IDEAS: [_idea("young")], db.API_STATUS: []})
    monkeypatch.setattr(credit_alert, "alive_writers", lambda store, rows=None: [])
    said = health.retry_transient_ideas(st, NOW)
    assert st.tables[db.IDEAS][0]["status"] == "error" and said == []
    monkeypatch.setattr(credit_alert, "alive_writers", lambda store, rows=None: ["rootsys"])
    health.retry_transient_ideas(st, NOW)
    assert st.tables[db.IDEAS][0]["status"] == "new"


# ---- video slots are Hermes's; a draft never lands on one -----------------------------------------------------------------

BRAND = {"regulab": {"slots": ["08:00", "10:30", "21:00"], "slot_formats": {"08:00": "video", "10:30": "carousel",
                                                                             "21:00": "video"}}}


def test_a_moved_draft_takes_the_next_picture_slot_never_a_video_slot():
    taken = {("2026-12-15", "10:30")}
    assert ideas.next_free_position("regulab", None, BRAND, taken, NOW) == ("2026-12-16", "10:30")


def test_with_films_off_auto_fill_writes_no_film_for_a_video_slot(monkeypatch):
    item = {"id": "w1", "section": "folder", "domain": "makanan", "title": "Soalan label", "url": "onedrive://x", "raw": {},
            "summary": "s", "created_at": NOW.isoformat()}
    monkeypatch.setattr(autofill, "candidates", lambda *a, **k: [dict(item)])
    st = FakeStore(**{db.IDEAS: [], db.POSTS: [], db.SETTINGS: [], "semasa_motions": [], "semasa_watch": [],
                      "semasa_log": [], "semasa_faqs": [], "isu_semasa_trends": []})
    cfg = {"enabled": True, "streams": ["regulab"], "days_ahead": 1, "films": False, "min_drafts": 0, "history": False,
           "evergreen": False}
    autofill.run(st, {"autofill": cfg, "brand": BRAND}, NOW)
    assert st.tables["semasa_motions"] == []
    slots = [(i.get("brief") or {}).get("position", {}).get("slot") for i in st.tables[db.IDEAS]]
    assert slots == ["10:30"]


# ---- topic learning -------------------------------------------------------------------------------------------------------

def test_groups_are_scored_only_with_enough_posts_and_the_top_third_is_good():
    res = ([{"group": "makanan|onedrive", "views": 50, "rate": 0.1}] * 6
           + [{"group": "fatwa|regulator", "views": 5, "rate": 0.01}] * 6
           + [{"group": "halal_my|guide", "views": 20, "rate": 0.05}] * 6
           + [{"group": "kosmetik|paper", "views": 999, "rate": 1}] * 2)
    ranking = topic_learning.rank(res)
    assert [r["group"] for r in ranking] == ["makanan|onedrive", "halal_my|guide", "fatwa|regulator"]
    st = FakeStore(**{db.SETTINGS: [], "semasa_post_metrics": [], db.POSTS: [], db.IDEAS: []})
    import semasa.topic_learning as tl
    orig = tl.collect
    tl.collect = lambda store, now: res
    try:
        value = tl.learn(st, NOW)
    finally:
        tl.collect = orig
    assert value["good"] == ["makanan|onedrive"]
    assert topic_learning.good_groups(st) == {"makanan|onedrive"}
    st.tables[db.SETTINGS].append({"key": tl.SWITCH_KEY, "value": {"enabled": False}})
    assert topic_learning.good_groups(st) == set(), "the switch turns it off"


def test_favour_gives_good_items_two_turns_to_one_and_never_moves_an_item_out_of_its_tier():
    def it(n, tier, good):
        return {"id": n, "t": tier, "domain": "makanan" if good else "fatwa", "url": "onedrive://x" if good else "https://f",
                "section": "folder"}
    pool = [it("r1", 0, False), it("g1", 0, True), it("r2", 1, False), it("r3", 1, False), it("g2", 1, True),
            it("g3", 1, True), it("g4", 1, True)]
    out = topic_learning.favour(pool, {"makanan|onedrive"}, lambda x: x["t"])
    assert [x["id"] for x in out] == ["g1", "r1", "g2", "g3", "r2", "g4", "r3"]
    assert topic_learning.favour(pool, set(), lambda x: x["t"]) == pool
