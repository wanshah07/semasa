"""Autofill topics (Wan, 30 Nov 2026): no cooking-oil stories, nothing related to a rejected post, economy / disaster / sport
headlines welcome, and one history fact for every date ("setiap hari ada sejarah")."""

from datetime import UTC, datetime, timedelta

from fakestore import FakeStore

from semasa import autofill, history

NOW = datetime(2026, 9, 24, 2, 0, tzinfo=UTC)            # Thu 24 Sep, 10:00 MYT
ROTA = ["kosmetik", "halal_my", "makanan", "farmaseutikal"]
BRAND = {"regulab": {"slots": ["08:00", "13:00", "21:00"], "schedule": {str(d): ROTA for d in range(7)}},
         "linkedin": {"slots": ["06:00"]}}
# the newspaper is only read when `news` is ticked (Wan, 1 Dec 2026: "buang isu semasa"): these tests are about what happens then
ON = {"enabled": True, "days_ahead": 2, "per_run": 5, "streams": ["regulab"], "min_drafts": 0, "history": False,
      "evergreen": False, "news": True}


def _news(i, category, title, summary="", hours_ago=3):
    at = (NOW - timedelta(hours=hours_ago)).isoformat()
    return {"id": f"n{i}", "title": title, "source": "Berita Harian", "url": f"https://bh.example/{i}", "summary": summary,
            "category": category, "published_at": at, "created_at": at}


def _store(news=(), ideas_=(), posts=()):
    return FakeStore(isu_semasa_trends=list(news), semasa_watch=[], semasa_ideas=list(ideas_), semasa_posts=list(posts),
                     semasa_log=[], semasa_settings=[])


def _written(store):
    return [m["source_title"] for m in store.tables["semasa_ideas"] if (m.get("brief") or {}).get("auto")]


def test_headlines_no_longer_ride_in_with_the_unofficial_sources():
    # 30 Nov: `unofficial` (on by default) brought the newspaper in, and eight posts Wan rejected came from it
    store = _store(news=[_news(1, "makanan", "Peniaga kopi kena saman"), _news(2, "ekonomi", "Ringgit mengukuh")])
    on = {k: v for k, v in ON.items() if k != "news"}
    autofill.run(store, {"brand": BRAND, "autofill": {**on, "unofficial": True}}, NOW)
    assert store.tables["semasa_ideas"] == []
    assert autofill.config({"autofill": {"enabled": True}})["news"] is False


# ------------------------------------------------------------------------------------------- the cooking-oil blocklist
def test_a_cooking_oil_story_is_never_written_whatever_its_category():
    store = _store(news=[
        _news(1, "makanan", "Kerajaan tambah subsidi minyak masak 1kg"),
        _news(2, "ekonomi", "Cooking oil subsidy: PAC wants answers on eCOSS"),
        _news(3, "makanan", "Sistem eCOSS gagal pantau stok", summary="KPDN"),
        _news(4, "makanan", "FSQD periksa label madu import")])
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "regulab_only": []}}, NOW)
    assert _written(store) == ["FSQD periksa label madu import"]


def test_the_blocklist_is_whole_words_and_wan_can_replace_it():
    store = _store(news=[_news(1, "makanan", "Harga minyak masak naik lagi"), _news(2, "makanan", "Peniaga kopi kena saman")])
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "blocked_topics": ["kopi"]}}, NOW)
    assert _written(store) == ["Harga minyak masak naik lagi"], "his own list replaces the default: [kopi] blocks kopi only"
    assert autofill.config({"autofill": {"enabled": True, "blocked_topics": []}})["blocked"] == ()
    assert autofill.config({"autofill": {"enabled": True}})["blocked"] == autofill.BLOCKED_TOPICS
    assert autofill.blocked_by({"title": "Peraturan minyakmasakan baru"}, ("minyak masak",)) is None


# ----------------------------------------------------------------------------------- stories behind a rejected post
def test_a_story_behind_a_rejected_post_is_not_written_again_however_old_and_under_another_headline():
    old = (NOW - timedelta(days=90)).isoformat()
    ideas_ = [{"id": "i1", "source_title": "Mat Sabu: harga ayam mentah MRSM naik mendadak",
               "source_summary": "Menteri Mohamad Sabu bercakap tentang bekalan ayam mentah MRSM", "created_at": old},
              {"id": "i2", "source_title": "Kilang kosmetik dapat sijil GMP", "source_summary": "", "created_at": old}]
    posts = [{"id": "p1", "idea_id": "i1", "status": "rejected"}, {"id": "p2", "idea_id": "i2", "status": "posted"}]
    store = _store(news=[
        _news(1, "makanan", "Mohamad Sabu jelaskan harga ayam mentah MRSM", summary="Bekalan ayam mentah MRSM terjejas"),
        _news(2, "makanan", "Kilang kosmetik lain dapat sijil GMP"),
        _news(3, "makanan", "Pemeriksaan label susu formula diperketat")], ideas_=ideas_, posts=posts)
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "regulab_only": []}}, NOW)
    got = _written(store)
    assert "Mohamad Sabu jelaskan harga ayam mentah MRSM" not in got, "the rejected story, reworded, is spent for good"
    assert "Pemeriksaan label susu formula diperketat" in got, "an unrelated story is written"


