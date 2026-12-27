"""Canva renders the house carousels (Wan, 16 Dec 2026: "Canva renders it"): the pages a written set lands on, the fit check
against Wan's Canva boxes, the Connect API calls (with a fake Canva), and the fallback to Semasa's own renderer."""

from __future__ import annotations

import io
import json
from datetime import UTC

import pytest
from fakestore import FakeStore
from PIL import Image

from semasa import canva_render as cr

# Wan's own Canva set (DAHd5HnzEqE), as the writer is told to write it; the same set the live test render sends
from semasa.canva_check import CITE  # noqa: E402
from semasa.canva_check import SAMPLE as DECK  # noqa: E402

LONG_HOOK = "Tiga perubahan bahan kosmetik yang setiap pengeluar di Malaysia mesti tahu sebelum 17 Nov 2027"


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
    ({0: {"title": LONG_HOOK, "points": []}}, "cover_title"),
    ({2: {"title": "Miconazole dan miconazole nitrate", "lead": "x", "points": []}}, "p1_title"),
])
def test_words_that_would_overflow_a_canva_box_are_not_sent(bad, why):
    deck = [dict(s) for s in DECK]
    for i, s in bad.items():
        deck[i] = s
    with pytest.raises(cr.Skip, match=why):
        cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE)


def test_four_to_six_numbered_pages_fill_pages_04_to_06():
    four = DECK[:1] + [DECK[2]] * 4 + DECK[-1:]
    p = cr.plan(four, look="teal", eyebrow="", citation=CITE)
    assert p.pages == ["cover", "p1", "p2", "p3", "p4", "end"] and p.text["p4_num"] == "04" and p.text["p4_pager"] == "05 / 06"
    assert cr.SPEC["pages"]["p4"] == 7 and cr.SPEC["pages"]["p6"] == 9 and cr.SPEC["pages"]["end"] == 12
    six = DECK[:1] + [DECK[2]] * 6 + DECK[-1:]
    p = cr.plan(six, look="teal", eyebrow="", citation=CITE)
    assert p.pages[-2:] == ["p6", "end"] and p.text["p6_num"] == "06" and p.text["p6_pager"] == "07 / 08"


def test_sets_the_template_cannot_hold_go_to_semasa():
    seven = DECK[:1] + [DECK[2]] * 7 + DECK[-1:]
    with pytest.raises(cr.Skip, match="has 6"):
        cr.plan(seven, look="teal", eyebrow="", citation=CITE)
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
        self.refreshes = getattr(self, "refreshes", 0) + 1
        return self._r(body={"access_token": "AT", "refresh_token": "RT2", "scope": "design:content:write",
                             "expires_in": 14400})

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
    assert pages == [1, 3, 4, 5, 6, 10, 11, 12]                                     # pages 07-09 are 04-06, unused here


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
                            [{"title": LONG_HOOK, "points": []}] + DECK[1:],
                            "teal", "NPRA", None, [])
    assert got == [] and "cover_title" in meta["canva_fallback"] and "canva" not in meta


# --- the sign-in: one refresh at a time, the access token shared ----------------------------------------------------------

def _soon(sec):
    from datetime import datetime, timedelta
    return (datetime.now(UTC) + timedelta(seconds=sec)).isoformat()


def _env(monkeypatch):
    monkeypatch.setenv("CANVA_CLIENT_ID", "id")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "secret")
    monkeypatch.setattr(cr.time, "sleep", lambda *_: None)


def test_a_live_access_token_is_shared_and_canva_is_not_asked_again(monkeypatch):
    _env(monkeypatch)
    store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1"}])
    http = FakeHTTP()
    assert cr.Canva(store, http).token() == "AT"
    row = store.tables["semasa_canva_auth"][0]
    assert row["refresh_token"] == "RT2" and row["access_token"] == "AT" and row["expires_at"] > _soon(3600)
    assert cr.Canva(store, http).token() == "AT" and http.refreshes == 1          # a second worker reuses it, no refresh


