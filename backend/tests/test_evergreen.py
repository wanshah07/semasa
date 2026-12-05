"""Evergreen posts and the balanced mix (Wan, 1 Dec 2026: "buang isu semasa, tambah trivia, sejarah, cara nak apply/mohon, dokumen
apa yang perlu", then "nisbah seimbang FAQ Regulator 3, yang lain macam sejarah, sirah, trivia, sejarah apa hari ini, nasihat
islamik 3"). The core (regulator, FAQ how-to-apply and documents) and the others (history, trivia, nasihat, sirah) are 3:3 over
two days."""

from datetime import UTC, datetime

from fakestore import FakeStore

from semasa import autofill, evergreen, history, irsyad, islamic

NOW = datetime(2026, 9, 24, 2, 0, tzinfo=UTC)            # Thu 24 Sep, 10:00 MYT: the gaps are 25 and 26 Sep
ROTA = ["kosmetik", "halal_my", "makanan", "farmaseutikal"]
BRAND = {"regulab": {"slots": ["08:00", "13:00", "21:00"], "schedule": {str(d): ROTA for d in range(7)}},
         "linkedin": {"slots": ["06:00"]}}
# no focus topics: the FAQ focus draw would otherwise take the one answer that names an instrument
ON = {"enabled": True, "days_ahead": 2, "per_run": 6, "streams": ["regulab"], "min_drafts": 0, "history": False,
      "evergreen": True, "focus": []}
LONG = "Jawapan lengkap yang memberi langkah demi langkah dan cukup panjang untuk ditulis menjadi satu post. "


def _faq(i, question, answer=LONG, category="halal", instrument="", source="given"):
    return {"id": f"f{i}", "category": category, "question_bm": question, "question_en": None, "raw_question": None,
            "answer_bm": answer, "answer_en": None, "instrument": instrument, "answer_source": source, "status": "ready",
            "needs_check": False, "created_at": f"2026-11-{10 + i:02d}T00:00:00+00:00"}


BANK = [_faq(1, "Bagaimana untuk memohon pensijilan halal Malaysia bagi produk makanan?"),
        _faq(2, "Apakah dokumen yang diperlukan untuk memohon sijil halal?", instrument="MPPHM 2020 Klausa 4"),
        _faq(3, "Berapa lama sijil halal sah digunakan?", answer="Sijil halal sah selama dua tahun daripada tarikh dikeluarkan."
             " Pemegang perlu memperbaharuinya sebelum tamat."),
        _faq(4, "Adakah perlu bayar untuk logo?", answer="x" * 20)]


def _store(faqs=BANK, ideas_=()):
    return FakeStore(isu_semasa_trends=[], semasa_watch=[], semasa_ideas=list(ideas_), semasa_posts=[], semasa_log=[],
                     semasa_settings=[], semasa_faqs=list(faqs))


def _evergreen(store):
    return [m for m in store.tables["semasa_ideas"] if (m.get("brief") or {}).get("evergreen")]


# ------------------------------------------------------------------------------------------------------ classification
def test_a_faq_is_classified_by_the_question_it_answers():
    assert evergreen.kind_of("Bagaimana untuk memohon pensijilan halal?", LONG) == "apply"
    assert evergreen.kind_of("Apakah prosedur pendaftaran produk?", LONG) == "apply"
    assert evergreen.kind_of("Apakah dokumen yang diperlukan untuk memohon sijil halal?", LONG) == "docs", "documents win"
    assert evergreen.kind_of("Apakah syarat dan borang yang perlu?", LONG) == "docs"
    short = "Dua tahun daripada tarikh dikeluarkan, kemudian perlu diperbaharui."
    assert evergreen.kind_of("Berapa lama sijil sah?", short) == "trivia"
    assert evergreen.kind_of("Berapa lama sijil sah?", LONG * 5) is None, "a long answer is not trivia"
    assert evergreen.kind_of("Adakah boleh?", LONG) is None
    assert evergreen.kind_of("Bagaimana memohon?", "pendek") is None, "an answer that says too little"
    assert evergreen.kind_of("", LONG) is None


