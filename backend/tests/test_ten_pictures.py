"""A ws.regulab carousel never passes 10 pictures (Wan, 24 Dec 2026: "Build the 10-page rule"): the 27 Dec carousel had 11, and
Facebook and Threads take 10. The comic, the charts and a long page split in two are all counted, neighbouring pages are
joined with no word lost, and a set still over is flagged before Approve."""

from __future__ import annotations

import pytest
from test_canva_verse import VERSE, _draw
from test_enrich import FLOW, HEAT, LLM, _store

from semasa import canva_render as cr
from semasa import carousel, compliance, enrich, preflight, publisher

COVER, END = {"title": "Tajuk ringkas", "points": []}, {"title": "Penutup", "points": []}
HEAT_PAGE = {"title": "Boleh atau tidak?", "lead": "Tiga jenis produk.", "note": "Boleh dijual | Tidak boleh",
             "points": HEAT["points"]}
FLOW_PAGE = {"title": "Apa perlu buat sekarang?", "lead": "Semak label dulu.", "note": "Siap.", "points": FLOW["points"]}


def _page(n, lead=""):
    return {"title": f"Perkara {n}", "lead": lead or f"Ayat biasa {n}.", "points": []}


def _set(pages, charts=True):
    return [COVER, *[_page(n) for n in range(1, pages + 1)], *([HEAT_PAGE, FLOW_PAGE] if charts else []), END]


def _words(plan):
    return " ".join(v for k, v in plan.text.items() if k.endswith(("_title", "_body")))


def test_one_number_says_what_facebook_and_threads_take():
    assert compliance.MAX_PICTURES == 10
    assert preflight.LIMITS["facebook"]["images"] == preflight.LIMITS["threads"]["images"] == compliance.MAX_PICTURES


def test_six_pages_two_charts_and_a_comic_come_down_to_ten_with_no_word_lost(monkeypatch):
    got, plan, meta = _draw(monkeypatch, _set(6), comics=["comic 1"])
    assert len(got) == 10 and got[1] == "comic 1" and got[-1] == "follow 9 of 10", meta
    assert plan.pages == ["cover", "p1", "p2", "p3", "p4", "p5", "heat", "flow"]
    assert plan.text["cover_pager"] == "01 / 10" and plan.text["flow_pager"] == "09 / 10"
    assert all(f"Perkara {n}" in _words(plan) and f"Ayat biasa {n}." in _words(plan) for n in range(1, 7))


def test_a_set_of_ten_is_left_as_written(monkeypatch):
    got, plan, _ = _draw(monkeypatch, _set(5), comics=["comic 1"])
    assert len(got) == 10 and [plan.text[f"p{n}_title"] for n in range(1, 6)] == [f"Perkara {n}" for n in range(1, 6)]


def test_an_ayat_page_counts_too(monkeypatch):
    deck = _set(6)
    deck.insert(3, VERSE)
    got, plan, meta = _draw(monkeypatch, deck, comics=["comic 1"])
    assert len(got) == 10 and got.count("verse 112:1") == 1, meta
    assert plan.text["cover_pager"] == "01 / 10"


def test_a_long_page_is_not_split_past_ten_pictures():
    long = " ".join(f"Ayat nombor {n} menerangkan satu syarat yang perlu dipatuhi oleh pengilang." for n in range(1, 5))
    deck = [COVER, _page(1, long), *[_page(n) for n in range(2, 6)], HEAT_PAGE, FLOW_PAGE, END]
    full = cr.plan(deck, look="teal", eyebrow="", citation="", sumber=False, strict=False, inserted=1, appended=1)
    assert cr.settle(full).pages.count("p6") == 0 and full.text["cover_pager"] == "01 / 10"
    room = cr.plan([COVER, _page(1, long), _page(2), END], look="teal", eyebrow="", citation="", sumber=False, strict=False,
                   inserted=1, appended=1)
    assert "p3" in cr.settle(room).pages, "with room to spare it still runs on to a second page"


def test_a_chart_is_never_folded_into_another_slide():
    assert carousel.join(_page(1), HEAT_PAGE) is None and carousel.join(FLOW_PAGE, _page(1)) is None
    out, joined = carousel.compact(_set(8), "regulab", 9)
    assert joined == 3 and HEAT_PAGE in out and FLOW_PAGE in out and len(out) == 9


@pytest.mark.parametrize("slides, comics, most", [(_set(3), 1, 9), (_set(3), 0, 10),
                                                  ([COVER, _page(1), {**END, "points": ["a"]}], 1, 8)])
def test_how_many_slides_may_be_written(slides, comics, most):
    assert carousel.written_most(slides, comics) == most


def test_charts_added_to_a_finished_draft_never_take_it_past_ten():
    slides = [*[_page(n) for n in range(0, 7)], END]            # a cover, six pages and the closing line
    store = _store(slides=slides)
    res = enrich.run(store, llm=LLM({"heat": HEAT, "flow": FLOW}))
    assert res["done"] == 1, res
    post = store.tables["semasa_posts"][0]
    assert len(post["slides"]) == 9 and [cr.kind_of(s) for s in post["slides"]][-3:-1] == ["heat", "flow"]
    said = " ".join(compliance.slide_text(s) for s in post["slides"])
    assert all(f"Ayat biasa {n}." in said for n in range(0, 7)) and post["versions"][-1]["slides"] == slides


def test_a_draft_that_cannot_be_joined_down_keeps_its_slides():
    slides = [COVER, *[{**_page(n), "template": "g_steps"} for n in range(1, 8)], END]        # numbered panels are never joined
    store = _store(slides=slides)
    res = enrich.run(store, llm=LLM({"heat": HEAT, "flow": FLOW}))
    assert res["failed"] == 1 and "10" in res["lines"][0] and store.tables["semasa_posts"][0]["slides"] == slides


def _flags(pictures, stream="regulab"):
    urls = [f"https://x/{n}.jpg" for n in range(pictures)]
    media = {"mode": "slides", "type": "image", "meta": {"slides": [], "slide_urls": urls}}
    post = {"stream": stream, "slides": [], "text": {}, "media": [publisher.scan_entry(media)]}
    return [f for f in compliance.scan(post) if f["where"] == "Pictures"]


def test_the_approval_check_warns_over_ten_pictures():
    assert _flags(10) == [] and _flags(11, "linkedin") == []
    assert _flags(11) == [{"hard": False, "where": "Pictures",
                           "msg": "11 pictures, and Facebook and Threads take 10 at most. "
                                  "Take a slide out and draw them again (Jana slaid)."}]


