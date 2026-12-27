"""A table page's colours and its key say the same thing (Wan, 27 Dec 2026: "Colour all four"): "Wajib" is amber, and a colour no
cell has is not explained under the table. One page of a waiting post can be drawn again with every other picture kept."""

import io

import pytest
from PIL import Image
from test_canva_render import CITE, DECK
from test_grid_covers import NOW, bucket  # noqa: F401 - the fixture
from test_rerender import BASE, SENT_TWO, Zernio, _post, _slides, _store

from semasa import canva_render as cr
from semasa import rerender

MUSTS = {"title": "Semak label", "lead": "Tiga perkara.", "points": [
    "Perkara | Apa | Contoh | Status", "Media | Sumber | Tenusu | Wajib dedah", "Nama | Label | Lembu | Wajib cetak",
    "Ayat | Inggeris | Tepat | Wajib ada"]}


def _table(note=None, last="Tiada", **change):
    rows = ["Perkara | A | B | C", "Satu | Sama | Sama | Sama", "Dua | Sama | Sama | Sama", f"Tiga | Sama | Sama | {last}"]
    return {**MUSTS, "points": rows, **({"note": note} if note else {}), **change}


def _keys(slide):
    t = cr.plan([DECK[0], slide, DECK[2], DECK[-1]], look="teal", eyebrow="", citation=CITE).text
    return t["heat_key_ok"], t["heat_key_bad"]


def test_a_must_is_amber_and_not_a_must_is_red():
    p = cr.plan([DECK[0], MUSTS, DECK[2], DECK[-1]], look="teal", eyebrow="", citation=CITE)
    assert [p.tiles[f"heat_r{r}c3_bg"] for r in (1, 2, 3)] == ["ok"] * 3 and p.tiles["heat_r1c1_bg"] == "neutral"
    assert p.text["heat_r2c3_dark"] == "Wajib cetak", "dark words on amber"
    assert [cr.tone(x) for x in ("Tidak wajib", "Wajib", "Mandatory", "Perlu semak")] == ["bad", "ok", "ok", "neutral"]


def test_a_column_named_wajib_is_still_the_head():
    rows = ["Syarat | Wajib | Pilihan | Nota", "a | x | y | z", "b | x | y | z", "c | x | y | z"]
    head, body = cr.table_parts({"points": rows})
    assert head[1] == "Wajib" and len(body) == 3


@pytest.mark.parametrize("slide, want", [
    (MUSTS, ("Boleh, ya atau wajib", "")),
    (_table(last="Boleh"), ("Boleh atau ya", "")),
    (_table(), ("", "")),
    (_table("Boleh = berlaku | Tidak = tak berlaku"), ("", "")),
    (_table("Ya = ada | Tak = tiada", last="Tak ada"), ("", "Tak = tiada")),
    (_table("P95: 95% anak | bw: berat badan"), ("P95: 95% anak", "bw: berat badan")),       # not about a colour: kept
])
def test_the_key_explains_only_the_colours_the_table_has(slide, want):
    assert _keys(slide) == want


def _page():
    im = Image.new("RGB", (1080, 1080), (242, 242, 244))
    im.paste((239, 180, 40), (60, 880, 94, 914))
    im.paste((193, 57, 43), (560, 880, 594, 914))
    im.paste((0, 0, 0), (106, 880, 200, 900))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_the_square_of_a_colour_no_cell_has_is_not_printed():
    def look(tiles):
        im = Image.open(io.BytesIO(cr.only_real_swatches(_page(), tiles)))
        return [im.getpixel(at) != (242, 242, 244) for at in ((61, 881), (593, 913), (150, 890))]
    assert look({"a": "ok", "b": "bad"}) == [True, True, True]
    assert look({"a": "ok"}) == [True, False, True]
    assert look({"a": "neutral"}) == [False, False, True], "the words beside it stay"


# --- one page of a waiting post -------------------------------------------------------------------------------------------


def _set(slide=MUSTS, **meta):
    n = 6
    return _slides("m1", **{
        "look": "teal", "comic_pages": 1, "canva": {"pages": ["cover", "p1", "heat", "flow"], "shortened": {}},
        "slides": [{"title": "T", "points": []}, {"title": "Satu", "lead": "x"}, slide, {"title": "F", "points": []}],
        "slide_urls": [f"{BASE}o{i}.jpg" for i in range(n)], "slide_paths": [f"o{i}.jpg" for i in range(n)],
        "sha256": list("abcdef"), **meta})


def test_only_the_table_page_changes_and_the_queued_copy_is_swapped(monkeypatch, bucket):  # noqa: F811
    seen = []
    monkeypatch.setattr(cr, "render", lambda c, p, **k: seen.append(p) or [b"new"])
    store, z = _store([_post()], [_set()]), Zernio()
    out = rerender.run_covers(store, {"p1"}, clients={"zernio": z}, now=NOW, tables=True)
    assert out["done"] == 1 and out["failed"] == 0, out
    row, post = store.tables["media_generations"][0], store.tables["semasa_posts"][0]
    urls = row["meta"]["slide_urls"]
    assert [i for i, u in enumerate(urls) if u != f"{BASE}o{i}.jpg"] == [3], "after the cover, the comic and page 01"
    assert row["generated_media_url"] == urls[0] and bucket[1] == ["o3.jpg"] and row["meta"]["sha256"][2] == "c"
    assert post["status"] == "approved" and post["published"] == {} and len(z.deleted) == 2
    assert seen[0].pages == ["heat"] and seen[0].text["heat_pager"] == "04 / 06" and seen[0].text["heat_title"] == "Semak label"
    assert rerender.run_covers(store, {"p1"}, clients={}, now=NOW, tables=True)["candidates"] == 0, "done once"


def test_a_post_instagram_still_waits_for_keeps_its_sent_records(monkeypatch, bucket):  # noqa: F811
    monkeypatch.setattr(cr, "render", lambda c, p, **k: [b"new"])
    store, z = _store([_post(status="approved", published=dict(SENT_TWO))], [_set()]), Zernio()
    assert rerender.run_covers(store, None, clients={"zernio": z}, now=NOW, tables=True)["candidates"] == 0
    assert rerender.run_covers(store, {"p1"}, clients={"zernio": z}, now=NOW, tables=True)["done"] == 1
    assert z.deleted == [] and store.tables["semasa_posts"][0]["published"] == SENT_TWO


@pytest.mark.parametrize("media", [
    _set({**MUSTS, "points": ["Perkara | A | B | C", "a | Ya | Tidak | x", "b | Ya | Tidak | x", "c | Ya | Tidak | x"]}),
    _set(comic_pages=0), _set(table_v=cr.TABLE_V), _set(canva={"pages": ["cover", "p1"]}),
])
def test_a_table_that_is_right_or_whose_place_is_not_certain_is_left_alone(media):
    assert rerender._table_at(media) is None
