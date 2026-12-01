"""Evergreen posts (Wan, 1 Dec 2026: "buang isu semasa, tambah trivia, sejarah, cara nak apply/mohon, dokumen apa yang perlu"):
one history fact and one FAQ post (how to apply, documents needed, trivia) for every date, from Wan's FAQ bank."""

from datetime import UTC, datetime

from fakestore import FakeStore

from semasa import autofill, evergreen, history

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


# --------------------------------------------------------------------------------------------------------- the run
def _feed(month, day, get=None):
    return [{"year": 1928, "text": "Alexander Fleming notices that a mould kills bacteria, leading to penicillin.",
             "page": "https://en.wikipedia.org/wiki/Penicillin"}]


def test_a_date_gets_its_history_fact_first_then_one_faq_post_and_then_the_ordinary_pick(monkeypatch):
    monkeypatch.setattr(history, "events", _feed)
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True}}, NOW)
    made = store.tables["semasa_ideas"]
    by_date = {}
    for m in made:
        by_date.setdefault(m["brief"]["position"]["date"], []).append(m)
    for date, rows in by_date.items():
        assert rows[0]["brief"].get("history_date") == date and rows[0]["brief"]["position"]["slot"] == "08:00"
        assert rows[1]["brief"].get("evergreen") in evergreen.KINDS and rows[1]["brief"]["position"]["slot"] == "13:00"
        assert rows[1]["brief"]["evergreen_date"] == date
        assert len(rows) == 2, "no official item exists, so the third slot stays a gap"
    assert set(by_date) == {"2026-09-25", "2026-09-26"}


def test_the_faq_idea_carries_its_kind_its_missing_instrument_and_no_source_url():
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": ON}, NOW)
    got = _evergreen(store)
    assert len(got) == 2
    for m in got:
        assert m["source_url"] is None and m["source_name"] == autofill.FAQ_SOURCE and m["stream"] == "regulab"
        assert m["brief"]["faq_id"] and "watch_id" not in m["brief"]
        assert m["brief"]["instrument_missing"] is (m["brief"]["faq_id"] != "f2")


def test_a_faq_row_is_used_once_across_dates_and_runs():
    store = _store()
    settings = {"brand": BRAND, "autofill": ON}
    autofill.run(store, settings, NOW)
    first = {m["brief"]["faq_id"] for m in _evergreen(store)}
    assert len(first) == 2
    autofill.run(store, settings, NOW)
    assert len(_evergreen(store)) == 2, "each date already has its FAQ post"
    later = datetime(2026, 9, 26, 2, 0, tzinfo=UTC)
    autofill.run(store, settings, later)
    ids = [m["brief"]["faq_id"] for m in _evergreen(store)]
    assert len(ids) == len(set(ids)), "a row is never written twice"


def test_a_history_feed_that_is_down_leaves_the_slot_to_the_faq_post(monkeypatch):
    monkeypatch.setattr(history, "events", lambda m, d, get=None: [])
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "history": True}}, NOW)
    got = store.tables["semasa_ideas"]
    assert [m["brief"]["position"]["slot"] for m in got] == ["08:00", "08:00"]
    assert all(m["brief"].get("evergreen") for m in got)


def test_evergreen_is_switchable_and_never_goes_to_linkedin():
    store = _store()
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "evergreen": False}}, NOW)
    assert store.tables["semasa_ideas"] == []
    autofill.run(store, {"brand": BRAND, "autofill": {**ON, "streams": ["linkedin"]}}, NOW)
    assert store.tables["semasa_ideas"] == []
    assert autofill.config({"autofill": {"enabled": True}})["evergreen"] is True
    assert autofill.config({"autofill": {"enabled": True, "evergreen": False}})["evergreen"] is False


def test_an_empty_bank_writes_nothing_and_does_not_crash():
    store = _store(faqs=[])
    autofill.run(store, {"brand": BRAND, "autofill": ON}, NOW)
    assert store.tables["semasa_ideas"] == []


def test_the_writer_is_told_what_each_kind_is_for_and_not_to_invent_an_instrument():
    from semasa import ideas
    for kind, word in (("apply", "HOW TO APPLY"), ("docs", "DOCUMENTS NEEDED"), ("trivia", "TRIVIA")):
        idea = {"stream": "regulab", "source_title": "T", "brief": {"evergreen": kind, "instrument_missing": True}}
        system, user = ideas.build_request(idea, {"ok": False}, {})
        text = system + user
        assert word in text and "not news" in text and "NO instrument" in text and "SAHKAN" in text
    idea = {"stream": "regulab", "source_title": "T", "brief": {"evergreen": "docs", "instrument_missing": False}}
    assert "NO instrument" not in "".join(ideas.build_request(idea, {"ok": False}, {}))
