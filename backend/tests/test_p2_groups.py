"""14 Dec 2026 (Wan: "buat P2 groups pula"): two new content groups.
- Eksport halal & ASEAN: BPJPH Indonesia's news is watched, and a foreign regulator's rule is told for a Malaysian exporter.
- Kiraan detik: a VERIFIED deadline in settings becomes one idea per lead window (365/180/90/30/7 days), never an unverified one.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

from fakestore import FakeStore

from semasa import autofill, ideas, watch

NOW = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)                     # 14 Dec 2026, 10:00 MYT

BPJPH = """<html><body>
<a href="/berita">Berita</a>
<a href="/read/menu">Nasional Profil BPJPH</a>
<a href="/read/bpjph-internasional-mra"><img alt="BPJPH Perkuat Kerja Sama Saling Pengakuan Sertifikat Halal Luar Negeri">
  Internasional 5 hari yang lalu BPJPH Perkuat Kerja Sama ...</a>
<a href="/read/sosialisasi-pp-40"> Nasional 2 minggu yang lalu Sosialisasi PP 40 Tahun 2026 tentang Penahapan Kewajiban</a>
<a href="/read/sosialisasi-pp-40"> Nasional 2 minggu yang lalu Sosialisasi PP 40 Tahun 2026 tentang Penahapan Kewajiban</a>
</body></html>"""


def test_bpjph_cards_are_read_with_dates_counted_back_and_menus_are_not():
    src = next(s for s in watch.SOURCES if s.name == "BPJPH Indonesia")
    assert src.country == "ID" and src.section == "regulatory"
    got = src.parse(BPJPH, src.url, date(2026, 12, 14))
    assert [g["url"] for g in got] == ["https://bpjph.halal.go.id/read/bpjph-internasional-mra",
                                       "https://bpjph.halal.go.id/read/sosialisasi-pp-40"], "menu skipped, duplicate once"
    assert got[0]["title"].startswith("BPJPH Perkuat Kerja Sama Saling Pengakuan"), "the picture carries the whole headline"
    assert got[0]["published_at"] == date(2026, 12, 9) and got[1]["published_at"] == date(2026, 11, 30)
    assert got[0]["kind"] == "BPJPH Internasional"


def _entry(**kw):
    base = {"id": "genistein", "verified": True, "date": "2027-11-17", "title": "Genistein & daidzein: had baharu",
            "what": "Produk yang tidak mematuhi had baharu hanya boleh berada di pasaran sehingga tarikh ini.",
            "instrument": "NPRA Pekeliling Bil 1/2026", "reference": "Bil (19) dlm. NPRA/PPPK/01/04",
            "source_url": "https://npra.gov.my/x.pdf", "quote": "hanya dibenarkan berada di pasaran sehingga 17 November 2027",
            "domain": "kosmetik", "country": "MY"}
    return {**base, **kw}


def _store(items, watch_rows=()):
    return FakeStore(semasa_settings=[{"key": "deadlines", "value": {"items": items}}], semasa_watch=list(watch_rows),
                     semasa_ideas=[], semasa_posts=[], semasa_log=[])


def test_only_a_verified_deadline_with_a_source_counts_down_one_item_per_lead():
    items = [_entry(),                                                        # 338 days: the 365 window
             _entry(id="cbd", verified=False),                                # never an unverified date
             _entry(id="nosrc", source_url=""),                               # never one with no source
             _entry(id="far", date="2028-10-17"),                             # 673 days: no window yet
             _entry(id="gone", date="2026-05-01"),                            # already past
             _entry(id="soon", date="2027-02-01")]                            # 49 days: the 90 window
    got = autofill.deadline_candidates(_store(items), NOW)
    assert [g["url"] for g in got] == ["deadline://genistein/365", "deadline://soon/90"]
    g = got[0]
    assert g["section"] == "deadline" and autofill.tier(g) == 0 and g["domain"] == "kosmetik"
    assert "Petikan" in g["summary"] and "NPRA/PPPK/01/04" in g["summary"] and "2027-11-17" in g["summary"]
    assert autofill.deadline_candidates(FakeStore(semasa_settings=[]), NOW) == [], "no setting, no countdown"


def test_a_countdown_reaches_the_pool_and_its_next_lead_is_a_new_item():
    store = _store([_entry()])
    pool = autofill.candidates(store, NOW)
    assert "deadline://genistein/365" in [p["url"] for p in pool]
    later = datetime(2027, 6, 1, 2, 0, tzinfo=UTC)                             # 169 days left: the 180 window
    assert [d["url"] for d in autofill.deadline_candidates(store, later)] == ["deadline://genistein/180"]


def test_a_countdown_idea_carries_days_left_and_the_writer_is_told_how_to_say_it():
    store = _store([_entry()])
    [item] = autofill.deadline_candidates(store, NOW)
    brand = {"regulab": {"slots": ["08:00"], "schedule": {}}}
    autofill.write_idea(store, brand, "regulab", item, "2026-12-20", "08:00", None)
    [idea] = store.tables["semasa_ideas"]
    dl = idea["brief"]["deadline"]
    assert dl["days_left"] == 332 and dl["date"] == "2027-11-17" and "watch_id" not in idea["brief"]
    assert idea["brief"]["source_priority"] == "official" and "export_angle" not in idea["brief"]
    _system, user = ideas.build_request({**idea, "source_title": item["title"], "source_summary": item["summary"]}, {},
                                        {"regulab": {}})
    assert "KIRAAN DETIK" in user and '"332 hari lagi"' in user and "sell-through" in user


def test_a_foreign_rule_is_told_for_a_malaysian_exporter_and_a_malaysian_one_is_not():
    brand = {"regulab": {"slots": ["08:00"], "schedule": {}}}
    base = {"section": "regulatory", "title": "Sosialisasi PP 40 Tahun 2026", "summary": "Penahapan kewajiban halal",
            "url": "https://bpjph.halal.go.id/read/x", "domain": "halal_my", "source": "BPJPH Indonesia"}
    for i, country in enumerate(("ID", "MY")):
        store = _store([])
        autofill.write_idea(store, brand, "regulab", {**base, "id": f"w{i}", "country": country}, "2026-12-20", "08:00", None)
        [idea] = store.tables["semasa_ideas"]
        assert idea["brief"].get("export_angle") == ("ID" if country == "ID" else None)
    _system, user = ideas.build_request({"stream": "regulab", "source_title": "x", "source_summary": "y",
                                         "brief": {"export_angle": "ID"}}, {}, {"regulab": {}})
    assert "EKSPORT & ASEAN" in user and "Indonesia" in user and "Never present it as a Malaysian rule" in user
