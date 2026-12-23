"""The ws.regulab house poster (Wan, 23 Dec 2026): the carousel's logo, label, title and footer around ONE body, a comparison
table, a numbered list or a flow. Drawn by web/src/lib/cards/housePoster.js in the worker's own Chrome."""

import io
import os

import pytest
from PIL import Image

from semasa import compliance, house_poster, ideas, media_generator
from semasa.slides import SlideError
from tests.test_design import _settings

TABLE = {
    "title": "SCCS dah nilai tiga analog *prostaglandin*",
    "eyebrow": "Serum bulu mata",
    "layout": "table",
    "points": ["Bahan | Kepekatan maksimum dinilai", "DDDE | 0.018%", "MDN | 0.03%", "IPCP | 0.005%"],
}
FLOW = {
    "title": "Skim produk atau skim *premis*?",
    "layout": "flow",
    "points": ["Tiada meja kerusi? | Kategori produk", "Ada meja kerusi? | Kategori premis"],
}


def test_the_layout_is_kept_on_a_slide_and_anything_else_is_dropped():
    assert compliance.normalise_slides([TABLE])[0]["layout"] == "table"
    assert "layout" not in compliance.normalise_slides([{**TABLE, "layout": "pie"}])[0]


@pytest.mark.parametrize(
    "kind,stream,look,want",
    [
        ("poster", "regulab", "teal", True),
        ("poster", "regulab", "hand", True),
        ("poster", "regulab", "neon", False),
        ("poster", "linkedin", "teal", True),
        ("card", "linkedin", "black", True),
        ("poster", "linkedin", "neon", False),
        ("card", "regulab", "teal", False),
        ("", "regulab", "teal", False),
    ],
)
def test_which_artwork_is_drawn_in_the_house_themes(kind, stream, look, want):
    assert house_poster.wants(kind, stream, look) is want


def test_the_writer_is_asked_for_exactly_one_of_the_three_bodies():
    rules = ideas.POSTER_RULES["regulab"]
    for part in ('"table"', '"list"', '"flow"', "Exactly ONE of these three", "never two rows that say the same thing"):
        assert part in rules
    english = ideas.POSTER_RULES["linkedin"]
    assert '"Allowed"' in english and "Boleh" not in english and "Perkara" not in english, "LinkedIn is English only"
    assert "layout" not in ideas.CARD_RULES and "layout" not in ideas.LINKEDIN_CARD_RULES


def test_a_long_citation_is_cut_at_a_word_and_a_short_one_is_left_alone():
    long = "NPRA, Garis Panduan Kawalan Kosmetik di Malaysia, " * 6
    got = house_poster.short_source(long)
    assert len(got) <= house_poster.MAX_SOURCE + 1 and got.endswith("…") and house_poster.short_source("JAKIM") == "JAKIM"


S = _settings()


def _job(slide, look="teal", **meta):
    return {
        "id": "j1",
        "mode": "slides",
        "attempts": 1,
        "meta": {
            "design": "poster",
            "format": "portrait",
            "stream": "regulab",
            "citation": "NPRA",
            "look": look,
            "slides": [slide],
            **meta,
        },
    }


@pytest.fixture
def drawn(monkeypatch):
    seen = {}
    monkeypatch.setattr(media_generator.db, "upload_generated", lambda store, path, data, ct: f"https://cdn/{path}")
    monkeypatch.setattr(media_generator.db, "finish_media", lambda store, rid, **kw: seen.update(kw))
    monkeypatch.setattr(media_generator, "_drop_files", lambda *a, **k: None)
    monkeypatch.setattr(ideas, "load_settings", lambda store: {})
    return seen


def test_the_job_is_drawn_as_the_house_poster_and_the_old_hand_look_with_it(monkeypatch, drawn):
    said = {}
    monkeypatch.setattr(house_poster, "render", lambda slide, **kw: said.update(kw, slide=slide) or b"jpg")
    assert media_generator.process_slides(None, _job(TABLE, look="hand"), S) is True
    assert drawn["status"] == "done" and drawn["model"] == "house-poster" and drawn["meta"]["look"] == "teal"
    assert said["eyebrow"] == "Serum bulu mata" and said["source"] == "NPRA" and said["slide"]["layout"] == "table"
    assert drawn["meta"]["count"] == 1 and not drawn["meta"]["closing_logo"]


def test_an_event_poster_keeps_its_own_design(monkeypatch, drawn):
    monkeypatch.setattr(house_poster, "render", lambda *a, **k: pytest.fail("an event's date and venue have no room here"))
    monkeypatch.setattr("semasa.studio_cards.render", lambda items, **kw: [b"old"])
    monkeypatch.setattr(media_generator, "_canva_ready", lambda store: False)
    monkeypatch.setattr("semasa.illustrated.wants", lambda *a: False)
    monkeypatch.setattr("semasa.stickers.ensure", lambda *a, **k: None)
    monkeypatch.setattr("semasa.stickers.on_slides", lambda pics, s: pics)
    monkeypatch.setattr("semasa.cards_library.mascots", lambda store: [])
    media_generator.process_slides(None, _job({**TABLE, "note": "Sabtu 4 Jan 2027 | KL"}), S)
    assert drawn["model"] == "studio-teal"


