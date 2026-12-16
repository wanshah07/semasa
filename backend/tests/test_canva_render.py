"""Canva renders the house carousels (Wan, 16 Dec 2026: "Canva renders it"): the pages a written set lands on, the fit check
against Wan's Canva boxes, the Connect API calls (with a fake Canva), and the fallback to Semasa's own renderer."""

from __future__ import annotations

import io
import json

import pytest
from fakestore import FakeStore
from PIL import Image

from semasa import canva_render as cr

# Wan's own Canva set (DAHd5HnzEqE), as the writer is told to write it
DECK = [
    {"title": "3 perubahan bahan kosmetik.", "lead": "Mengguna pakai keputusan Mesyuarat ASEAN Cosmetic Committee ke-42.",
     "points": []},
    {"title": "Bila setiap perubahan berkuat kuasa", "note": "Tarikh ini ialah had akhir untuk produk di pasaran.",
     "points": ["19 Jan 2026 | Miconazole: tidak lagi dibenarkan", "17 Nov 2027 | Genistein & daidzein: had akhir",
                "17 Nov 2028 | 4-MBC: had akhir produk"]},
    {"title": "Miconazole", "lead": "Kini dalam Annex II (bahan larangan). Tidak lagi dibenarkan di pasaran.", "points": []},
    {"title": "Genistein & daidzein", "lead": "Had baharu dalam Annex III sehingga 17 November 2027.", "points": []},
    {"title": "4-MBC", "lead": "Dipindah ke Annex II. Di pasaran sehingga 17 November 2028.", "points": []},
    {"title": "Boleh dijual atau tidak?", "lead": "Produk bernotifikasi yang mengandungi bahan ini.",
     "note": "Stok sedia ada masih boleh di pasaran | Tidak dibenarkan di pasaran",
     "points": ["Perkara | 2026 | 2027 | 2028", "Miconazole | Tidak dibenarkan | Tidak dibenarkan | Tidak dibenarkan",
                "Genistein | Boleh di pasaran | Tidak dibenarkan | Tidak dibenarkan",
                "4-MBC | Boleh di pasaran | Boleh di pasaran | Tidak dibenarkan"]},
    {"title": "Apa perlu buat sekarang?", "lead": "Semak senarai INCI setiap produk", "note": "Tiada satu pun? Tiada perubahan.",
     "points": ["Ada miconazole? | Keluarkan dari pasaran.", "Ada genistein? | Patuhi had baharu Annex III.",
                "Ada 4-MBC? | Rancang formula tanpa 4-MBC."]},
    {"title": "Tarikh ini had akhir di pasaran.", "points": []},
]
CITE = "NPRA Pekeliling Bil 1/2026, bertarikh 19 Januari 2026."


def test_the_deck_lands_on_wans_pages_in_his_order():
    p = cr.plan(DECK, look="teal", eyebrow="Pekeliling NPRA Bil 1/2026", citation=CITE, has_ground=True, has_sticker=True)
    assert p.pages == ["cover", "time", "p1", "p2", "p3", "heat", "flow", "end"]
    t = p.text
    assert t["cover_label"] == "PEKELILING NPRA BIL 1/2026" and t["cover_pager"] == "01 / 08" and t["end_pager"] == "08 / 08"
    assert t["time_date2"] == "17 Nov 2027" and t["time_label"] == "GARIS MASA" and t["time_pager"] == "02 / 08"
    assert t["p1_num"] == "01" and t["p3_title"] == "4-MBC" and t["p2_pager"] == "04 / 08"
    assert t["end_source"] == CITE and t["end_label"] == "SUMBER" and t["flow_yes2"] == "YA"
    # a red cell carries white words, an amber one dark words; the other layer is blank
    assert p.tiles["heat_r1c1_bg"] == "bad" and t["heat_r1c1"] == "Tidak dibenarkan" and t["heat_r1c1_dark"] == ""
    assert p.tiles["heat_r2c1_bg"] == "ok" and t["heat_r2c1"] == "" and t["heat_r2c1_dark"] == "Boleh di pasaran"
    assert t["heat_key_ok"] == "Stok sedia ada masih boleh di pasaran" and t["heat_col3"] == "2028"
    assert p.pictures["cover_bg"] == "ground" and p.pictures["p2_pic"] == "sticker"


def test_every_field_named_is_one_of_the_template_fields():
    fields = set(json.loads((cr.ROOT / "backend" / "tests" / "fixtures" / "canva_fields.json").read_text()))
    p = cr.plan(DECK, look="green", eyebrow="NPRA", citation=CITE, comic={"title": "Satu hari", "captions": ["a", "b", "c", "d"]},
                has_ground=True, has_sticker=False)
    assert set(p.text) | set(p.tiles) | set(p.pictures) <= fields
    assert p.pages[1] == "comic" and p.text["comic_pager"] == "02 / 09" and p.pictures["p1_pic"] == "ground"


@pytest.mark.parametrize("bad, why", [
    ({0: {"title": "Tiga perubahan bahan kosmetik yang anda mesti tahu sekarang", "points": []}}, "cover_title"),
    ({2: {"title": "Miconazole dan miconazole nitrate", "lead": "x", "points": []}}, "p1_title"),
])
def test_words_that_would_overflow_a_canva_box_are_not_sent(bad, why):
    deck = [dict(s) for s in DECK]
    for i, s in bad.items():
        deck[i] = s
    with pytest.raises(cr.Skip, match=why):
        cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE)


