"""The heatmap, flow chart and comic page added to a draft carousel written before they were asked for (Wan, 17 Dec 2026:
"Merge, add to existing", after "tambah komik page 2, dan flowchart (create soalan dan tindakan sendiri dari context), tambah
heatmap (create sendiri jadual 3 jalur)")."""

from __future__ import annotations

import json

from fakestore import FakeStore

from semasa import canva_render, db, enrich

SLIDES = [{"title": "3 perubahan bahan kosmetik", "lead": "Pekeliling NPRA Bil 1/2026.", "points": []},
          {"title": "Miconazole", "lead": "Tidak dibenarkan sejak 19 Jan 2026.", "points": []},
          {"title": "4-MBC", "lead": "Di pasaran sehingga 17 Nov 2028.", "points": []},
          {"title": "SUMBER", "note": "Semak INCI.", "points": []}]
CAPTION = "NPRA umum tiga perubahan. Miconazole dilarang sejak 19 Jan 2026; 4-MBC hingga 17 Nov 2028."
HEAT = {"title": "Boleh dijual atau tidak?", "lead": "Produk bernotifikasi yang mengandungi bahan ini.",
        "points": ["Perkara | Sekarang | Selepas 2026 | Selepas 2028",
                   "Miconazole | Tidak dibenarkan | Tidak dibenarkan | Tidak dibenarkan",
                   "4-MBC | Boleh di pasaran | Boleh di pasaran | Boleh hingga Nov",
                   "Produk lain | Boleh di pasaran | Boleh di pasaran | Boleh di pasaran"],
        "note": "Boleh di pasaran | Tidak dibenarkan"}
FLOW = {"title": "anything", "lead": "Semak senarai INCI setiap produk", "note": "Tiada satu pun? Tiada perubahan.",
        "points": ["Ada miconazole? | Keluarkan dari pasaran.", "Ada 4-MBC? | Rancang formula baharu.",
                   "Tiada kedua-duanya? | Tiada tindakan."]}


class LLM:
    configured = True

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def chat_json(self, system, user, **kw):
        self.asked.append(json.loads(user))
        return self.answer


def _store(slides=SLIDES, meta=None, status="draft"):
    post = {"id": "p1", "stream": "regulab", "status": status, "date": "2026-12-20", "slot": "09:00", "idea_id": "i1",
            "media_ids": ["m1"], "slides": slides, "lang": "bm", "hook": "3 perubahan", "citation": "NPRA, Pekeliling Bil 1/2026",
            "text": {"bm": {"instagram": CAPTION, "facebook": CAPTION, "threads": CAPTION}}, "flags": [], "versions": [],
            "decisions": []}
    media = {"id": "m1", "post_id": "p1", "mode": "slides", "status": "done", "type": "image",
             "meta": {"look": "teal", "slides": slides, "slide_urls": ["https://x/old.jpg"], **(meta or {})}}
    idea = {"id": "i1", "stream": "regulab", "created_by": "u", "brief": {"format": "carousel", "look": "teal"}}
    return FakeStore(semasa_posts=[post], media_generations=[media], semasa_ideas=[idea], semasa_settings=[], semasa_log=[])


def test_a_draft_gets_a_heatmap_a_flow_chart_and_a_comic_page_before_its_sumber_page():
    store = _store()
    llm = LLM({"heat": HEAT, "flow": FLOW})
    res = enrich.run(store, llm=llm)
    assert res["done"] == 1 and "heat, flow, comic" in res["lines"][0]
    assert llm.asked[0]["want"] == ["heat", "flow"] and llm.asked[0]["caption"] == CAPTION
    post = store.tables["semasa_posts"][0]
    kinds = [canva_render.kind_of(s) for s in post["slides"]]
    assert kinds[-3:-1] == ["heat", "flow"] and post["slides"][-1]["title"] == "SUMBER" and len(post["slides"]) == 6
    assert post["slides"][-2]["title"] == enrich.FLOW_TITLE                       # the template's flow page, whatever came back
    assert post["status"] == "draft" and post["text"]["bm"]["instagram"] == CAPTION       # status and caption untouched
    assert post["versions"][-1]["slides"] == SLIDES and post["decisions"][-1]["action"] == "enriched"
    comic = next(m for m in store.tables["media_generations"] if (m["meta"] or {}).get("design") == "comic")
    carousel = next(m for m in store.tables["media_generations"] if m["id"] == "m1")
    assert comic["meta"]["carousel_page"] is True and comic["status"] == "pending"
    assert carousel["meta"]["comic_page_job"] == comic["id"] and carousel["meta"]["slides"] == post["slides"]
    assert carousel["meta"]["slide_urls"] == ["https://x/old.jpg"]                # the artwork waits for the Canva redraw