def test_the_three_kinds_take_turns_by_date():
    seen = {evergreen.kind_for(f"2026-09-{d:02d}")[0] for d in range(1, 8)}
    assert seen == set(evergreen.KINDS)
    assert evergreen.kind_for("2026-09-25")[0] != evergreen.kind_for("2026-09-26")[0]
    assert sorted(evergreen.kind_for("2026-09-25")) == sorted(evergreen.KINDS)


def test_choose_takes_the_days_kind_then_the_next_and_skips_what_was_used():
    domains = autofill.FAQ_DOMAIN
    first = evergreen.kind_for("2026-09-25")[0]
    got = evergreen.choose(BANK, "2026-09-25", domains)
    assert got["evergreen"] == first and got["open"] is True and got["domain"] == "halal_my" and got["section"] == "faq"
    only_docs = [BANK[1]]
    assert evergreen.choose(only_docs, "2026-09-25", domains)["evergreen"] == "docs", "the day's kind has none: the next is taken"
    assert evergreen.choose(only_docs, "2026-09-25", domains, spent_ids={"f2"}) is None
    assert evergreen.choose(only_docs, "2026-09-25", domains, spent_titles={BANK[1]["question_bm"].lower()}) is None
    ai = [_faq(9, "Bagaimana memohon?", source="ai")]
    assert evergreen.choose(ai, "2026-09-25", domains) is None, "an AI guess is never used"


def test_an_answer_with_an_instrument_is_preferred_and_cited_and_one_without_is_marked():
    with_ins = evergreen.item_from(BANK[1], "docs", "halal_my")
    assert "Sumber: MPPHM 2020 Klausa 4" in with_ins["summary"] and with_ins["instrument_missing"] is False
    without = evergreen.item_from(BANK[0], "apply", "halal_my")
    assert "Sumber" not in without["summary"] and without["instrument_missing"] is True
    two = [_faq(1, "Bagaimana memohon A?"), _faq(2, "Bagaimana memohon B?", instrument="MPPHM 2020")]
    assert evergreen.choose(two, "2026-09-25", autofill.FAQ_DOMAIN)["raw"]["faq_id"] == "f2", "an instrument first"


# --------------------------------------------------------------------------------------------------------- the plan
def test_the_mix_is_three_to_three_over_two_days_and_history_is_every_date():
    for d in range(1, 29):
        a, b = f"2026-09-{d:02d}", f"2026-09-{d + 1:02d}"
        two = autofill.plan_for(a) + autofill.plan_for(b)
        core = [t for t in two if t in ("faq", "regulator")]
        other = [t for t in two if t in ("history", "other")]
        assert len(core) == 3 and len(other) == 3, (a, two)
        assert autofill.plan_for(a)[0] == "history" and autofill.plan_for(a)[-1] == "regulator"
        assert autofill.plan_for(a) != autofill.plan_for(b), "the two days differ: 2 core + 1 other, then 1 core + 2 others"


def test_the_other_kinds_take_turns_on_the_odd_dates():
    firsts = []
    for d in range(1, 29):
        day = f"2026-09-{d:02d}"
        if "other" in autofill.plan_for(day):
            firsts.append(autofill.others_order(day)[0])
            assert sorted(autofill.others_order(day)) == sorted(autofill.OTHERS)
    assert set(firsts) == set(autofill.OTHERS) and firsts[0] != firsts[1]


# --------------------------------------------------------------------------------------------------------- the run
def _feed(month, day, get=None):
    return [{"year": 1928, "text": "Alexander Fleming notices that a mould kills bacteria, leading to penicillin.",
             "page": "https://en.wikipedia.org/wiki/Penicillin"}]


def _verse(ref, stream, client=None):
    return {"ayat": ref, "ayat_ar": "x", "ayat_tr": f"Terjemahan sebenar bagi {ref}.", "ayat_ed": "ms.basmeih@alquran.cloud"}


def _plain(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)
    monkeypatch.setattr(islamic.quran, "fetch", _verse)


def _by_date(store):
    out = {}
    for m in store.tables["semasa_ideas"]:
        out.setdefault(m["brief"]["position"]["date"], []).append(m)
    return out