def test_a_worker_waits_while_another_holds_the_refresh(monkeypatch):
    _env(monkeypatch)
    store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1", "access_token": "lock:other",
                                          "expires_at": _soon(60)}])
    http = FakeHTTP()

    def the_other_worker_finishes(*_):
        store.tables["semasa_canva_auth"][0].update(refresh_token="RT9", access_token="AT9", expires_at=_soon(14000))
    monkeypatch.setattr(cr.time, "sleep", the_other_worker_finishes)
    assert cr.Canva(store, http).token() == "AT9" and getattr(http, "refreshes", 0) == 0   # it never spends RT1 itself


def test_a_dead_lease_or_an_old_token_is_renewed_once(monkeypatch):
    _env(monkeypatch)
    for row in ({"access_token": "lock:crashed", "expires_at": _soon(-5)}, {"access_token": "OLD", "expires_at": _soon(30)}):
        store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1", **row}])
        http = FakeHTTP()
        assert cr.Canva(store, http).token() == "AT" and http.refreshes == 1
        assert store.tables["semasa_canva_auth"][0]["refresh_token"] == "RT2"


def test_a_refused_refresh_frees_the_row_and_falls_back(monkeypatch):
    _env(monkeypatch)
    store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1"}])
    http = FakeHTTP()
    http.post = lambda url, **kw: http._r(400, {"error": "invalid_grant"})
    with pytest.raises(cr.CanvaError, match="connect Canva again"):
        cr.Canva(store, http).token()
    row = store.tables["semasa_canva_auth"][0]
    assert row["access_token"] is None and row["expires_at"] is None and row["refresh_token"] == "RT1"


def test_a_token_canva_turns_down_is_dropped_and_the_call_made_once_more(monkeypatch):
    _env(monkeypatch)
    store = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1", "access_token": "STALE",
                                          "expires_at": _soon(9000)}])
    http = FakeHTTP()
    real = http.request

    def first_401(method, url, **kw):
        if kw["headers"]["Authorization"] == "Bearer STALE":
            http.calls.append((method, url, kw))
            return http._r(401, {"code": "invalid_access_token"})
        return real(method, url, **kw)
    http.request = first_401
    assert cr.Canva(store, http).autofill("T", {}, "t") == "DES" and http.refreshes == 1


def test_the_live_check_renders_every_page_of_the_sample(monkeypatch):
    from semasa import canva_check
    _env(monkeypatch)
    got = canva_check.run("green", FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1"}]), FakeHTTP())
    assert got["pages"] == ["cover", "time", "p1", "p2", "p3", "heat", "flow", "end"] and len(got["kb"]) == 8


# --- the 4:5 single card and Kak Lin poster, the writer's emphasis, and shortening to fit (16 Dec 2026) --------------------

SINGLE_FIELDS = {"card_label", "card_title", "card_lead", "card_source", "card_bg", "card_pic",
                 "kl_label", "kl_episode", "kl_title", "kl_source", "kl_image"}     # as published in EAHejSyXATQ


class FakeLLM:
    configured = True

    def __init__(self, answer):
        self.answer, self.asked, self.kw = answer, [], []

    def chat_json(self, system, user, **k):
        self.asked.append(json.loads(user))
        self.kw.append(k)
        return self.answer(json.loads(user)) if callable(self.answer) else self.answer


def test_the_writers_emphasis_never_reaches_canva():
    deck = [dict(DECK[0], title="3 perubahan *bahan* kosmetik.")] + DECK[1:]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE)
    assert p.text["cover_title"] == "3 perubahan bahan kosmetik." and "*" not in "".join(p.text.values())
    assert cr.plain("5 * 3 = 15") == "5 * 3 = 15"                                  # a lone asterisk is text


def test_a_figure_card_puts_the_figure_alone_and_its_label_over_it():
    slide = {"title": "RM *1,200*", "points": ["Contoh angka", "Ayat yang menerangkan angka itu."]}
    p = cr.plan_card(slide, look="green", eyebrow="Topik", citation="Sumber contoh", has_ground=True)
    assert (p.kit, p.pages) == ("single", ["card"])
    assert p.text["card_title"] == "RM 1,200" and p.text["card_label"] == "CONTOH ANGKA"
    assert p.text["card_lead"] == "Ayat yang menerangkan angka itu."
    assert p.text["card_source"] == "Sumber: Sumber contoh"
    assert p.pictures == {"card_bg": "ground", "card_pic": "ground"}
    assert set(p.text) | set(p.pictures) <= SINGLE_FIELDS


