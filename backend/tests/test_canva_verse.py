"""An ayat al-Quran in a Canva carousel (23 Dec 2026): Canva has no page for one and printed the slide without its verse, so
Semasa draws that page and puts it back in its own place; what cannot be drawn sends the whole set to Semasa's own renderer."""

from __future__ import annotations

import io

import pytest
from fakestore import FakeStore
from PIL import Image

from semasa import canva_render as cr
from semasa import media_generator as mg
from semasa import slides as sl

VERSE = {"title": "Peringatan", "points": [], "ayat": "112:1", "ayat_label": "Al-Ikhlas 112:1",
         "ayat_ed": "ms.basmeih@alquran.cloud",
         "ayat_ar": "قُلْ هُوَ ٱللَّهُ أَحَدٌ", "ayat_tr": "Katakanlah: (Tuhanku) ialah Allah Yang Maha Esa."}


def _page(n):
    return {"title": f"Perkara {n}", "lead": f"Ayat biasa {n}.", "points": []}


COVER, END = {"title": "Tajuk ringkas", "points": []}, {"title": "Penutup", "points": []}


def _draw(monkeypatch, written, comics=(), kind=""):
    """canva_carousel with a stand-in Canva that hands back one marked picture per page: (the set, its plan, meta)."""
    seen = {}
    monkeypatch.setattr("semasa.stickers.ensure", lambda *a, **k: None)
    monkeypatch.setattr(cr, "Canva", lambda store: object())
    monkeypatch.setattr(cr, "render", lambda canva, plan, **k: seen.update(plan=plan) or [f"canva {x}" for x in plan.pages])
    monkeypatch.setattr(mg, "verse_page", lambda s, look, stream: f"verse {s['ayat']}")
    monkeypatch.setattr("semasa.carousel.follow_jpeg", lambda i, n: f"follow {i} of {n}")
    meta = {"citation": "", "stream": "regulab"}
    got = mg.canva_carousel(FakeStore(), None, {"id": "r1", "meta": {}}, meta, written, "teal", "FATWA", None,
                            list(comics), None, kind)
    return got, seen.get("plan"), meta


@pytest.mark.parametrize("written, want", [
    ([COVER, VERSE, _page(1), _page(2), END], ["canva cover", "verse 112:1", "canva p1", "canva p2", "follow 4 of 5"]),
    ([COVER, _page(1), _page(2), VERSE, _page(3), END],
     ["canva cover", "canva p1", "canva p2", "verse 112:1", "canva p3", "follow 5 of 6"]),
    ([COVER, _page(1), _page(2), VERSE], ["canva cover", "canva p1", "canva p2", "verse 112:1", "follow 4 of 5"]),
])
def test_the_verse_page_is_put_back_after_the_slide_written_before_it(monkeypatch, written, want):
    got, plan, meta = _draw(monkeypatch, written)
    assert got == want and meta["canva"]["verses"] == 1 and "canva_fallback" not in meta
    count = [plan.text[f"{k}_pager"] for k in plan.pages]
    assert count == [f"{i:02d} / {len(want):02d}" for i, x in enumerate(want, 1) if x.startswith("canva")]
    assert not any("Peringatan" in v for v in plan.text.values()), "Canva is never given the verse slide"


def test_a_comic_stays_after_the_cover_and_before_a_verse_on_slide_two(monkeypatch):
    got, plan, _ = _draw(monkeypatch, [COVER, VERSE, _page(1), END], comics=["comic 1", "comic 2"])
    assert got == ["canva cover", "comic 1", "comic 2", "verse 112:1", "canva p1", "follow 5 of 6"]
    assert plan.text["cover_pager"] == "01 / 06" and plan.text["p1_pager"] == "05 / 06"


def test_a_set_without_a_verse_is_drawn_as_before(monkeypatch):
    got, plan, meta = _draw(monkeypatch, [COVER, _page(1), _page(2), END], comics=["comic 1"])
    assert got == ["canva cover", "comic 1", "canva p1", "canva p2", "follow 4 of 5"] and "verses" not in meta["canva"]
    assert plan.text["p1_pager"] == "03 / 05"


def test_a_verse_on_the_cover_or_alone_on_a_card_goes_to_semasas_renderer(monkeypatch):
    got, _, meta = _draw(monkeypatch, [VERSE, _page(1), _page(2), END])
    assert got == [] and "ayat al-Quran" in meta["canva_fallback"]
    got, _, meta = _draw(monkeypatch, [VERSE], kind="card")
    assert got == [] and "ayat al-Quran" in meta["canva_fallback"]


def test_a_verse_that_cannot_be_drawn_never_reaches_canva(monkeypatch):
    def refuse(*a, **k):
        raise sl.SlideError("slide 1 (q_ayat): this verse is too long for one card")
    monkeypatch.setattr("semasa.stickers.ensure", lambda *a, **k: None)
    monkeypatch.setattr(cr, "render", lambda *a, **k: pytest.fail("Canva drew a set whose verse is missing"))
    monkeypatch.setattr(mg, "verse_page", refuse)
    meta = {"citation": "", "stream": "regulab"}
    got = mg.canva_carousel(FakeStore(), None, {"id": "r1", "meta": {}}, meta, [COVER, VERSE, _page(1), END],
                            "teal", "", None, [])
    assert got == [] and "too long" in meta["canva_fallback"] and "canva" not in meta


def test_the_verse_page_is_square_with_the_set_footer(monkeypatch):
    from semasa import house_frame, studio_cards
    seen = {}

    def card(items, **k):
        seen.update(items=items, **k)
        buf = io.BytesIO()
        Image.new("RGB", k["size"], (250, 246, 236)).save(buf, "JPEG")
        return [buf.getvalue()]
    monkeypatch.setattr(studio_cards, "render", card)
    page = Image.open(io.BytesIO(mg.verse_page(VERSE, "black", "regulab")))
    assert page.size == (1080, 1080) and seen["items"] == [VERSE] and seen["look"] == "black"
    assert seen["size"] == (1080, 1080 - house_frame.FOOT_H), "the card ends where the footer starts: nothing of it is covered"
    assert abs(page.getpixel((700, 1060))[1] - house_frame.FOOT_FILL[1]) < 12 and page.getpixel((540, 500))[0] > 230


def test_a_long_page_that_runs_on_to_a_second_one_never_costs_the_set_a_page(monkeypatch):
    """24 Dec 2026: the places were counted before the long page was split, so the last page was left out of the pictures."""
    long = " ".join(f"Ayat nombor {n} menerangkan satu syarat yang perlu dipatuhi oleh pengilang." for n in range(1, 5))
    got, plan, meta = _draw(monkeypatch, [COVER, {**_page(1), "lead": long}, VERSE, _page(2), END], comics=["comic 1"])
    assert got == ["canva cover", "comic 1", "canva p1", "canva p2", "verse 112:1", "canva p3", "follow 6 of 7"], meta
    assert plan.text["p3_title"] == "Perkara 2" and plan.text["p3_pager"] == "06 / 07"