def _kinds(rows):
    return [(m["brief"].get("extra_kind"), m["brief"]["position"]["slot"]) for m in rows]


def test_each_date_follows_its_plan_and_the_regulators_slot_is_left_to_the_ordinary_pick(monkeypatch):
    _plain(monkeypatch)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True}}, NOW)
    by = _by_date(store)
    assert set(by) == {"2026-09-25", "2026-09-26"}
    for date, rows in by.items():
        want = [t for t in autofill.plan_for(date) if t != "regulator"]
        assert len(rows) == len(want), "no official item exists, so the regulator's slot stays a gap"
        assert rows[0]["brief"]["extra_kind"] == "history" and rows[0]["brief"]["position"]["slot"] == "08:00"
        second = rows[1]["brief"]["extra_kind"]
        assert second == ("faq" if want[1] == "faq" else second) and second != "history"
        if want[1] == "other":
            assert second in autofill.OTHERS and second in ("trivia", "nasihat")     # sirah has no row here
        assert all(m["brief"]["extra_date"] == date for m in rows)


def test_a_nasihat_idea_rests_on_the_fetched_translation_and_names_its_ayat_and_cites_no_page(monkeypatch):
    _plain(monkeypatch)
    store = _store(faqs=[])
    odd = next(d for d in ("2026-09-25", "2026-09-26") if "other" in autofill.plan_for(d))
    pick = autofill.others_order(odd)[0]
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": False}}, NOW)
    got = [m for m in _by_date(store).get(odd, []) if m["brief"].get("extra_kind") == "nasihat"]
    if pick != "nasihat":              # that date takes trivia first and the empty bank has none: nasihat is the next in order
        assert got
    m = got[0]
    ref = m["brief"]["ayat_ref"]
    assert m["source_url"] == f"quran://{ref}" and m["source_name"] == "Al-Quran" and m["domain"] is None
    assert f"Terjemahan sebenar bagi {ref}." in m["source_summary"] and "watch_id" not in m["brief"]


def test_no_verse_no_nasihat_and_the_position_goes_to_the_ordinary_pick(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)

    def down(ref, stream, client=None):
        raise OSError("no route")
    monkeypatch.setattr(islamic.quran, "fetch", down)
    assert islamic.item_for("2026-09-25") is None
    store = _store(faqs=[])
    autofill.run(store, {"brand": BRAND, "autofill": ON}, NOW)
    assert not [m for m in store.tables["semasa_ideas"] if m["brief"].get("extra_kind") == "nasihat"]


def test_the_nasihat_list_is_whole_references_that_exist_and_each_comes_round_in_turn():
    assert len({r for r, _ in islamic.NASIHAT}) == len(islamic.NASIHAT)
    days = {islamic.ref_for(f"2026-10-{d:02d}")[0] for d in range(1, 29)}
    assert len(days) == len(islamic.NASIHAT)
    assert islamic.ref_for("2026-09-25") != islamic.ref_for("2026-09-26")
    item = islamic.item_for("2026-09-25", fetch=_verse)
    assert item["section"] == "nasihat" and item["open"] is True and item["url"].startswith("quran://")
    assert item["extra"] == "nasihat" and item["ayat_ref"] == islamic.ref_for("2026-09-25")[0]


def test_a_sirah_row_from_the_feed_is_used_once_and_none_means_no_sirah_post(monkeypatch):
    _plain(monkeypatch)
    row = {"id": "w1", "section": "regulatory", "source": "Mufti WP", "title": "Bayan Linnas: pengajaran sirah hijrah Nabi",
           "url": "https://muftiwp.gov.my/sirah-1", "summary": "Pengajaran daripada sirah hijrah Nabi.", "domain": "fatwa",
           "relevant": True, "dismissed": False, "raw": {}, "created_at": "2026-11-20T00:00:00+00:00"}
    other = {**row, "id": "w2", "title": "Notis halal", "url": "https://x/halal", "summary": "Sijil halal."}
    store = _store(faqs=[])
    store.tables["semasa_watch"] = [row, other]
    extras = autofill.DayExtras(store)
    extras._irsyad = []                                  # the Mufti's series is covered by its own tests below
    got = extras._sirah("2026-09-25")
    assert got["id"] == "w1" and got["extra"] == "sirah" and got["open"] is True
    store.tables["semasa_ideas"].append({"source_url": row["url"]})
    assert extras._sirah("2026-09-25") is None, "used once"
    empty = autofill.DayExtras(_store(faqs=[]))
    empty._irsyad = []
    assert empty._sirah("2026-09-25") is None, "an empty feed and no entry: no sirah, nothing from memory"