def test_a_headline_card_keeps_the_topic_label_and_every_point():
    p = cr.plan_card({"title": "Notifikasi bukan kelulusan", "lead": "Ramai keliru.", "points": ["NPRA tidak menguji produk"]},
                     look="teal", eyebrow="Kosmetik", citation="", has_sticker=True)
    assert p.text["card_label"] == "KOSMETIK" and p.text["card_title"] == "Notifikasi bukan kelulusan"
    assert p.text["card_lead"] == "Ramai keliru. NPRA tidak menguji produk." and p.text["card_source"] == ""
    assert p.pictures == {"card_pic": "sticker"}


def test_the_kaklin_poster_names_the_series_episode_and_source():
    p = cr.plan_kaklin(look="black", series="Kak Lin Tanya", episode="EP 07", title="Krim pemutih *murah*",
                       source="NPRA, Kenyataan Media 12 Dis 2026")
    assert p.text == {"kl_label": "KAK LIN TANYA", "kl_episode": "EP 07", "kl_title": "Krim pemutih murah",
                      "kl_source": "Sumber: NPRA, Kenyataan Media 12 Dis 2026"}
    # the script's own line already says "Sumber:" (it was printed twice until 24 Dec 2026)
    twice = cr.plan_kaklin(look="teal", series="K", episode="", title="T", source="Sumber: Sumber: Soalan lazim (FAQ)")
    assert twice.text["kl_source"] == "Sumber: Soalan lazim (FAQ)"
    assert p.pictures == {"kl_image": "kaklin"} and set(p.text) | set(p.pictures) <= SINGLE_FIELDS


def test_words_too_long_are_shortened_by_the_writer_keeping_every_figure():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]
    with pytest.raises(cr.Skip):
        cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE)                  # strict: as before
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    llm = FakeLLM({"fields": {"cover_title": "Tiga *perubahan* bahan sebelum 17 Nov 2027"}})
    cr.fit(p, llm)
    assert p.text["cover_title"] == "Tiga perubahan bahan sebelum 17 Nov 2027" and p.shortened == ["cover_title"]
    assert llm.asked[0]["fields"]["cover_title"]["max_chars"] < len(deck[0]["title"])
    # one try per model (17 Dec 2026): a thinking model's own retries spent the whole budget and the backup was never asked
    assert llm.kw[0]["retries"] == 0


def test_a_shortening_that_invents_a_figure_is_refused_and_semasa_draws_it():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    with pytest.raises(cr.Skip, match="cover_title"):
        cr.fit(p, FakeLLM({"fields": {"cover_title": "5 perubahan, had 30 hari"}}))
    with pytest.raises(cr.Skip):
        cr.fit(cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False), None)     # no writer: Semasa draws it


def test_a_terms_redraw_uses_the_approved_short_wording_again_and_never_asks_the_writer():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]

    def fresh():
        return cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    pages, short = fresh().pages, {"cover_title": "Tiga perubahan, 17 Nov 2027", "p9_body": "tiada"}
    p = cr.fit(cr.reuse(fresh(), {"pages": pages, "shortened": short}), None)
    assert p.text["cover_title"] == "Tiga perubahan, 17 Nov 2027" and p.shortened == ["cover_title"] and p.pages == pages
    with pytest.raises(cr.Skip, match="no earlier wording"):
        cr.reuse(fresh(), {"pages": pages, "shortened": {}})
    with pytest.raises(cr.Skip, match="split"):
        cr.reuse(fresh(), {"pages": [*pages, "p6"], "shortened": short})


def test_the_single_template_is_filled_and_exported_at_4_5(monkeypatch):
    monkeypatch.setenv("CANVA_CLIENT_ID", "id")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "secret")
    store, http = FakeStore(semasa_canva_auth=[{"id": 1, "refresh_token": "RT1"}]), FakeHTTP()
    p = cr.plan_kaklin(look="teal", series="Kak Lin Tanya", episode="EP 01", title="Satu hari", source="NPRA")
    pics = cr.render(cr.Canva(store, http), p, ground=None, sticker=None, comic_art=_png(), title="t")
    fill = next(kw["json"] for m, u, kw in http.calls if u.endswith("/autofills"))
    fmt = next(kw["json"]["format"] for m, u, kw in http.calls if u.endswith("/exports"))
    assert fill["brand_template_id"] == cr.SINGLE["templates"]["teal"] and fill["data"]["kl_image"]["type"] == "image"
    assert fmt["pages"] == [2] and (fmt["width"], fmt["height"]) == (1080, 1350) and len(pics) == 1