def test_rejected_stories_are_read_from_rejected_posts_only():
    store = _store(ideas_=[{"id": "i1", "source_title": "A story", "source_summary": "s"},
                           {"id": "i2", "source_title": "Another", "source_summary": ""}],
                   posts=[{"id": "p1", "idea_id": "i1", "status": "rejected"}, {"id": "p2", "idea_id": "i2", "status": "draft"},
                          {"id": "p3", "idea_id": None, "status": "rejected"}])
    assert autofill.rejected_stories(store) == [("A story", "s", "")]


# ------------------------------------------------------------------- economy, disaster and sport headlines are welcome
def test_economy_disaster_and_sport_headlines_pass_a_ws_regulab_only_list_politics_does_not():
    store = _store(news=[
        _news(1, "ekonomi", "Ringgit mengukuh berbanding dolar AS"),
        _news(2, "alam_sekitar", "Banjir di Kelantan: 3,000 dipindahkan"),
        _news(3, "sukan", "Harimau Malaya menang 2-0"),
        _news(4, "politik", "Perhimpunan agung parti bermula")])
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "regulab_only": ["fatwa"], "per_run": 5}}, NOW)
    got = _written(store)
    assert sorted(got) == sorted(["Ringgit mengukuh berbanding dolar AS", "Banjir di Kelantan: 3,000 dipindahkan",
                                  "Harimau Malaya menang 2-0"])
    for m in store.tables["semasa_ideas"]:
        assert m["domain"] is None, "an open headline takes no rota domain"
        assert m["brief"]["open_topic"] is True and m["brief"]["news"] is True and "relate_regulatory" not in m["brief"]


def test_an_open_headline_never_goes_to_linkedin_and_ranks_after_official_items():
    item = {"id": "x", "section": "news", "domain": None, "open": True, "title": "Ringgit mengukuh"}
    assert autofill.fits(item, "linkedin", None) is False
    assert autofill.fits(item, "regulab", ["kosmetik"]) is True
    assert autofill.tier(item) == 6


def test_comic_series_news_categories_are_unchanged():
    assert autofill.NEWS_CATEGORIES == ("kosmetik", "halal", "makanan", "farmaseutikal", "kesihatan")


# -------------------------------------------------------------------------------------------- one history fact a day
def _feed(month, day, get=None):
    return [{"year": 1996, "text": "A gunman killed six people in a town.", "page": "https://en.wikipedia.org/wiki/Grim"},
            {"year": 1928, "text": "Alexander Fleming notices that a mould kills bacteria, leading to penicillin.",
             "page": "https://en.wikipedia.org/wiki/Penicillin"},
            {"year": 2003, "text": "A football club is renamed.", "page": "https://en.wikipedia.org/wiki/Club"},
            {"year": 1500, "text": "No page for this one.", "page": None}]


def test_the_feed_event_is_chosen_for_its_world_not_its_grimness_and_has_a_page():
    ev = _feed(9, 25)
    assert history.choose(ev)["page"].endswith("Penicillin")
    grim_only = [e for e in ev if e["page"] and "Grim" in e["page"]]
    assert history.choose(grim_only) is None, "a grim event is never offered: a date with none has no history"
    bank = {"year": 2010, "text": "Gunmen killed two guards in a bank robbery.", "page": "https://en.wikipedia.org/wiki/Bank"}
    club = {"year": 1990, "text": "A football club is renamed.", "page": "https://en.wikipedia.org/wiki/Club"}
    assert history.choose([bank, club])["page"].endswith("Club"), "grim loses even when it names a relevant word"
    assert history.choose([]) is None and history.choose([ev[3]]) is None
    assert history.choose(ev) == history.choose(list(reversed(ev))), "the same date gives the same event"


def test_item_for_is_shaped_like_a_feed_item_with_the_year_and_its_page(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)
    it = history.item_for("2026-09-25")
    assert it["section"] == "history" and it["open"] is True and it["url"].endswith("Penicillin")
    assert it["title"].startswith("25 September 1928:") and "Tahun 1928" in it["summary"] and it["history_date"] == "2026-09-25"


def test_events_never_raises_when_the_feed_is_down():
    def down(*a, **k):
        raise OSError("no route")
    assert history.events(9, 25, down) == []


def test_every_date_gets_one_history_idea_on_its_first_free_slot_and_only_once(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)
    store = _store()
    settings = {"brand": BRAND, "autofill": {**ON, "history": True}}
    autofill.run(store, settings, NOW)
    made = store.tables["semasa_ideas"]
    assert [m["brief"]["history_date"] for m in made] == ["2026-09-25", "2026-09-26"]
    assert [m["brief"]["position"]["slot"] for m in made] == ["08:00", "08:00"], "the first free slot of each date"
    first = made[0]
    assert first["source_url"] == "https://en.wikipedia.org/wiki/Penicillin" and first["stream"] == "regulab"
    assert first["domain"] is None and first["brief"]["history"] is True and "watch_id" not in first["brief"]
    autofill.run(store, settings, NOW)
    assert len([m for m in store.tables["semasa_ideas"] if m["brief"].get("history")]) == 2, "a date has ONE history idea"


def test_history_is_switchable_skips_linkedin_and_a_dead_feed_writes_nothing(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": False}}, NOW)
    assert store.tables["semasa_ideas"] == []
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True, "streams": ["linkedin"]}}, NOW)
    assert not [m for m in store.tables["semasa_ideas"] if (m.get("brief") or {}).get("history")]
    monkeypatch.setattr(history, "events", lambda m, d, get=None: [])
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True}}, NOW)
    assert store.tables["semasa_ideas"] == []
    assert autofill.config({"autofill": {"enabled": True}})["history"] is True