# -------------------------------------------------------------------------------------------------------- the FAQ post
def test_the_faq_idea_carries_its_kind_its_missing_instrument_and_no_source_url(monkeypatch):
    _plain(monkeypatch)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": ON}, NOW)
    got = _evergreen(store)
    assert got, "an even date makes a FAQ post"
    for m in got:
        assert m["source_url"] is None and m["source_name"] == autofill.FAQ_SOURCE and m["stream"] == "regulab"
        assert m["brief"]["faq_id"] and "watch_id" not in m["brief"]
        assert m["brief"]["instrument_missing"] is (m["brief"]["faq_id"] != "f2")


def test_a_faq_row_is_used_once_across_dates_and_runs(monkeypatch):
    _plain(monkeypatch)
    store = _store()
    settings = {"brand": BRAND, "autofill": ON}
    autofill.run(store, settings, NOW)
    n = len(store.tables["semasa_ideas"])
    autofill.run(store, settings, NOW)
    assert len(store.tables["semasa_ideas"]) == n, "each date already holds its kinds"
    autofill.run(store, settings, datetime(2026, 9, 26, 2, 0, tzinfo=UTC))
    ids = [m["brief"]["faq_id"] for m in _evergreen(store)]
    assert len(ids) == len(set(ids)), "a row is never written twice"


def test_a_history_feed_that_is_down_leaves_its_position_to_the_ordinary_pick(monkeypatch):
    monkeypatch.setattr(history, "events", lambda m, d, get=None: [])
    monkeypatch.setattr(islamic.quran, "fetch", _verse)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True}}, NOW)
    assert not [m for m in store.tables["semasa_ideas"] if m["brief"].get("extra_kind") == "history"]
    assert all(m["brief"]["position"]["slot"] == "13:00" for m in store.tables["semasa_ideas"]), "slot 1 stays for the pick"


def test_evergreen_is_switchable_and_never_goes_to_linkedin(monkeypatch):
    _plain(monkeypatch)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "evergreen": False}}, NOW)
    assert store.tables["semasa_ideas"] == []
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "streams": ["linkedin"], "history": True}}, NOW)
    assert store.tables["semasa_ideas"] == []
    assert autofill.config({"autofill": {"enabled": True}})["evergreen"] is True
    assert autofill.config({"autofill": {"enabled": True, "evergreen": False}})["evergreen"] is False


def test_an_empty_bank_writes_no_faq_post_and_does_not_crash(monkeypatch):
    _plain(monkeypatch)
    store = _store(faqs=[])
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": False, "evergreen": True}}, NOW)
    assert not [m for m in store.tables["semasa_ideas"] if m["brief"].get("extra_kind") == "faq"]


def test_the_writer_is_told_what_each_kind_is_for_and_not_to_invent_an_instrument():
    from semasa import ideas
    for kind, word in (("apply", "HOW TO APPLY"), ("docs", "DOCUMENTS NEEDED"), ("trivia", "TRIVIA")):
        idea = {"stream": "regulab", "source_title": "T", "brief": {"evergreen": kind, "instrument_missing": True}}
        system, user = ideas.build_request(idea, {"ok": False}, {})
        text = system + user
        assert word in text and "not news" in text and "NO instrument" in text
        assert "never write a placeholder" in text and "SAHKAN" not in text
    idea = {"stream": "regulab", "source_title": "T", "brief": {"evergreen": "docs", "instrument_missing": False}}
    assert "NO instrument" not in "".join(ideas.build_request(idea, {"ok": False}, {}))