def test_a_house_single_card_goes_to_canva_and_a_failure_leaves_it_to_semasa(monkeypatch):
    from semasa import media_generator as mg
    monkeypatch.setenv("CANVA_CLIENT_ID", "id")
    monkeypatch.setenv("CANVA_CLIENT_SECRET", "secret")
    monkeypatch.setattr("semasa.stickers.ensure", lambda *a, **k: None)
    monkeypatch.setattr(cr, "Canva", lambda store: object())
    seen = {}

    def fake_render(canva, plan, **kw):
        seen["plan"] = plan
        return [b"\xff\xd8card"]
    monkeypatch.setattr(cr, "render", fake_render)
    meta = {"citation": CITE}
    got = mg.canva_carousel(FakeStore(), None, {"id": "r1", "meta": {}}, meta, [{"title": "40%", "points": ["Gagal ujian"]}],
                            "black", "NPRA", None, [], None, "poster")
    assert got == [b"\xff\xd8card"] and seen["plan"].pages == ["card"] and meta["canva"]["pages"] == ["card"]
    meta = {"citation": CITE}
    got = mg.canva_carousel(FakeStore(), None, {"id": "r1", "meta": {}}, meta, [{"title": "", "points": []}],
                            "black", "NPRA", None, [], None, "poster")
    assert got == [] and "no title" in meta["canva_fallback"]


def test_a_kaklin_episode_stays_semasas_while_canva_is_off():
    from semasa import comic_job
    c = {"frame": "teal"}
    assert comic_job.canva_kaklin(FakeStore(), "r1", c, b"x", {"title": "t"}, "Kak Lin Tanya", 3, 1, 1, "regulab", None) is None
    assert "canva" not in c and "canva_fallback" not in c


# --- the four faults in Wan's Canva sample (17 Dec 2026) -----------------------------------------------------------------


def test_no_picture_leaves_no_empty_circle():
    png = Image.open(io.BytesIO(cr.clear_png()))
    assert png.mode == "RGBA" and png.getextrema()[3] == (0, 0)          # fully transparent: no white disc, no shadow


def test_a_page_titled_like_the_cover_takes_its_first_sentence_as_title():
    deck = [{"title": "1 Hari 1 Ilmu Berfaedah", "points": []},
            {"title": "1 Hari 1 *Ilmu* Berfaedah", "lead": "Apa jadi bila sijil dilanggar?", "points": [],
             "note": "Jawapannya dalam dokumen pensijilan."},
            {"title": "Tanggungjawab", "lead": "Bahagian XIII.", "points": []},
            {"title": "SUMBER", "note": "Jaga sijil.", "points": []}]
    p = cr.plan(deck, look="teal", eyebrow="", citation=CITE, strict=False)
    assert p.text["p1_title"] == "Apa jadi bila sijil dilanggar?" and p.text["p1_body"] == "Jawapannya dalam dokumen pensijilan."
    assert p.text["p2_title"] == "Tanggungjawab"                                   # a different title is left as written
    alone = cr.distinct("Tajuk", {"title": "Tajuk", "lead": "Satu ayat sahaja.", "points": []})
    assert alone == ("Tajuk", "Satu ayat sahaja.")                                 # nothing else to say: kept as written


def test_a_shortening_that_brings_in_an_abbreviation_is_refused():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    with pytest.raises(cr.Skip, match="cover_title"):
        cr.fit(p, FakeLLM({"fields": {"cover_title": "Tiga perubahan yg wajib, 17 Nov 2027"}}))
    assert "abbreviation" in cr.FIT


def test_the_artwork_label_is_malay():
    from semasa import media_generator as mg
    assert mg.ARTWORK_LABELS["kosmetik"] == "Kosmetik (NPRA)" and set(mg.ARTWORK_LABELS) >= {
        "kosmetik", "halal_my", "fatwa", "makanan", "farmaseutikal", "kajian_kes", "sains_kosmetik"}


# --- the tighter shortener and the footnote line (Wan, 17 Dec 2026: "tighten the shortener, make cover page align centre,
# jadi kan abbreviation sbg foot note kalau add shortener") ----------------------------------------------------------------