def test_sets_the_template_cannot_hold_go_to_semasa():
    four = DECK[:2] + [DECK[2]] * 4 + DECK[-1:]
    with pytest.raises(cr.Skip, match="three"):
        cr.plan(four, look="teal", eyebrow="", citation=CITE)
    with pytest.raises(cr.Skip, match="SUMBER"):
        cr.plan(DECK[:-1] + [{"title": "x", "points": ["a", "b"]}], look="teal", eyebrow="", citation=CITE)
    with pytest.raises(cr.Skip, match="template"):
        cr.plan(DECK, look="journal", eyebrow="", citation=CITE)


def test_canva_wraps_by_words_and_a_word_wider_than_the_box_never_fits():
    assert cr.lines_of("3 perubahan bahan kosmetik.", "serif", 100, 800) == 2      # as on Wan's cover
    assert cr.lines_of("Ujian isi automatik dari Semasa.", "serif", 100, 800) == 3  # the autofill test that ran into the lead
    assert cr.lines_of("NPRA.600-1/9/13(13)Jld.2)xxxxxxxxxxxxxxxxxxxxxxxx", "sans", 44, 300) == 99


class FakeHTTP:
    """Canva's Connect API, just the calls the render makes; jobs finish on the first poll."""

    def __init__(self):
        self.calls, self.uploads = [], 0

    def _r(self, code=200, body=None, content=b""):
        class R:
            pass
        r = R()
        r.status_code, r.content = code, content or (json.dumps(body).encode() if body is not None else b"")
        r.text = r.content.decode("latin-1")[:200]
        r.json = lambda: body
        return r

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return self._r(body={"access_token": "AT", "refresh_token": "RT2", "scope": "design:content:write"})

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if url.endswith("/asset-uploads"):
            self.uploads += 1
            return self._r(body={"job": {"id": f"u{self.uploads}", "status": "in_progress"}})
        if "/asset-uploads/" in url:
            return self._r(body={"job": {"status": "success", "asset": {"id": f"A{url[-1]}"}}})
        if url.endswith("/autofills"):
            return self._r(body={"job": {"id": "af", "status": "success", "result": {"design": {"id": "DES"}}}})
        if url.endswith("/exports"):
            n = len(kw["json"]["format"]["pages"])
            return self._r(body={"job": {"id": "ex", "status": "success", "urls": [f"https://x/{i}.png" for i in range(n)]}})
        raise AssertionError(url)

    def get(self, url, **_k):
        buf = io.BytesIO()
        Image.new("RGB", (1080, 1080), (0, 88, 92)).save(buf, "PNG")
        return self._r(content=buf.getvalue())


def _png():
    buf = io.BytesIO()
    Image.new("RGBA", (300, 300), (200, 0, 0, 255)).save(buf, "PNG")
    return buf.getvalue()


def test_the_render_fills_the_template_exports_its_pages_and_rotates_the_sign_in(monkeypatch):
    monkeypatch.setenv("CANVA_CLIENT_ID", "id")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "secret")
    store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1"}])
    http = FakeHTTP()
    p = cr.plan(DECK, look="black", eyebrow="NPRA", citation=CITE, has_ground=True, has_sticker=True)
    pics = cr.render(cr.Canva(store, http), p, ground=_png(), sticker=_png(), comic_art=None, title="Semasa t")
    assert len(pics) == 8 and all(x[:2] == b"\xff\xd8" for x in pics)                 # JPEG pages, one per exported page
    assert store.tables["semasa_canva_auth"][0]["refresh_token"] == "RT2"              # Canva's new token kept at once
    fill = next(kw["json"] for m, u, kw in http.calls if u.endswith("/autofills"))
    assert fill["brand_template_id"] == cr.SPEC["templates"]["black"]
    assert fill["data"]["heat_r1c1_bg"] == {"type": "image", "asset_id": cr.SPEC["tiles"]["bad"]}
    assert fill["data"]["cover_title"] == {"type": "text", "text": "3 perubahan bahan kosmetik."}
    assert fill["data"]["cover_bg"]["type"] == "image" and fill["data"]["p1_pic"] == fill["data"]["p3_pic"]
    assert http.uploads == 2                                                             # the photo once, the circle once
    pages = next(kw["json"]["format"]["pages"] for m, u, kw in http.calls if u.endswith("/exports"))
    assert pages == [1, 3, 4, 5, 6, 7, 8, 9]


def test_not_ready_until_switched_on_connected_and_given_the_client(monkeypatch):
    store = FakeStore(semasa_settings=[{"key": "canva_render", "value": {"enabled": True}}],
                      semasa_canva_auth=[{"id": 1, "refresh_token": "R"}])
    monkeypatch.delenv("CANVA_CLIENT_ID", raising=False)
    assert not cr.ready(store)
    monkeypatch.setenv("CANVA_CLIENT_ID", "id")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "s")
    assert cr.ready(store)
    store.tables["semasa_settings"][0]["value"] = {"enabled": False}
    assert not cr.ready(store)


def test_a_canva_failure_leaves_the_carousel_to_semasa(monkeypatch):
    from semasa import media_generator as mg
    meta = {"citation": CITE}
    monkeypatch.setattr("semasa.stickers.ensure", lambda *a, **k: None)
    got = mg.canva_carousel(FakeStore(), None, {"id": "r1", "meta": {}}, meta,
                            [{"title": "Tiga perubahan bahan kosmetik yang anda mesti tahu sekarang", "points": []}] + DECK[1:],
                            "teal", "NPRA", None, [])
    assert got == [] and "cover_title" in meta["canva_fallback"] and "canva" not in meta