def test_the_nasihat_writer_never_types_the_verse_and_gives_no_ruling_and_the_sirah_writer_invents_nothing():
    from semasa import ideas
    idea = {"stream": "regulab", "source_title": "T", "source_url": "quran://2:168",
            "source_summary": "Al-Baqarah 2:168. Terjemahan: x", "brief": {"extra_kind": "nasihat", "ayat_ref": "2:168"}}
    system, user = ideas.build_request(idea, ideas.stored_source(idea), {})
    text = system + user
    assert '"ayat": "2:168"' in text and "NEVER type the Arabic" in text and "No ruling, no fatwa" in text
    assert "an ayat of the Quran with its published translation" in text
    idea = {"stream": "regulab", "source_title": "T", "brief": {"extra_kind": "sirah"}}
    text = "".join(ideas.build_request(idea, {"ok": False}, {}))
    assert "SIRAH" in text and "no hadith you were not given" in text


# ---------------------------------------------------------------------- a refused source is never offered again (1 Dec 2026)
def test_history_skips_a_page_the_writer_refused_and_gives_up_after_three_and_avoids_off_limits_events():
    ev = [{"year": 2005, "text": "The Civil Partnership Act comes into effect in the United Kingdom.", "page": "https://w/Civil"},
          {"year": 1971, "text": "During a concert by Frank Zappa the casino burns.", "page": "https://w/Zappa"},
          {"year": 1928, "text": "Fleming notices that a mould kills bacteria, leading to penicillin.", "page": "https://w/Pen"},
          {"year": 1990, "text": "A famous bridge is opened to traffic.", "page": "https://w/Bridge"},
          {"year": 1980, "text": "A railway reaches a coastal town.", "page": "https://w/Rail"},
          {"year": 1970, "text": "A museum opens its doors.", "page": "https://w/Museum"}]
    assert history.choose(ev)["page"] == "https://w/Pen", "off-limits events are not offered at all"
    assert history.choose(ev, {"https://w/Pen"})["page"] == "https://w/Bridge", "the refused page is passed over"
    assert history.choose(ev, {"https://w/Pen", "https://w/Bridge"})["page"] == "https://w/Rail"
    three = {"https://w/Pen", "https://w/Bridge", "https://w/Rail"}
    assert history.choose(ev, three) is None, "three refusals for a date: no history that day, not a loop"


def test_a_refused_history_idea_is_not_written_again_on_the_next_run(monkeypatch):
    """The 1 Dec loop: the writer refused the event, the idea was deleted, nothing remembered it, and the next run drew it again
    (about 100 times in three hours). The tombstone idea_failures leaves is now read."""
    from semasa import db, idea_failures
    _plain(monkeypatch)
    store = _store(faqs=[])
    settings = {"brand": BRAND, "autofill": {**ON, "history": True, "evergreen": False}}
    autofill.run(store, settings, NOW)
    first = [m for m in store.tables["semasa_ideas"] if m["brief"].get("extra_kind") == "history"]
    assert first
    refused = {m["source_url"] for m in first}
    store.tables["semasa_ideas"].clear()                              # the writer refused them and they were deleted
    store.tables[db.SETTINGS] = [{"key": idea_failures.SKIP_KEY, "value": {"keys": sorted(refused)}}]
    autofill.run(store, settings, NOW)
    assert not [m for m in store.tables["semasa_ideas"] if m["source_url"] in refused], "not drawn again"


def test_nasihat_and_faq_and_sirah_also_pass_over_what_was_refused():
    skip = {f"quran://{islamic.ref_for('2026-09-25')[0]}"}
    got = islamic.item_for("2026-09-25", fetch=_verse, skip=skip)
    assert got["ayat_ref"] != islamic.ref_for("2026-09-25")[0] and got["ayat_ref"] in {r for r, _ in islamic.NASIHAT}
    every = {f"quran://{r}" for r, _ in islamic.NASIHAT}
    assert islamic.item_for("2026-09-25", fetch=_verse, skip=every) is None
    from semasa import db, idea_failures
    store = _store()
    store.tables[db.SETTINGS] = [{"key": idea_failures.SKIP_KEY, "value": {"keys": ["faq://f1", "faq://f2"]}}]
    extras = autofill.DayExtras(store)
    got = extras._faq("2026-09-25", ("apply", "docs"))
    assert got is None, "both how-to answers were refused: nothing else of the kind in the bank"