LAW = [{"title": "Kosmetik dan undang-undang", "points": []},
       {"title": "Patuhi undang-undang kosmetik sebelum tarikh akhir", "lead": "Semak setiap produk.", "points": [],
        "foot": "Definisi: PIF = apa-apa sahaja"},
       {"title": "Simpan rekod", "lead": "Fail produk disimpan.", "points": []},
       {"title": "SUMBER", "note": "Semak sekarang.", "points": []}]


def law_plan():
    return cr.plan(LAW, look="teal", eyebrow="NPRA", citation=CITE, strict=False)


def test_every_numbered_page_fills_its_footnote_with_the_writers_definition_or_nothing():
    p = law_plan()
    assert p.text["p1_foot"].startswith("Definisi: PIF = ")          # the glossary's own wording, never the writer's
    assert "apa-apa sahaja" not in p.text["p1_foot"]
    assert p.text["p2_foot"] == ""                                     # sent empty: the template's sample never shows
    assert cr.spec_of("p3_foot") == cr.SPEC["fit"]["p_foot"]


def test_an_abbreviation_the_shortener_brings_in_goes_in_that_pages_footnote():
    p = law_plan()
    llm = FakeLLM({"fields": {"p1_title": "Patuhi UU kosmetik"}, "abbrev": {"UU": "undang-undang"}})
    cr.fit(p, llm)
    assert p.text["p1_title"] == "Patuhi UU kosmetik" and p.shortened == ["p1_title"]
    assert p.text["p1_foot"].startswith("Definisi: PIF = ") and p.text["p1_foot"].endswith("; UU = undang-undang.")
    assert p.text["p2_foot"] == ""
    assert llm.asked[0]["fields"]["p1_title"]["max_chars"] >= 18      # the room the box really has, not a ratio


@pytest.mark.parametrize("answer", [
    {"fields": {"p1_title": "Patuhi UU kosmetik"}},                                        # no meaning given
    {"fields": {"p1_title": "Patuhi UU kosmetik"}, "abbrev": {"UU": "undang-undang negeri"}},   # a meaning the text never had
    {"fields": {"p1_title": "Patuhi undang-undang NPRA"}},                                 # a name the text never had
    {"fields": {"p1_title": "Patuhi undang-undang 2028"}},                                 # a figure the text never had
    {"fields": {"p1_title": "Patuhi UU, dlm kosmetik"}, "abbrev": {"UU": "undang-undang"}},  # chat shorthand
])
def test_a_shortening_that_cuts_changes_or_leaves_an_abbreviation_unexplained_is_refused(answer):
    with pytest.raises(cr.Skip, match="p1_title"):
        cr.fit(law_plan(), FakeLLM(answer))


def test_words_dropped_whole_need_no_footnote():
    p = law_plan()
    cr.fit(p, FakeLLM({"fields": {"p1_title": "Patuhi undang-undang"}}))
    assert p.text["p1_title"] == "Patuhi undang-undang" and p.text["p1_foot"].count("=") == 1


def test_a_title_cut_to_a_stub_is_refused():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    with pytest.raises(cr.Skip, match="cover_title"):
        cr.fit(p, FakeLLM({"fields": {"cover_title": "17 Nov 2027"}}))          # every figure, no meaning left
    with pytest.raises(cr.Skip, match="cover_title"):
        cr.fit(p, FakeLLM({"fields": {"cover_title": "Tiga perubahan kosmetik"}}))   # the date dropped


def test_an_abbreviation_off_the_numbered_pages_is_refused():
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    with pytest.raises(cr.Skip, match="cover_title"):
        cr.fit(p, FakeLLM({"fields": {"cover_title": "Tiga perubahan TPK sebelum 17 Nov 2027"}, "abbrev": {"TPK": "tahu"}}))


def test_a_source_too_long_is_never_shortened():
    p = cr.plan(DECK, look="teal", eyebrow="NPRA", citation="Pekeliling " * 40, strict=False)
    llm = FakeLLM({"fields": {"end_source": "Pekeliling"}})
    with pytest.raises(cr.Skip, match="end_source"):
        cr.fit(p, llm)
    assert llm.asked == []                                              # not even asked: a citation stays whole