DECK = [
    {"title": "Is it still *cosmetic*?", "points": []},
    {"title": "What was assessed", "points": ["One fact", "Another"]},
    TABLE,
    {"title": "Check the ingredient first", "points": []},
]


def test_a_linkedin_carousel_is_a_cover_numbered_pages_and_the_takeaway(monkeypatch):
    seen = []
    monkeypatch.setattr(house_poster, "draw", lambda pages: seen.extend(pages) or [b"x"] * len(pages))
    house_poster.render_deck(DECK, look="green", eyebrow="Cosmetic science", source="SCCS")
    kinds = [(o["kind"], o.get("n"), o["pager"], o.get("source", "")) for _s, o in seen]
    assert kinds == [
        ("cover", None, [1, 4], ""),
        ("page", 1, [2, 4], ""),
        ("page", 1, [3, 4], ""),
        ("last", None, [4, 4], "SCCS"),
    ]
    assert {o["theme"] for _s, o in seen} == {"green"} and {o["stream"] for _s, o in seen} == {"linkedin"}


def test_a_last_slide_that_still_carries_facts_is_drawn_as_a_page_with_them(monkeypatch):
    seen = []
    monkeypatch.setattr(house_poster, "draw", lambda pages: seen.extend(pages) or [b"x"] * len(pages))
    house_poster.render_deck([*DECK[:2], {"title": "Last", "points": ["a", "b"]}], source="SCCS")
    assert seen[-1][1]["kind"] == "page" and seen[-1][1]["source"] == "SCCS"


def test_a_linkedin_carousel_job_is_drawn_in_its_theme(monkeypatch, drawn):
    monkeypatch.setattr(house_poster, "render_deck", lambda words, **kw: [b"p"] * len(words))
    job = _job(TABLE, look="black", stream="linkedin")
    job["meta"].update(design="", slides=DECK)
    assert media_generator.process_slides(None, job, S) is True
    assert drawn["model"] == "house-poster" and drawn["meta"]["count"] == 4 and drawn["meta"]["look"] == "black"
    assert not drawn["meta"]["closing_logo"], "no ws.regulab follow card on LinkedIn"


# --- the real drawing (needs a browser: SEMASA_CHROME=/path/to/chrome) ---------------------------
browser = pytest.mark.skipif(not os.environ.get("SEMASA_CHROME"), reason="set SEMASA_CHROME to draw in a real browser")


@browser
@pytest.mark.parametrize(
    "slide",
    [
        TABLE,
        FLOW,
        {**FLOW, "layout": "list", "points": ["Satu | Klausa 5", "Dua", "Tiga"]},
        {**FLOW, "points": ["Beli token | dulu", "Hantar", "Bayar"]},
    ],
)
def test_each_body_is_drawn_whole_over_the_footer_band(slide):
    pic = Image.open(io.BytesIO(house_poster.render(slide, source="NPRA, DRGD Edisi Ketiga"))).convert("RGB")
    assert pic.size == house_poster.SIZE
    r, g, b = pic.getpixel((540, 1345))
    assert r < 20 and abs(g - 128) < 12 and abs(b - 128) < 12  # the carousel's own teal band
    assert min(pic.crop((60, 52, 342, 95)).convert("L").getextrema()) < 90  # the logo, top left


@browser
def test_words_that_cannot_fit_are_refused_not_cut():
    wall = " ".join(["panjang"] * 45)
    with pytest.raises(SlideError, match="more words than it can hold"):
        house_poster.render({**TABLE, "layout": "list", "points": [f"{wall} | {wall}"] * 5})


@browser
@pytest.mark.parametrize("theme,rgb", [("teal", (0, 88, 92)), ("green", (6, 67, 41)), ("black", (18, 33, 28))])
def test_the_linkedin_set_is_drawn_in_each_theme_with_no_ws_regulab_mark(theme, rgb):
    pics = [Image.open(io.BytesIO(b)).convert("RGB") for b in house_poster.render_deck(DECK, look=theme, source="SCCS")]
    assert len(pics) == 4 and {p.size for p in pics} == {house_poster.SIZE}
    assert all(abs(a - b) < 12 for a, b in zip(pics[0].getpixel((540, 900)), rgb, strict=True)), "the cover's own veil"
    assert max(p.getpixel((40, 1320))[0] for p in pics) < 20, "the band's left end is empty: only the centred name and mark"