def test_the_history_feed_is_read_once_and_a_failed_read_is_retried_soon(monkeypatch):
    history._CACHE.clear()
    calls = []

    def fake(url, headers=None, timeout=0):
        calls.append(url)

        class R:
            status_code = 200

            def json(self):
                return {"events": [{"year": 1928, "text": "x", "pages": [{"content_urls": {"desktop": {"page": "https://w/P"}}}]}]}
        return R()
    monkeypatch.setattr(history.requests, "get", fake)
    assert history.events(9, 25) and history.events(9, 25) and len(calls) == 1, "kept"
    history._CACHE.clear()


# ------------------------------------------------------------------------- the Mufti's Irsyad al-Hadith series (1 Dec 2026)
PAGE = """
<a href="/ms/artikel/irsyad-al-hadith/6399-irsyad-al-hadith-siri-ke-572-benarkah-nabi-saw-melarang-memakan-ikan">
  IRSYAD AL-HADITH SIRI KE 572: BENARKAH NABI SAW MELARANG MEMAKAN IKAN YANG TIDAK BERSISIK?</a>
<a href="/ms/artikel/irsyad-al-hadith/5985-irsyad-al-hadith-siri-ke-561-penjelasan-riwayat-memakan-secubit-garam">
  <span>IRSYAD AL-HADITH SIRI KE 561: PENJELASAN RIWAYAT MEMAKAN SECUBIT GARAM SEBELUM MAKAN</span></a>
<a href="/ms/artikel/irsyad-al-hadith/6232-irsyad-al-hadith-siri-ke-569-adakah-nabi-dihantar-ke-bani-saad-halimah">
  IRSYAD AL-HADITH SIRI KE 569: ADAKAH NABI DIHANTAR KE PERKAMPUNGAN BANI SA’AD UNTUK DISUSUKAN OLEH HALIMAH AL-SA’DIAH</a>
<a href="/ms/artikel/irsyad-al-hadith/6433-irsyad-al-hadith-siri-ke-573-kefahaman-hadis-satu-dosa">
  IRSYAD AL-HADITH SIRI KE 573: KEFAHAMAN HADIS SATU DOSA SATU TITIK HITAM PADA HATI</a>
<a href="/ms/artikel/irsyad-al-hadith/6399-irsyad-al-hadith-siri-ke-572-benarkah-nabi-saw-melarang-memakan-ikan">dup</a>
<a href="/ms/artikel/irsyad-al-hadith/100-irsyad-al-hadith-siri-ke-9-hukum-solat-sambil-makan">
  IRSYAD AL-HADITH SIRI KE 9: HUKUM SOLAT SAMBIL MAKAN</a>
<a href="/ms/artikel/bayan-linnas/1-bayan">not an entry</a>
"""


def test_the_index_is_parsed_once_per_entry_with_the_series_number_and_a_clean_title():
    found = irsyad.parse(PAGE)
    assert [e["siri"] for e in found] == [572, 561, 569, 573, 9]
    assert found[0]["title"] == "BENARKAH NABI SAW MELARANG MEMAKAN IKAN YANG TIDAK BERSISIK?"
    assert found[0]["url"] == ("https://muftiwp.gov.my/ms/artikel/irsyad-al-hadith/"
                               "6399-irsyad-al-hadith-siri-ke-572-benarkah-nabi-saw-melarang-memakan-ikan")
    assert irsyad.entries(lambda *a, **k: (_ for _ in ()).throw(OSError("down"))) == []


def test_an_entry_is_a_hadith_post_a_sirah_post_or_nothing_by_its_title():
    k = irsyad.kind_of
    assert k("BENARKAH NABI SAW MELARANG MEMAKAN IKAN YANG TIDAK BERSISIK?") == "hadith"
    assert k("PENJELASAN RIWAYAT MEMAKAN SECUBIT GARAM SEBELUM MAKAN") == "hadith"
    assert k("ADAKAH NABI DIHANTAR KE PERKAMPUNGAN BANI SA’AD UNTUK DISUSUKAN OLEH HALIMAH AL-SA’DIAH") == "sirah"
    assert k("KEFAHAMAN HADIS SATU DOSA SATU TITIK HITAM PADA HATI") is None, "not food, health or trade"
    assert k("HUKUM SOLAT SAMBIL MAKAN") is None, "a ruling on prayer is not this brand's to explain"
    assert k("KELEBIHAN MENINGGAL DUNIA HARI JUMAAT TERLEPAS DARIPADA AZAB KUBUR") is None
    assert k("STATUS HADIS MINUM AIR KENCING NABI SAW TERSELAMAT DARIPADA API NERAKA") is None