def test_a_page_that_brings_in_a_figure_the_draft_never_had_is_refused_and_nothing_changes():
    store = _store()
    bad = {**HEAT, "points": [*HEAT["points"][:3], "Produk lain | Had 5% | Boleh di pasaran | Boleh di pasaran"]}
    res = enrich.run(store, llm=LLM({"heat": bad, "flow": FLOW}))
    assert res["failed"] == 1 and "heat page was refused" in res["lines"][0]
    assert store.tables["semasa_posts"][0]["slides"] == SLIDES
    assert len(store.tables["media_generations"]) == 1                           # no comic queued for a set left as it was


def test_a_page_of_the_wrong_shape_is_refused():
    store = _store()
    res = enrich.run(store, llm=LLM({"heat": {**HEAT, "points": HEAT["points"][:3]}, "flow": FLOW}))
    assert res["failed"] == 1 and store.tables["semasa_posts"][0]["slides"] == SLIDES


def test_a_draft_that_already_has_both_charts_and_a_comic_is_left_alone():
    have = [SLIDES[0], SLIDES[1], HEAT, {**FLOW, "title": enrich.FLOW_TITLE}, SLIDES[-1]]
    store = _store(slides=have, meta={"comic_page_job": "c0"})
    llm = LLM({})
    res = enrich.run(store, llm=llm)
    assert res["lines"][0].endswith("nothing missing") and llm.asked == []
    assert len(store.tables["media_generations"]) == 1


def test_an_existing_comic_page_is_kept_and_only_the_charts_are_written():
    store = _store(meta={"comic_page_job": "c0"})
    res = enrich.run(store, llm=LLM({"heat": HEAT, "flow": FLOW}))
    assert res["lines"][0].endswith("heat, flow")
    assert store.tables["media_generations"][0]["meta"]["comic_page_job"] == "c0" and len(store.tables["media_generations"]) == 1


def test_only_drafts_and_never_a_single_card():
    approved = _store(status="approved")
    assert enrich.candidates(approved) == [] and enrich.candidates(approved, {"p1"}) == []
    card = _store(meta={"design": "card"})
    assert enrich.candidates(card) == []


def test_a_dry_run_lists_what_each_draft_lacks_and_asks_no_writer():
    store = _store()
    res = enrich.run(store, dry=True, llm=LLM({}))
    assert res["lines"] == ["2026-12-20 p1: would add heat, flow, comic"]
    assert store.tables["semasa_posts"][0]["slides"] == SLIDES and db.MEDIA == "media_generations"


def test_one_try_per_model_and_a_carousel_job_left_behind_is_brought_into_step():
    store = _store()
    llm = LLM({"heat": HEAT, "flow": FLOW})
    llm.kw = []
    llm.chat_json = lambda system, user, **kw: (llm.kw.append(kw), {"heat": HEAT, "flow": FLOW})[1]
    enrich.run(store, llm=llm)
    assert llm.kw[0]["retries"] == 0
    # a run stopped after writing the post but before its carousel job: the next run copies the post's pages to the job
    done = store.tables["semasa_posts"][0]["slides"]
    store.tables["media_generations"][0]["meta"]["slides"] = SLIDES
    res = enrich.run(store, llm=LLM({}))
    assert res["lines"][0].endswith("nothing missing") and store.tables["media_generations"][0]["meta"]["slides"] == done


# --- plain words for drafts already written (Wan, 17 Dec 2026: "Yes rewrite drafts") ---------------------------------------