def test_a_first_sentence_too_long_for_the_title_box_is_never_cut_into_one():
    lead = "Apa jadi kepada pemegang sijil yang melanggar syarat pensijilan halal? Jawapannya dalam manual."
    title, body = cr.distinct("Tajuk", {"title": "Tajuk", "lead": lead, "points": []})
    assert title == "" and body == lead                                 # no title of its own; every word in the paragraph


@pytest.mark.parametrize("written, shown", [
    ("01 | Kira sebagai *ramuan*", "Kira sebagai ramuan"), ("2. Semak bahan", "Semak bahan"),
    ("03 - Cari bukti", "Cari bukti"), ("4-MBC", "4-MBC"), ("3 perubahan", "3 perubahan")])
def test_a_title_that_numbers_itself_loses_the_number_the_page_already_prints(written, shown):
    deck = [{"title": "Lembaran mask", "points": []}, {"title": written, "lead": "Satu ayat.", "points": []},
            {"title": "SUMBER", "note": "Semak.", "points": []}]
    assert cr.plan(deck, look="teal", eyebrow="", citation=CITE, strict=False).text["p1_title"] == shown


def test_a_date_moved_off_the_end_of_a_sentence_is_still_the_same_figure():
    assert cr.figures("Had akhir 17 Nov 2028.") == cr.figures("17 Nov 2028, had akhir") == {"17", "2028"}
    assert cr.figures("had 5%") != cr.figures("had 5")                            # a percentage is not a plain number
    p = law_plan()
    p.text["p1_body"] = "Semak setiap produk sebelum tarikh akhir 17 Nov 2028 bagi semua jenama dan semua kilang anda. " \
        "Rekod semakan itu disimpan di setiap kilang supaya pemeriksa boleh melihatnya bila-bila masa dia datang ke premis anda."
    short = "Semak setiap produk sebelum tarikh akhir 17 Nov 2028, bagi semua jenama dan semua kilang anda. " \
        "Rekod semakan itu disimpan di setiap kilang."
    cr.fit(p, FakeLLM({"fields": {"p1_title": "Patuhi undang-undang", "p1_body": short}}))
    assert p.text["p1_body"].startswith("Semak setiap produk sebelum tarikh akhir 17 Nov 2028,")


def test_a_table_opened_with_perkara_is_headed_by_that_row_whatever_its_columns_say():
    heat = {"title": "Tiga bahan perisa larangan", "lead": "Jadual Kelapan.", "note": "Ya | Tidak",
            "points": ["Perkara | Dalam Jadual | Boleh guna | Status", "Minyak kadena | Ya | Tidak | Dilarang",
                       "Kokaina | Ya | Tidak | Dilarang", "Nitrobenzena | Ya | Tidak | Dilarang"]}
    deck = [{"title": "Perisa", "points": []}, {"title": "Satu", "lead": "Satu ayat.", "points": []}, heat,
            {"title": "SUMBER", "note": "Semak.", "points": []}]
    p = cr.plan(deck, look="teal", eyebrow="", citation=CITE, strict=False)
    assert "heat" in p.pages and p.text["heat_col2"] == "Boleh guna" and p.text["heat_row1"] == "Minyak kadena"


def test_every_writer_is_told_to_keep_ingredient_and_scientific_terms_in_their_original_form():
    # Wan, 17 Dec 2026: "for term macam kitosan dan yang lain, tulis dalam original term 'chitosan'"
    from semasa import comic_writer, compliance, enrich
    for told in (compliance.ORIGINAL_TERMS, enrich.ENRICH, comic_writer.MALAY_RULE, cr.FIT):
        assert "chitosan" in told and "kitosan" in told
    assert "an English post stays English" in compliance.ORIGINAL_TERMS     # LinkedIn's writer gets it too, and writes English
    flags = compliance.scan({"stream": "regulab", "lang": "bm", "platforms": ["instagram"],
                             "text": {"bm": {"instagram": "Kitosan dan polisakarida dalam formula."}}, "slides": []})
    assert any("Malay form of a technical term" in f["msg"] and not f["hard"] for f in flags)
    clean = compliance.scan({"stream": "regulab", "lang": "bm", "platforms": ["instagram"],
                             "text": {"bm": {"instagram": "Chitosan dan polysaccharide dalam formula."}}, "slides": []})
    assert not any("Malay form of a technical term" in f["msg"] for f in clean)