def test_the_titles_keep_their_honorifics_and_names():
    assert irsyad.tidy("KISAH NABI SAW MERAWAT UMAR AL-KHATTAB DENGAN LEMAK BURUNG UNTA") == \
        "Kisah Nabi SAW merawat Umar al-Khattab dengan lemak burung unta"
    assert irsyad.tidy("Pemahaman terhadap lafaz hadith habbatussauda’") == "Pemahaman terhadap lafaz hadith habbatussauda’"


def test_an_irsyad_item_takes_its_turn_by_date_passes_over_a_refused_page_and_is_the_mufti_page_itself():
    found = irsyad.parse(PAGE)
    a = irsyad.item_for("hadith", "2026-09-25", found)
    b = irsyad.item_for("hadith", "2026-09-26", found)
    assert a["url"] != b["url"] and a["section"] == "hadith" and a["extra"] == "hadith" and a["open"] is True
    assert a["url"].startswith("https://muftiwp.gov.my/ms/artikel/irsyad-al-hadith/")
    assert "Irsyad al-Hadith siri ke-" in a["summary"]
    assert irsyad.item_for("hadith", "2026-09-25", found, {a["url"]})["url"] != a["url"]
    every = {e["url"] for e in found}
    assert irsyad.item_for("hadith", "2026-09-25", found, every) is None
    assert irsyad.item_for("sirah", "2026-09-25", found)["title"].startswith("Adakah Nabi dihantar")


def test_the_odd_dates_nasihat_is_an_ayat_or_a_hadith_in_blocks_of_six_days_and_the_other_stands_in(monkeypatch):
    _plain(monkeypatch)
    found = irsyad.parse(PAGE)
    extras = autofill.DayExtras(_store(faqs=[]))
    extras._irsyad = found
    kinds = {}
    for d in range(1, 29):
        day = f"2026-10-{d:02d}"
        got = extras._nasihat(day)
        kinds[day] = got["section"] if got else None
    assert set(kinds.values()) == {"nasihat", "hadith"}, "both are used in turn"
    extras2 = autofill.DayExtras(_store(faqs=[]))
    extras2._irsyad = []
    only_ayat = {extras2._nasihat(f"2026-10-{d:02d}")["section"] for d in range(1, 29)}
    assert only_ayat == {"nasihat"}, "no hadith entry: the ayat stands in"
    monkeypatch.setattr(islamic.quran, "fetch", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    extras2._irsyad = found
    assert {extras2._nasihat(f"2026-10-{d:02d}")["section"] for d in range(1, 29)} == {"hadith"}, "no verse: the hadith stands in"


def test_a_hadith_idea_reads_the_mufti_page_as_official_and_never_types_the_hadith(monkeypatch):
    from semasa import ideas
    found = irsyad.parse(PAGE)
    item = irsyad.item_for("hadith", "2026-09-25", found)
    store = _store(faqs=[])
    brand = {"regulab": {"slots": ["08:00"]}}
    autofill.write_idea(store, brand, "regulab", item, "2026-09-25", "08:00", None)
    m = store.tables["semasa_ideas"][0]
    assert m["source_url"] == item["url"] and m["brief"]["extra_kind"] == "hadith" and m["brief"]["source_priority"] == "official"
    idea = {"stream": "regulab", "source_title": m["source_title"], "brief": m["brief"]}
    text = "".join(ideas.build_request(idea, {"ok": False}, {}))
    assert "HADITH" in text and "EXACTLY as the page gives it" in text and "Never type a hadith's wording" in text
    assert "no \"hukumnya\"" in text or "hukumnya" in text