def test_plain_rewrite_takes_each_page_that_keeps_its_facts_and_keeps_the_rest_as_it_was(monkeypatch):
    from semasa import ideas
    store = _store()
    seen = {}
    monkeypatch.setattr(ideas, "revise_one", lambda st, llm, post, settings: seen.update(note=post["revise_note"]))
    plain = [{"title": "3 perubahan kosmetik", "lead": "NPRA ubah tiga perkara, Pekeliling NPRA Bil 1/2026."},
             {"title": "Miconazole", "lead": "Mulai 19 Jan 2026, miconazole tak boleh ada dalam kosmetik."},
             {"title": "4-MBC", "lead": "Produk ada 4-MBC boleh dijual sampai 17 Nov 2030."},           # a new figure
             {"title": "SUMBER", "note": "Semak INCI produk korang."}]
    llm = LLM({"slides": plain})
    res = enrich.run_plain(store, llm=llm)
    assert seen["note"] == enrich.PLAIN_NOTE and res["done"] == 1
    assert [p["kind"] for p in llm.asked[0]["slides"]] == ["cover", "point", "point", "end"]
    post = store.tables["semasa_posts"][0]
    assert post["slides"][1]["lead"].startswith("Mulai 19 Jan 2026")
    assert post["slides"][2] == SLIDES[2]                                  # 2030 was never in the draft: page kept as it was
    assert post["slides"][3]["note"] == "Semak INCI produk korang."
    assert [x["title"] for x in post["slides"]] == [x["title"] for x in SLIDES]      # titles never rewritten
    assert post["versions"][-1]["slides"] == SLIDES and post["status"] == "draft"
    assert store.tables["media_generations"][0]["meta"]["slides"] == post["slides"]
    assert store.tables["media_generations"][0]["meta"]["undrawn"] is True     # the pictures still carry the old words
    assert "3 of 4 pages" in res["lines"][0]


def test_plain_rewrite_refuses_a_page_that_loses_a_name_or_its_shape():
    old = {"title": "Boleh dijual atau tidak?", "lead": "x", "points": HEAT["points"], "note": "a | b"}
    lost = {**old, "lead": "Semak produk.", "points": ["Perkara | Sekarang | Selepas 2026 | Selepas 2028", *HEAT["points"][1:]]}
    assert enrich.plain_page(old, {**old, "points": HEAT["points"][:3]}, "heat") == old              # a row gone
    assert enrich.plain_page(old, {**old, "points": ["Item | a | b | c", *HEAT["points"][1:]]}, "heat") == old   # no Perkara
    named = {"title": "Pekeliling", "lead": "NPRA kata begitu.", "points": []}
    assert enrich.plain_page(named, {"title": "Pekeliling", "lead": "Mereka kata begitu."}, "point") == named
    assert enrich.plain_page(old, lost, "heat")["lead"] == "Semak produk."


def test_plain_rewrite_refuses_a_heat_cell_whose_colour_would_change():
    rows = ["Perkara | Jika patuh | Jika langgar", "Permohonan halal | Syarat dipenuhi | Risiko ditolak",
            "Lesen perniagaan | Wajib lengkap | Tidak memadai"]
    old = {"title": "Akibat", "lead": "x", "points": rows}
    flipped = [*rows[:1], "Permohonan halal | Syarat dipenuhi | Boleh ditolak", rows[2]]
    assert enrich.plain_page(old, {**old, "points": flipped}, "heat") == old                     # neutral -> green
    soft = [*rows[:2], "Lesen perniagaan | Wajib lengkap | Belum tentu"]
    assert enrich.plain_page(old, {**old, "points": soft}, "heat") == old                        # red -> neutral
    same = [*rows[:2], "Lesen perniagaan | Wajib lengkap | Tak cukup"]
    assert enrich.plain_page(old, {**old, "points": same}, "heat")["points"] == same             # red stays red


def test_a_caption_the_writer_cannot_rewrite_leaves_the_post_free_and_the_pages_are_still_tried(monkeypatch):
    from semasa import ideas

    def refuse(st, llm, post, settings):
        raise ideas.IdeaError("the writer did not answer")
    monkeypatch.setattr(ideas, "revise_one", refuse)
    store = _store()
    res = enrich.run_plain(store, llm=LLM({"slides": []}))
    post = store.tables["semasa_posts"][0]
    assert post["revise_state"] is None and "caption kept" in res["lines"][0] and "pages kept" in res["lines"][0]