def test_the_shortener_may_reword_into_plain_sentences_but_never_lose_a_name_or_a_figure():
    # Wan, 17 Dec 2026: "ayat untuk content semua kaku, kena improvekan bagi macam remaja baru belajar atau orang bukan
    # teknikal": dropping words only left notes ("Notifikasi sebelum jual pasaran."), so plain rewording is allowed
    p = law_plan()
    cr.fit(p, FakeLLM({"fields": {"p1_title": "Ikut undang-undang dulu"}}))
    assert p.text["p1_title"] == "Ikut undang-undang dulu"
    q = law_plan()
    q.text["p1_body"] = ("NPRA kata semua pengeluar yang menjual produk kosmetik di Malaysia mesti membuat notifikasi melalui "
                         "QUEST3+ sebelum produk itu boleh dijual di pasaran pada 19 Jan 2026 dan seterusnya, tanpa mengira "
                         "saiz syarikat atau jumlah jualannya setahun. ") * 2
    with pytest.raises(cr.Skip, match="p1_body"):
        cr.fit(q, FakeLLM({"fields": {"p1_body": "Buat notifikasi dulu, baru jual. Mula 19 Jan 2026, semua pengeluar kosmetik "
                                                 "kena ikut, tak kira produk kecil atau besar."}}))   # NPRA and QUEST3+ lost
    assert "plainer" in " ".join(cr.FIT.split()) and "whole, natural sentences" in " ".join(cr.FIT.split())


def test_every_ws_regulab_writer_is_told_to_write_plainly():
    from semasa import comic_writer, compliance, enrich
    assert "BAHASA MUDAH" in compliance.PLAIN_VOICE and "hendaklah" in compliance.PLAIN_VOICE
    assert compliance.PLAIN_VOICE in enrich.ENRICH and "shop counter" in comic_writer.MALAY_RULE


def test_a_redraw_offers_the_wording_wan_approved_before_the_writer_is_asked():
    # Wan, 23 Dec 2026, "Use 05 Lora" for the approved carousels: the approval stays, so the words he read stay where they fit
    deck = [dict(DECK[0], title=LONG_HOOK)] + DECK[1:]

    def fresh():
        return cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, strict=False)
    pages, kept = fresh().pages, "Tiga perubahan bahan sebelum 17 Nov 2027"
    p = cr.fit(cr.prefer(fresh(), {"pages": pages, "shortened": {"cover_title": kept, "p1_title": "Lain"}}), None)
    assert p.text["cover_title"] == kept and p.shortened == ["cover_title"]
    assert p.text["p1_title"] == "Miconazole", "a title that fits as written is never replaced"
    for was in ({"pages": [*pages, "p6"], "shortened": {"cover_title": kept}},                 # its pages were split another way
                {"pages": pages, "shortened": {"cover_title": "Tiga perubahan bahan"}},        # a figure lost
                {"pages": pages, "shortened": {"cover_title": kept + " di QUEST3+"}}, {}):       # a name brought in
        assert cr.prefer(fresh(), was).text["cover_title"] == LONG_HOOK


def test_a_table_without_its_own_key_says_nothing_about_the_market():
    # 23 Dec 2026: a table of application documents carried "Tidak dibenarkan di pasaran", the template's own sample words
    table = {"title": "Perbandingan dokumen", "points": ["Perkara | Skim A | Skim B | OEM", "Senarai | Sama | Sama | Sama",
                                                        "Surat | Tidak | Tidak | Wajib", "Borang | Tidak | Ya | Wajib"]}
    deck = [DECK[0], table, DECK[2], DECK[-1]]
    t = cr.plan(deck, look="teal", eyebrow="", citation=CITE).text
    assert (t["heat_key_ok"], t["heat_key_bad"]) == ("Boleh, ya atau wajib", "Tidak atau dilarang")
    noted = {**table, "note": "Ya = perlu | Tidak = tak perlu"}
    own = cr.plan([DECK[0], noted, *deck[2:]], look="teal", eyebrow="", citation=CITE).text
    assert (own["heat_key_ok"], own["heat_key_bad"]) == ("Ya = perlu", "Tidak = tak perlu"), "the writer's own key is kept"
