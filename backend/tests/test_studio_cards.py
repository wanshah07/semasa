"""ws.regulab Studio's card designs in Semasa: the slide job carries the look, the worker draws it with Studio's own
code in headless Chrome, and a slide Studio calls too full fails with its number instead of shipping clipped.

The drawing itself needs a browser. Those tests run when SEMASA_CHROME names one (a local run); in CI the routing,
the refusals and the bookkeeping are checked with the renderer stubbed."""

import io
import json
import os
from pathlib import Path

import pytest
from fakestore import FakeStore
from PIL import Image
from ref_layout_fixture import POSTER

from semasa import cards_library, compliance, ideas, media_generator, studio_cards
from semasa.config import MediaSettings
from semasa.slides import SlideError

ROOT = Path(__file__).resolve().parents[2]

SLIDES = [{"title": "Notifikasi *bukan* kelulusan", "points": ["Nombor NOT bermaksud produk telah dinotifikasi."]},
          {"title": "Apa NPRA semak", "points": ["Maklumat pada borang.", "Bukan formula penuh.", "Bukan label."]},
          {"title": "Ingat ini", "points": ["Notifikasi ialah permulaan."]}]


@pytest.fixture(autouse=True)
def _illustrated(drawn_illustrations):
    """The illustration is mandatory and these tests are about something else: see conftest.drawn_illustrations."""



def _settings():
    return MediaSettings(provider="cloudflare", batch=5, max_attempts=3, poll_seconds=0, max_wait_image=1,
                         max_wait_video=1, replicate_token=None, replicate_image_model="a/b",
                         replicate_video_model="c/d", replicate_image_input_key="input_image",
                         replicate_video_input_key="start_image", openai_key=None,
                         openai_base_url="https://api.openai.com/v1", openai_image_model="gpt-image-1",
                         openai_video_model="sora-2", openai_image_size="1024x1024", openai_video_seconds="8",
                         openai_video_size="1280x720")


def _store(meta, attempts=1):
    job = {"id": "s1", "mode": "slides", "type": "image", "status": "processing", "attempts": attempts,
           "created_at": "2099-01-01T00:00:00+00:00",
           "meta": {"stream": "regulab", "bg": "none", "slides": SLIDES, "domain": "kosmetik", **meta}}
    brand = {"regulab": {"website": "www.kkmhalalconsultant.com", "domains": {"kosmetik": "Kosmetik"}}}
    return FakeStore(semasa_settings=[{"key": "brand", "value": brand}], semasa_posts=[], media_generations=[job])


def _run(store):
    return media_generator.process_row(store, store.tables["media_generations"][0], _settings(), {}, None)


@pytest.fixture(autouse=True)
def _uploads(monkeypatch):
    got = {}
    monkeypatch.setattr(media_generator.db, "upload_generated",
                        lambda store, path, data, ct: got.setdefault(path, data) and f"https://cdn/{path}")
    return got


def _jpeg(w=1080, h=1080):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (240, 235, 220)).save(b, "JPEG")
    return b.getvalue()


# --- routing and bookkeeping (no browser) -------------------------------------------------------

def test_a_studio_look_is_drawn_by_studio_and_recorded(monkeypatch, _uploads):
    seen = {}

    def fake(items, **kw):
        seen.update(kw, n=len(items))
        return [_jpeg() for _ in items]

    monkeypatch.setattr(studio_cards, "render", fake)
    store = _store({"look": "era", "citation": "NPRA, Garis Panduan"})
    assert _run(store) is True
    done = store.tables["media_generations"][0]
    assert done["status"] == "done" and done["model"] == "studio-era" and done["meta"]["look"] == "era"
    # the hook slide is the cover (25 Nov 2026: slide 1 must differ): two drawn by Studio + the cover in front + the logo card
    assert done["meta"]["count"] == 4 and len(_uploads) == 4
    assert seen == {"look": "era", "stream": "regulab", "eyebrow": "Kosmetik (NPRA)", "source": "NPRA, Garis Panduan",
                    "ground": None, "ground_mime": "image/jpeg", "size": None, "n": 2, "fit": False, "design": None,
                    "final": True, "offset": 1, "total": 4,    # a posted picture; the set's length with its cover and logo card
                    "mascots": [{"k": k, "url": f"/cards/mascots/{k}.webp"} for k in ("wave", "point", "confused", "shocked")]}


def test_fit_the_design_to_each_slide_reaches_the_renderer_only_when_the_job_says_so(monkeypatch, _uploads):
    seen = []
    monkeypatch.setattr(studio_cards, "render", lambda items, **kw: seen.append(kw["fit"]) or [_jpeg() for _ in items])
    for meta in ({"look": "era", "fit": True}, {"look": "era", "fit": False}, {"look": "era"}):
        assert _run(_store(meta)) is True
    assert seen == [True, False, False]


def test_each_slide_gets_its_own_background_once_fetched(monkeypatch, _uploads):
    """Studio's per-slide ground (27 Sep 2026): a slide naming Wan's photograph gets its bytes as a data address;
    the set's background stays for the others; the words kept on the job carry no address."""
    seen = {}

    def fake(items, **kw):
        seen["items"] = items
        return [_jpeg() for _ in items]

    monkeypatch.setattr(studio_cards, "render", fake)
    store = _store({"look": "grid", "citation": "NPRA", "slides": [
        {"title": "Cover hook", "points": []},                      # the hook slide: the cover carries it, no page of its own
        {"title": "Satu", "points": ["a"], "bg": "lib:g_makmal02", "scrim": "heavy"},
        {"title": "Dua", "points": ["b"]},
        {"title": "Tiga", "points": ["c"], "bg": "lib:g_tiada"}]})
    assert _run(store) is True
    got = seen["items"]
    assert got[0]["bg_url"].startswith("data:image/jpeg;base64,") and got[0]["scrim"] == "heavy"
    assert "bg_url" not in got[1] and "bg_url" not in got[2]           # an unknown photograph: the set's background
    kept = store.tables["media_generations"][0]["meta"]["slides"]
    assert kept[1]["bg"] == "lib:g_makmal02" and not any("bg_url" in k for k in kept)


def test_the_classic_drawing_keeps_a_lead_and_a_note():
    from semasa.media_generator import classic_words
    got = classic_words([{"title": "T", "points": ["a", "b", "c", "d"], "lead": "L", "note": "N"}])
    assert got == [{"title": "T", "points": ["L", "a", "b", "c", "d · N"]}]


def test_no_look_or_an_unknown_one_is_semasas_own_drawing(monkeypatch, _uploads):
    monkeypatch.setattr(studio_cards, "render", lambda *a, **k: pytest.fail("Studio must not draw this"))
    for meta in ({}, {"look": "classic"}, {"look": "holo"}):
        store = _store(meta)
        assert _run(store) is True
        done = store.tables["media_generations"][0]
        assert done["model"] == "slides-v1" and done["meta"]["look"] == "classic"


def test_photo_with_no_picture_is_refused_by_name_before_any_browser(monkeypatch):
    store = _store({"look": "photo"})
    assert _run(store) is False
    job = store.tables["media_generations"][0]
    assert job["status"] == "error" and "Photo look is drawn on a picture" in job["error"]


def test_a_slide_studio_calls_too_full_is_drawn_in_the_classic_look_and_says_so(monkeypatch):
    def full(items, **kw):
        raise SlideError("slide 2 (e_explain): The slide is fuller than the card. Shorten it, split it into two "
                         "slides, or pick another look.")
    monkeypatch.setattr(studio_cards, "render", full)
    store = _store({"look": "era"})
    assert _run(store) is True
    job = store.tables["media_generations"][0]
    assert job["status"] == "done" and job["meta"]["look"] == "classic" and "slide 2" in job["meta"]["look_fallback"]


def test_a_browser_that_would_not_start_is_tried_again(monkeypatch):
    monkeypatch.setattr(studio_cards, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("chrome crashed")))
    store = _store({"look": "grid"}, attempts=1)
    assert _run(store) is False
    assert store.tables["media_generations"][0]["status"] == "pending"


@pytest.mark.usefixtures("any_look")
def test_the_idea_carries_its_look_to_the_slide_job():
    idea = {"id": "i1", "created_by": "u", "brief": {"look": "grid"}}
    post = {"slides": SLIDES, "stream": "regulab", "citation": "", "domain": "kosmetik", "angle": None}
    assert ideas.slide_job(idea, post, "p1")["meta"]["look"] == "grid"
    assert ideas.slide_job(idea, post, "p1")["meta"]["fit"] is True            # a Studio look fits each slide by default
    classic = {"id": "i2", "brief": {"look": "classic"}}                    # Semasa's own look, chosen
    assert ideas.slide_job(classic, post, "p1")["meta"]["fit"] is False
    # a carousel with no choice: Diari, the primary look
    assert ideas.look_of({"id": "i2", "brief": {"format": "carousel"}}) == "teal"
    # a poster never takes Diari; it starts on the house style (Wan, 16 Dec 2026: single card follows Canva too)
    assert ideas.look_of({"id": "i2", "brief": {"format": "poster", "look": "journal"}}) == "teal", "a poster never takes Diari"
    assert ideas.look_of({"id": "i2", "brief": {}}) == "teal"           # no format, no choice: a carousel, in the house style
    # no picture made: a Studio look is drawn on Studio's ground for the domain; Semasa's own look stays on paper
    assert ideas.slide_job(idea, post, "p1")["meta"]["bg"] == "lib:g_makmal02"
    assert ideas.slide_job(idea, post, "p1", bg="post_image")["meta"]["bg"] == "post_image"
    assert ideas.slide_job({"id": "i2", "brief": {"look": "classic"}}, post, "p1")["meta"]["bg"] == "none"
    # the Image look puts the picture ON the slide: with none made, a stock ground is never placed in a phone or a print
    assert ideas.slide_job({"id": "i3", "brief": {"look": "image"}}, post, "p1")["meta"]["bg"] == "none"
    li = {**post, "stream": "linkedin", "domain": None, "angle": "E"}
    assert ideas.slide_job(idea, li, "p1")["meta"]["bg"] == "lib:g_gudang01"
    for brief in ({}, None, "not a dict"):
        assert ideas.look_of({"brief": brief}) == "teal"                       # nothing chosen: a carousel, house style
    assert ideas.look_of({"brief": {"look": "holo"}}) == "classic"            # a name nobody knows: the safe drawing
    assert ideas.slide_job({"id": "i4", "brief": {"look": "threads"}}, post, "p1")["meta"] == {
        "flow": "A", "slides": SLIDES, "stream": "regulab", "design": "threads", "format": "portrait",
        "citation": "", "domain": "kosmetik", "angle": None, "bg": "none", "look": "threads", "fit": True,
    }
    assert ideas.look_of({"brief": {"look": "threads"}}) == "threads"


class _Route:
    def __init__(self, path):
        self.request = type("R", (), {"url": studio_cards.ORIGIN + path})()
        self.got = None

    def fulfill(self, status=200, **kw):
        self.got = (status, kw.get("content_type"), kw.get("body"))


@pytest.mark.parametrize("path,status", [("/index.html", 200), ("/studio.js", 200), ("/cards/fonts.css", 200),
                                         ("/cards/logo.png", 200), ("/cards/../../backend/semasa/config.py", 404),
                                         ("/cards/nothing.woff2", 404), ("/elsewhere", 404)])
def test_the_page_origin_serves_only_the_card_files(path, status):
    r = _Route(path)
    studio_cards._serve(r)
    assert r.got[0] == status


def test_the_card_files_are_in_the_checkout():
    assert studio_cards.MODULE.is_file()
    css = (studio_cards.ASSETS / "fonts.css").read_text()
    both = css + (studio_cards.ASSETS / "fragrance-fonts.css").read_text()     # Wangian's Playfair Display and Anton
    for f in (studio_cards.ASSETS / "fonts").glob("*.woff2"):
        assert f"fonts/{f.name}" in both
    for family in ("Poppins", "Instrument Sans", "JetBrains Mono", "Caveat"):
        assert f"font-family: '{family}'" in css


# --- the real drawing (needs a browser: SEMASA_CHROME=/path/to/chrome) ---------------------------

browser = pytest.mark.skipif(not os.environ.get("SEMASA_CHROME"), reason="set SEMASA_CHROME to draw in a real browser")


@browser
@pytest.mark.parametrize("stream,size", [("regulab", (1080, 1350)), ("linkedin", (1080, 1350))])
def test_grid_and_era_draw_every_slide_at_the_streams_size(stream, size):
    for look in ("grid", "era"):
        pics = studio_cards.render(SLIDES, look=look, stream=stream, eyebrow="Kosmetik", source="NPRA")
        assert [Image.open(io.BytesIO(p)).size for p in pics] == [size] * 3


@browser
def test_photo_draws_on_the_picture_and_a_design_shape_is_honoured():
    pics = studio_cards.render(SLIDES[:1], look="photo", stream="regulab", ground=_jpeg(800, 600), size=(1080, 1920))
    assert Image.open(io.BytesIO(pics[0])).size == (1080, 1920)


@browser
def test_too_much_for_the_card_fails_with_the_slide_number_never_clipped():
    # since 16 Nov 2026 a full slide first shrinks its type (auto-fit); only one that does not fit at the smallest
    # readable size is refused, so this one is far longer than it used to need to be
    long = [SLIDES[0], {"title": "Senarai panjang " * 6,
                        "points": ["Satu ayat yang agak panjang untuk mengisi ruang pada kad ini. " * 9] * 5}]
    with pytest.raises(SlideError, match="slide 2"):
        studio_cards.render(long, look="grid", stream="regulab")


@browser
def test_a_template_and_a_photograph_really_reach_the_picture_and_no_mascot_does():
    """Studio's per-slide editor, drawn for real: each choice must change the pixels, not only the settings.
    Wan, 16 Nov 2026: "remove all mascott". A pose on offer, or one chosen on an old slide, is no longer drawn."""
    from semasa import cards_library
    from semasa.media_generator import own_grounds

    def px(items, **kw):
        return Image.open(io.BytesIO(studio_cards.render(items, look="grid", stream="regulab", **kw)[0])).convert("L")

    def differs(a, b):
        from PIL import ImageChops
        return ImageChops.difference(a, b).getbbox() is not None

    base = [{"title": "Semak *dahulu*", "points": []}]           # short: a full slide makes the character stand down
    plain = px(base)
    assert not differs(plain, px(base, mascots=cards_library.mascots())), "a mascot was drawn"
    assert not differs(plain, px([{**base[0], "mascot": "wave"}], mascots=cards_library.mascots())), "a chosen pose was drawn"
    bars = [{"title": "Had", "template": "g_bars", "points": ["Malaysia | 0.5 | 0.5%", "EU | 0.4 | 0.4%"]}]
    assert differs(plain, px(bars)), "the chosen template was not used"
    ground = own_grounds(None, {"id": "t"}, [{**base[0], "bg": "lib:g_makmal02"}])
    assert differs(plain, px(ground)), "the photograph was not drawn behind the slide"


@browser
def test_text_size_and_font_choices_really_change_the_picture_and_the_default_does_not():
    """Wan, 3 Oct 2026: compact the text, change the font. A card with none of these is drawn exactly as before; each
    choice must move pixels, not only a setting. The mascot's place and size (same day) move nothing since 16 Nov 2026:
    there is no mascot to move."""
    from PIL import ImageChops

    from semasa import cards_library

    def px(items):
        return Image.open(io.BytesIO(studio_cards.render(items, look="era", stream="regulab",
                                                         mascots=cards_library.mascots())[0])).convert("L")

    def differs(a, b):
        return ImageChops.difference(a, b).getbbox() is not None

    base = [{"title": "Notifikasi *bukan* kelulusan", "template": "e_explain", "lead": "Semak selepas dipasarkan.",
             "points": ["Satu", "Dua", "Tiga"]}]
    plain = px(base)
    assert not differs(plain, px([{**base[0]}])), "the same slide drew two different pictures"
    for key, val in (("type_size", "70"), ("font", "sans"), ("font", "hand")):
        assert differs(plain, px([{**base[0], key: val}])), f"{key}={val} changed nothing"
    for key, val in (("mascot_size", "60"), ("mascot_pos", "bl"), ("mascot_pos", "bc"), ("mascot_pos", "br")):
        assert not differs(plain, px([{**base[0], key: val}])), f"{key}={val} drew a mascot"


# the twenty-one designs, each on words shaped for it (4 Oct 2026: nine added). A slide the browser calls too full raises.
SHAPES = {
    "g_title": {"note": "Semak sumber."}, "g_stat": {"points": ["245", "hari"]},
    "g_bars": {"points": ["Malaysia | 0.5 | 0.5%", "EU | 0.4 | 0.4%"]}, "g_rows": {"points": ["A | b", "C | d", "E | f"]},
    "g_table": {"points": ["I | Surat | amaran", "II | Batal | produk"]},
    "g_check": {"points": ["Senarai INCI | Setiap bahan.", "Artwork label | Bahasa betul.", "Surat pengilang"]},
    "g_myth": {"points": ["Ada nombor, sudah lulus | Nombor bukan kelulusan", "NPRA uji semua | NPRA semak maklumat"]},
    "g_steps": {"points": ["PIF | Dokumen lengkap.", "Hantar | QUEST3+.", "Nombor | Boleh jual."]},
    "e_hook": {"lead": "Padahal sudah di pasaran?", "points": ["Apa dilanggar?", "Siapa semak?"]},
    "e_explain": {"points": ["INCI | Padan formula.", "Label | Nama."]},
    "e_flow": {"points": ["Aduan | Fail dibuka.", "Sampel | Diuji."], "note": "Kos ditanggung syarikat."},
    "e_vs": {"points": ["Ujian | RM8,000", "Tarik balik | RM240,000", "Kos henti"], "note": "Contoh."},
    "e_myth": {"points": ["Bernombor bermakna lulus | Nombor bukan kelulusan."], "note": "Semak sumber."},
    "e_check": {"points": ["INCI | Padan formula.", "Label | Nama.", "Surat"], "note": "Satu tiada, lot tertahan."},
    "e_stat": {"points": ["14", "hari bekerja"], "lead": "Hantar hingga nombor.", "note": "Contoh."},
    "e_event": {"eyebrow": "Bengkel", "lead": "Notifikasi kosmetik\nbagi pemilik SME",
                "title": "*NOTIFIKASI* langkah demi langkah untuk *SME*",
                "points": ["Penceramah A | Malaysia", "Penceramah B | Singapura", "Penceramah C | Thailand"],
                "note": "Rabu 14 Okt 2026 | 10:00 – 12:00 | Bilik seminar 2", "chip": "Contoh"},
    "p_title": {}, "p_fact": {"points": ["Surat", "INCI", "Label"]}, "p_quote": {"lead": "NPRA"},
    "p_stat": {"points": ["245", "hari"]},
    "p_list": {"points": ["Surat | Pengeluar asal.", "INCI | Setiap bahan.", "Label | Betul."]},
    "p_split": {"lead": "Nombor hanya bukti.", "points": ["Semak maklumat", "Bukan ujian"]},
    "i_title": {"lead": "Anda tidak lewat.", "eyebrow": "NPRA"},
    "i_note": {"lead": "Atau guna ia untuk mempercepat semakan.", "points": ["Semoga membantu."]},
    "i_hero": {"lead": "Nombor hanya bukti.", "points": ["245 hari", "Semak maklumat"]},
    "i_step": {"eyebrow": "Langkah 5", "lead": "Satu arahan.", "points": ["Pilih Produk Baharu", "Isi maklumat"]},
    "h_poster": {"points": ["Wajib ke? | Ya", "Siapa semak | NPRA"]}, "h_hero": {"lead": "Tiga perkara."},
    "h_note": {"points": ["Surat pengilang", "Senarai INCI"]},
}
# the four poster looks (marker, torn paper, colour blocks, neon): the same five slides in each
SKIN_SHAPES = {
    "cover": {"lead": "Tiga perkara yang ramai salah faham."},
    "points": {"points": ["Pengisytiharan | oleh pemegang notifikasi", "Bukan penilaian keselamatan", "PIF mesti lengkap"],
               "note": "Tanggungjawab kekal pada pemegang."},
    "table": {"points": ["Perkara | Kosmetik | Ubat", "Dinilai sebelum pasaran | tidak | ya", "Nombor rujukan | NOT | MAL",
                         "Audit selepas pasaran | ya | ya"], "note": "Disyorkan: semak PIF sebelum iklan."},
    "pick": {"lead": "Iklan rawatan menukar kosmetik menjadi ubat.", "points": ["Semak tuntutan", "Simpan data keselamatan"]},
    "close": {"points": ["Notifikasi sah 2 tahun", "Boleh dibatalkan"], "note": "Nombor NOT ialah permulaan."},
}
SKIN_LOOKS = {"m": "marker", "t": "torn", "b": "block", "n": "neon", "d": "deck", "k": "chalk", "l": "metro", "s": "strip",
              "w": "teal", "f": "green", "x": "black"}
SHAPES.update({f"{p}_{part}": shape for p in SKIN_LOOKS for part, shape in SKIN_SHAPES.items()})
# the house styles' Canva pages (Wan, 16 Dec 2026): Semasa's own drawing of them, used when Canva cannot draw a post
HOUSE_SHAPES = {
    "time": {"points": ["19 Jan 2026 | Miconazole dilarang", "17 Nov 2027 | Had baharu genistein", "17 Nov 2028 | 4-MBC keluar"]},
    "heat": {"points": ["Perkara | 2026 | 2027", "Miconazole | Tidak dibenarkan | Tidak dibenarkan",
                        "4-MBC | Boleh | Tidak dibenarkan"]},
    "flow": {"lead": "Semak senarai INCI", "points": ["Ada miconazole? | Keluarkan", "Ada 4-MBC? | Rancang semula"]},
    "fact": {"points": ["Hari lagi", "Sebelum larangan berkuat kuasa penuh."]},
}
SHAPES.update({f"{p}_{part}": shape for p in "wfx" for part, shape in HOUSE_SHAPES.items()})


@browser
@pytest.mark.parametrize("stream,size", [("regulab", (1080, 1350)), ("linkedin", (1080, 1350))])
def test_every_template_draws_at_the_streams_size_without_a_warning(stream, size):
    assert set(SHAPES) == {t["k"] for t in cards_library.catalogue()["templates"]}, "a template with no sample here is untested"
    ground = _jpeg(900, 1100)
    for k, shape in SHAPES.items():
        look = {"g": "grid", "e": "era", "p": "photo", "i": "image", "h": "hand", **SKIN_LOOKS}[k[0]]
        slide = {"title": "Semak *dahulu*", "template": k, **shape}
        pics = studio_cards.render([slide], look=look, stream=stream, eyebrow="Kosmetik", source="NPRA",
                                   ground=ground if look in ("photo", "image") else None, mascots=cards_library.mascots())
        assert Image.open(io.BytesIO(pics[0])).size == size, k


POSTER_DECK = [
    {"title": "Notifikasi NPRA *bukan* kelulusan produk", "lead": "Tiga perkara yang ramai pengeluar kosmetik salah faham."},
    {"title": "Apa yang notifikasi sebenarnya", "points": [
        "Pengisytiharan | Pemegang notifikasi mengisytiharkan produk mematuhi Garis Panduan Kawalan Produk Kosmetik",
        "Bukan penilaian | NPRA tidak menilai keselamatan produk sebelum nombor NOT dikeluarkan"]},
    {"title": "Notifikasi lawan pendaftaran", "points": ["Perkara | Kosmetik | Ubat", "Dinilai sebelum pasaran | tidak | ya",
                                                         "Nombor rujukan | NOT | MAL", "Tuntutan rawatan | tidak | ya"]},
    {"title": "Syor: semak PIF sebelum iklan", "lead": "Iklan yang menyebut kesan rawatan menukar kosmetik menjadi ubat.",
     "points": ["Semak setiap tuntutan dengan Annex I Bahagian 8", "Simpan data keselamatan setiap bahan dalam PIF"]},
    {"title": "Nombor NOT ialah permulaan", "points": ["Notifikasi sah 2 tahun dan mesti diperbaharui"],
     "note": "Tanggungjawab kekal pada pemegang notifikasi."},
]


@browser
@pytest.mark.parametrize("look", list(SKIN_LOOKS.values()))
@pytest.mark.parametrize("stream", ["regulab", "linkedin"])
def test_a_poster_look_draws_a_whole_carousel_and_a_single_card(look, stream):
    """Wan, 16 Nov 2026: four looks, each as a single card and as a carousel, on both streams."""
    pics = studio_cards.render(POSTER_DECK, look=look, stream=stream, eyebrow="Kosmetik", source="NPRA", fit=True)
    assert [Image.open(io.BytesIO(p)).size for p in pics] == [(1080, 1350)] * 5
    assert len({bytes(p) for p in pics}) == 5, "five different slides"
    one = studio_cards.render(POSTER_DECK[2:3], look=look, stream=stream, source="NPRA")
    assert Image.open(io.BytesIO(one[0])).size == (1080, 1350)
    # the same slide twice is the same picture: the torn edges and the grain are seeded by the words, not by chance
    assert studio_cards.render(POSTER_DECK[2:3], look=look, stream=stream, source="NPRA")[0] == one[0]


@browser
@pytest.mark.parametrize("look", list(SKIN_LOOKS.values()))
def test_a_poster_look_shrinks_its_type_for_a_long_slide_and_refuses_only_what_cannot_fit(look):
    long = {"title": "Lapan perkara tentang notifikasi kosmetik yang setiap pengeluar mesti tahu",
            "points": ["Peraturan 18A mewajibkan notifikasi sebelum produk dikilang, diimport atau dijual di Malaysia"] * 8}
    # eight points: smaller type, every one drawn
    assert len(studio_cards.render([long], look=look, stream="regulab", source="NPRA")) == 1
    with pytest.raises(SlideError, match="slide 1"):       # forty cannot fit at any legible size
        studio_cards.render([{**long, "points": long["points"] * 5}], look=look, stream="regulab")


@browser
@pytest.mark.parametrize("look", ["image", *SKIN_LOOKS.values()])
def test_the_front_page_frames_the_posts_picture_and_is_complete_without_one(look):
    """Wan, 16 Nov 2026: a more impressive front page. The first slide is a poster cover: the picture on top, the hook large."""
    with_pic = studio_cards.render(POSTER_DECK, look=look, stream="regulab", ground=_jpeg(900, 1100), fit=True)
    without = studio_cards.render(POSTER_DECK, look=look, stream="regulab", fit=True)
    assert Image.open(io.BytesIO(with_pic[0])).size == (1080, 1350) and with_pic[0] != without[0]
    if look in ("teal", "green", "black"):
        # the house styles (16 Dec 2026): the closing slide is a front page too, the picture under the same veil
        assert with_pic[1:-1] == without[1:-1] and with_pic[-1] != without[-1], "the cover and the closing slide take it"
    elif look != "image":
        assert with_pic[1:] == without[1:], "only the front page takes the picture"


@browser
def test_the_info_era_front_page_fills_the_card_and_frames_the_picture():
    """Wan, 16 Nov 2026, of the ERA hook slide: "make sure no space excess, make it fill the page, can add image if possible"."""
    def ink_rows(jpeg):
        # how far down the card the dark headline ink reaches, as a share of its height
        im = Image.open(io.BytesIO(jpeg)).convert("L")
        w, h = im.size
        rows = [y for y in range(0, h, 6) if sum(1 for x in range(60, w - 60, 6) if im.getpixel((x, y)) < 70) > 8]
        return (max(rows) - min(rows)) / h if rows else 0
    cover = {"title": "Notifikasi NPRA *bukan* kelulusan produk", "lead": "Tiga perkara yang ramai salah faham."}
    deck = [cover, *POSTER_DECK[1:3]]
    plain = studio_cards.render(deck, look="era", stream="regulab", eyebrow="Kosmetik", mascots=cards_library.mascots())
    assert ink_rows(plain[0]) > 0.45, "with no picture the hook runs down more than half the card"
    pic = studio_cards.render(deck, look="era", stream="regulab", eyebrow="Kosmetik", ground=_jpeg(900, 1100),
                              mascots=cards_library.mascots())
    assert pic[0] != plain[0] and Image.open(io.BytesIO(pic[0])).size == (1080, 1350)


@browser
def test_a_slide_with_little_to_say_fills_its_card_in_the_era_image_and_hand_drawn_looks():
    """Wan, 16 Nov 2026, of an Info ERA explainer whose lower half was the mascot and nothing else: "this poster and any
    poster like this can improve or remove". The words now grow to fill the card and sit in the middle of it."""
    def spread(jpeg):
        # (first, last) row carrying dark ink, as shares of the card's height, below the logo and above the source line
        im = Image.open(io.BytesIO(jpeg)).convert("L")
        w, h = im.size
        rows = [y for y in range(int(h * 0.1), int(h * 0.9), 6)
                if sum(1 for x in range(60, w - 60, 6) if im.getpixel((x, y)) < 110) > 6]
        return (min(rows) / h, max(rows) / h) if rows else (0, 0)
    deck = [{"title": "Notifikasi NPRA *bukan* kelulusan produk", "points": []},
            {"title": "Apa yang notifikasi sebenarnya", "points": ["Pengisytiharan | oleh pemegang notifikasi",
                                                                  "Bukan penilaian | NPRA tidak menilai keselamatan"]},
            {"title": "Nombor NOT ialah permulaan", "points": ["Sah 2 tahun"]}]
    for look in ("era", "image", "hand"):
        for fit in (False, True):
            top, bottom = spread(studio_cards.render(deck, look=look, stream="regulab", eyebrow="Kosmetik", fit=fit)[1])
            assert bottom - top > 0.42, f"{look} (fit {fit}): the words cover only {bottom - top:.0%} of the card"
            assert bottom > 0.6, f"{look} (fit {fit}): the lower part of the card is empty (words end at {bottom:.0%})"
    # the chosen ERA designs grow too, and none of them cuts a long word in two to do it
    for tpl in ("e_explain", "e_flow", "e_check"):
        one = [deck[0], {**deck[1], "template": tpl}, deck[2]]
        top, bottom = spread(studio_cards.render(one, look="era", stream="regulab", eyebrow="Kosmetik")[1])
        assert bottom - top > 0.42, f"{tpl}: the words cover only {bottom - top:.0%} of the card"


@browser
def test_a_long_note_in_the_image_look_keeps_its_words_readable_and_never_sits_under_the_print():
    """The Image look's note slide: the words come first. Six long points with a picture are drawn at a reading size and the
    print gives way; two short ones leave room, and the print takes it."""
    long = [{"title": "Kulit", "points": []},
            {"title": "Apa yang perlu ada dalam PIF sebelum produk dijual di Malaysia",
             "points": ["Formula kuantitatif dan kualitatif penuh dengan nama INCI",
                        "Laporan penilaian keselamatan yang ditandatangani penilai bertauliah",
                        "Data kestabilan, spesifikasi bahan mentah dan produk siap",
                        "Bukti tuntutan untuk setiap dakwaan pada label dan iklan",
                        "Rekod kesan advers dan cara pengendalian aduan"]},
            {"title": "Tutup", "points": ["Satu ayat."]}]
    short = [long[0], {"title": "Dua perkara", "points": ["Simpan PIF", "Label ada nombor NOT"]}, long[2]]
    ground = _jpeg(900, 1100)
    with_pic = studio_cards.render(long, look="image", stream="regulab", ground=ground)[1]
    no_pic = studio_cards.render(long, look="image", stream="regulab")[1]
    assert with_pic == no_pic, "the print was drawn although the words needed the room"
    assert (studio_cards.render(short, look="image", stream="regulab", ground=ground)[1]
            != studio_cards.render(short, look="image", stream="regulab")[1]), "two short lines leave room: the print is drawn"


@browser
def test_the_dark_poster_look_is_dark_and_the_paper_ones_are_light():
    def corner(look):
        im = Image.open(io.BytesIO(studio_cards.render(POSTER_DECK[1:2], look=look, stream="linkedin")[0])).convert("L")
        return im.getpixel((540, 20))
    assert corner("neon") < 60 and corner("chalk") < 120
    assert all(corner(k) > 180 for k in ("marker", "torn", "block", "deck", "metro", "strip"))


@browser
def test_fit_draws_a_figure_slide_with_the_figure_design():
    deck = [{"title": "Kulit", "points": []}, {"title": "Tempoh purata", "points": ["14", "hari"]},
            {"title": "Langkah notifikasi", "points": ["PIF | Lengkap.", "Hantar | QUEST3+."]}]
    pics = studio_cards.render(deck, look="grid", stream="regulab", eyebrow="K", source="NPRA", fit=True)
    assert len(pics) == 3


def _pale(w=900, h=1100):
    """A light, airy ground like a studio background: pale lilac to blush, with a soft pink disc low on the right."""
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            t = (x / w + y / h) / 2
            px[x, y] = (int(226 + 26 * t), int(218 + 30 * t), int(236 + 12 * t))
    from PIL import ImageDraw
    ImageDraw.Draw(im).ellipse([w * 0.5, h * 0.62, w * 1.3, h * 1.4], fill=(238, 170, 190))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _mean_luma(png: bytes, box) -> float:
    crop = Image.open(io.BytesIO(png)).convert("L").crop(box)
    return sum(crop.get_flattened_data() if hasattr(crop, 'get_flattened_data') else crop.getdata()) / (crop.width * crop.height)


@browser
def test_a_light_ground_keeps_dark_ink_and_no_scrim_unless_a_scrim_was_chosen():
    slide = {"title": "*Semak* dahulu", "template": "e_event", **SHAPES["e_event"]}
    auto = studio_cards.render([slide], look="era", stream="regulab", ground=_pale())[0]
    assert Image.open(io.BytesIO(auto)).size == (1080, 1080)
    # the corner under the logo stays as bright as the picture: no dark scrim was laid over a light ground
    assert _mean_luma(auto, (700, 380, 1000, 520)) > 170
    chosen = studio_cards.render([{**slide, "scrim": "heavy"}], look="era", stream="regulab", ground=_pale())[0]
    assert _mean_luma(chosen, (700, 380, 1000, 520)) < 130        # Wan chose a heavy scrim on purpose: it is honoured


@browser
def test_a_light_ground_is_light_under_every_grid_and_era_design_and_every_size():
    """A carousel slide and a single card go through the same designs: none of them may grey a pale picture out."""
    for stream, size in (("regulab", (1080, 1350)), ("linkedin", (1080, 1350))):
        for k, shape in SHAPES.items():
            if k[0] not in "gei":
                continue        # Photo is a dark photograph by design; Hand-drawn and the poster looks draw no picture
            look = "grid" if k[0] == "g" else "era"
            pic = studio_cards.render([{"title": "Semak *dahulu*", "template": k, **shape}], look=look, stream=stream,
                                      eyebrow="Kosmetik", source="NPRA", ground=_pale(), mascots=cards_library.mascots())[0]
            assert Image.open(io.BytesIO(pic)).size == size
            # the right margin carries no words on any design: it shows the picture as it is, under no scrim
            assert _mean_luma(pic, (1030, 300, 1070, 700)) > 150, (k, stream)


def _solid(rgb, size=(400, 300)):
    buf = io.BytesIO()
    Image.new("RGB", size, rgb).save(buf, "JPEG", quality=90)
    return buf.getvalue()


UID = "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"


class _Bucket:
    def __init__(self, files):
        self.files = files

    def download(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]


class _Storage:
    def __init__(self, files):
        self.files = files

    def from_(self, name):
        assert name == "semasa-reference"
        return _Bucket(self.files)


class _Store:
    def __init__(self, files):
        self.storage = _Storage(files)


def test_speaker_photos_are_read_cropped_square_and_a_missing_one_is_skipped():
    from semasa import media_generator
    ok, gone = f"ref:{UID}/a.jpg", f"ref:{UID}/missing.jpg"
    store = _Store({f"{UID}/a.jpg": _solid((200, 30, 30))})
    out = media_generator.own_photos(store, [{"title": "x", "photos": f"{ok},{gone},not-a-token"}, {"title": "no photos"}])
    assert out[1] == {"title": "no photos"}                          # a slide without photos is untouched
    urls = out[0]["photo_urls"]
    assert urls[0].startswith("data:image/jpeg;base64,") and urls[1] == ""
    got = Image.open(io.BytesIO(__import__("base64").b64decode(urls[0].split(",", 1)[1])))
    assert got.size == (media_generator.PHOTO_EDGE, media_generator.PHOTO_EDGE)       # a landscape photo, cropped square
    assert len(urls) == 2                                           # the malformed third entry was dropped by the rules


@browser
def test_the_event_poster_draws_a_speakers_own_photo_in_the_round_slot_and_initials_for_the_rest():
    import base64
    red = "data:image/jpeg;base64," + base64.b64encode(_solid((220, 20, 20), (480, 480))).decode("ascii")
    slide = {"title": "*Simposium*", "template": "e_event", **SHAPES["e_event"], "photo_urls": [red, ""]}
    pic = studio_cards.render([slide], look="era", stream="regulab", ground=_pale())[0]
    left = Image.open(io.BytesIO(pic)).convert("RGB").crop((60, 540, 560, 1000))
    px = left.load()
    n = sum(1 for x in range(left.width) for y in range(left.height)
            if px[x, y][0] > 180 and px[x, y][1] < 70 and px[x, y][2] < 70)
    assert n > 2500                                                 # the first speaker's circle holds the photo
    bare = {k: v for k, v in slide.items() if k != "photo_urls"}
    plain = studio_cards.render([bare], look="era", stream="regulab", ground=_pale())[0]
    px2 = Image.open(io.BytesIO(plain)).convert("RGB").crop((60, 540, 560, 1000)).load()
    assert sum(1 for x in range(500) for y in range(460) if px2[x, y][0] > 180 and px2[x, y][1] < 70) < 50


def test_a_saved_design_on_the_job_reaches_the_renderer_and_decides_the_look(monkeypatch, _uploads):
    seen = {}
    monkeypatch.setattr(studio_cards, "render", lambda items, **kw: seen.update(kw) or [_jpeg() for _ in items])
    pack = {"look": "era", "cover": "e_hook", "accent": "#0a7c6e"}
    assert _run(_store({"look": "classic", "fit": True, "design_pack": pack})) is True
    assert seen["look"] == "era" and seen["design"] == pack            # the design's family wins over the job's look
    seen.clear()
    assert _run(_store({"look": "grid", "design_pack": {"look": "classic"}})) is True
    assert seen["look"] == "grid" and seen["design"] is None           # an unusable snapshot is ignored, the job's look stands


def _near(png: bytes, rgb, tol=18) -> int:
    px = Image.open(io.BytesIO(png)).convert("RGB")
    data = px.tobytes()
    return sum(1 for i in range(0, len(data), 3)
               if abs(data[i] - rgb[0]) < tol and abs(data[i + 1] - rgb[1]) < tol and abs(data[i + 2] - rgb[2]) < tol)


@browser
def test_a_saved_design_recolours_the_cards_and_the_next_card_gets_its_own_colours_back():
    deck = [{"title": "*Kenapa* ditarik balik", "points": ["Apa yang dilanggar?", "Siapa menyemak?"]},
            {"title": "Sebelum *notifikasi*", "points": ["INCI | Padan.", "Label | Nama.", "Surat"]},
            {"title": "Tutup", "points": ["Satu ayat."]}]
    design = {"look": "era", "cover": "e_hook", "middle": "e_check", "closing": "e_explain",
              "accent": "#0a7c6e", "paper": "#eaf3f1"}
    kw = dict(look="era", stream="regulab", eyebrow="Kosmetik", source="NPRA", mascots=cards_library.mascots())
    mine = studio_cards.render(deck, design=design, **kw)
    plain = studio_cards.render(deck, **kw)
    assert len(mine) == 3
    assert _near(mine[1], (10, 124, 110)) > 400 and _near(mine[1], (216, 35, 42)) < 100           # teal, no ERA red
    assert _near(plain[1], (216, 35, 42)) > 400 and _near(plain[1], (10, 124, 110)) < 100         # the family's own again
    assert _near(mine[0], (234, 243, 241)) > _near(plain[0], (234, 243, 241))                      # the design's paper


def _dark(png: bytes, box, limit=90) -> int:
    crop = Image.open(io.BytesIO(png)).convert("L").crop(box)
    return sum(1 for v in crop.tobytes() if v < limit)


@browser
def test_a_design_from_a_reference_pours_the_words_into_the_saved_layout():
    design = {"look": "grid", "layouts": {"main": POSTER}}
    deck = [{"title": "Notifikasi bukan kelulusan produk", "eyebrow": "Kosmetik",
             "points": ["NPRA menyemak maklumat.", "Nombor bukan tanda lulus.", "Iklan dinilai berasingan."]},
            {"title": "Apa yang disemak", "points": ["Dokumen PIF lengkap."]}]
    pics = studio_cards.render(deck, look="grid", stream="regulab", source="NPRA, Garis Panduan", design=design)
    assert [Image.open(io.BytesIO(p)).size for p in pics] == [(1080, 1080)] * 2
    # the background is the reference's pale lilac, not Studio's cream or kraft
    r, g, b = Image.open(io.BytesIO(pics[0])).convert("RGB").getpixel((540, 1000))
    assert b > 225 and r > 215 and abs(r - b) < 40, (r, g, b)
    # the headline block (dark navy ink, heavy) sits where the reference put it, and the three points below it
    assert _dark(pics[0], (60, 200, 1020, 360)) > 3000
    assert _dark(pics[0], (60, 400, 640, 760)) > 1200
    assert _dark(pics[1], (60, 400, 640, 760)) < _dark(pics[0], (60, 400, 640, 760))        # one point instead of three
    # the same layout at LinkedIn's shape, without the ws.regulab logo in the reference's logo slot
    li = studio_cards.render(deck[:1], look="grid", stream="linkedin", source="NPRA", design=design)[0]
    assert Image.open(io.BytesIO(li)).size == (1080, 1350)


@browser
def test_a_references_picture_area_shows_the_chosen_background_and_nothing_when_there_is_none():
    design = {"look": "grid", "layouts": {"main": POSTER}}
    deck = [{"title": "Satu", "points": ["a", "b", "c"]}]
    green = io.BytesIO()
    Image.new("RGB", (400, 400), (20, 160, 60)).save(green, "JPEG")
    with_pic = studio_cards.render(deck, look="grid", stream="regulab", design=design, ground=green.getvalue())[0]
    without = studio_cards.render(deck, look="grid", stream="regulab", design=design)[0]
    px = Image.open(io.BytesIO(with_pic)).convert("RGB").getpixel((830, 780))                # inside the ellipse's picture area
    assert px[1] > px[0] + 60 and px[1] > px[2] + 60, px
    bare = Image.open(io.BytesIO(without)).convert("RGB").getpixel((830, 780))
    assert abs(bare[0] - bare[1]) < 30 and bare[2] > 200, bare                  # the lilac background, no placeholder blob


@browser
def test_a_design_from_a_reference_is_drawn_as_new_artwork_with_the_logo_always_on_the_card():
    # the layout's picture area shows the background made for this draft; nothing of the reference's own picture is involved
    green = io.BytesIO()
    Image.new("RGB", (400, 400), (20, 160, 60)).save(green, "JPEG")
    straddling = {**POSTER, "covers": [{"kind": "logo", "x": 0.7, "y": 0.04, "w": 0.24, "h": 0.10}]}
    design = {"look": "grid", "layouts": {"main": straddling}}
    deck = [{"title": "Notifikasi bukan kelulusan produk", "eyebrow": "Kosmetik", "points": ["Satu.", "Dua.", "Tiga."]}]
    png = studio_cards.render(deck, look="grid", stream="regulab", design=design, ground=green.getvalue())[0]
    pic = Image.open(io.BytesIO(png)).convert("RGB")
    r, g, b = pic.getpixel((830, 780))
    assert g > r + 60 and g > b + 60, (r, g, b)                              # the new background, in the reference's picture area
    marks = [(x, y) for x in range(0, 1080, 2) for y in range(0, 1080, 2)
             if pic.getpixel((x, y))[0] < 70 and 80 < pic.getpixel((x, y))[1] < 150 and pic.getpixel((x, y))[2] < 110 and y < 160]
    assert marks and max(y for _, y in marks) - min(y for _, y in marks) > 30     # the logo, whole, in the reference's logo slot
    li = Image.open(io.BytesIO(studio_cards.render(deck, look="grid", stream="linkedin", design=design)[0])).convert("RGB")
    assert li.size == (1080, 1350)


def test_approved_wanshah_poses_replace_only_their_own_pose():
    from fakestore import FakeStore

    from semasa import cards_library

    plain = cards_library.mascots()
    assert plain and all(m["url"].startswith("/cards/") for m in plain)
    store = FakeStore(semasa_settings=[{"key": "wanshah", "value": {"poses": {
        "wave": {"url": "https://x.supabase.co/storage/v1/object/public/semasa-reference/u/wave.png"},
        "point": {"url": "http://insecure/p.png"}, "shocked": {}}}}])
    by = {m["k"]: m["url"] for m in cards_library.mascots(store)}
    assert by["wave"].startswith("https://x.supabase.co/")
    assert by["point"] == "/cards/mascots/point.webp" and by["confused"] == "/cards/mascots/confused.webp"
    assert cards_library.mascots(FakeStore(semasa_settings=[])) == plain


def test_a_broken_settings_read_never_fails_a_render():
    from semasa import cards_library

    class Boom:
        def table(self, *a):
            raise RuntimeError("no table")
    assert cards_library.mascots(Boom()) == cards_library.mascots()


@browser
def test_an_ayat_slide_is_drawn_as_the_verse_card_in_every_look_and_a_bad_one_is_refused():
    """Wan, 16 Nov 2026: "make sure can write ayat al-Quran for reminder or under fatwa". Drawn for real, with the Quran face
    (a missing face fails the render: the fonts are checked before a card is drawn)."""
    doc = json.loads((ROOT / "rules" / "quran_cases.json").read_text(encoding="utf-8"))
    words = next(c["out"] for c in doc["cases"] if c["ref"] == "2:168" and c["stream"] == "regulab" and not c["down"])
    verse = compliance.normalise_slides([{"title": "Peringatan", "points": [], **words, "ayat_ok": "1"}])[0]
    deck = [{"title": "Halal itu *perintah*", "points": []}, verse, {"title": "Tutup", "points": ["Satu ayat."]}]
    first = None
    for look in ("grid", "era", "image", "hand"):
        pics = studio_cards.render(deck, look=look, stream="regulab", eyebrow="Fatwa", source="Al-Quran")
        assert len(pics) == 3 and Image.open(io.BytesIO(pics[1])).size == (1080, 1350)
        first = first or pics[1]
        assert pics[1] == first, f"the verse card is the same picture in the {look} look"
    im = Image.open(io.BytesIO(first)).convert("L")
    dark = sum(1 for v in im.crop((100, 250, 980, 700)).resize((220, 112)).tobytes() if v < 90)
    assert dark > 400, "the Arabic is drawn (dark ink across the upper half of the card)"
    alone = studio_cards.render([verse], look="grid", stream="regulab")
    assert len(alone) == 1, "a single card can be a verse"
    en = next(c["out"] for c in doc["cases"] if c["ref"] == "2:168" and c["stream"] == "linkedin" and not c["down"])
    li = compliance.normalise_slides([{"title": "A reminder", "points": [], **en, "ayat_ok": "1"}])
    assert studio_cards.render(li, look="grid", stream="linkedin")[0] != alone[0]
    with pytest.raises(SlideError, match="has not been fetched"):
        studio_cards.render([{"title": "Peringatan", "points": [], "ayat": "2:168", "ayat_label": "Al-Baqarah 2:168"}],
                            look="grid", stream="regulab")
    long = {**verse, "ayat_ar": " ".join([verse["ayat_ar"]] * 14), "ayat_tr": " ".join([verse["ayat_tr"]] * 14)}
    with pytest.raises(SlideError, match="too long for one card"):
        studio_cards.render([long], look="grid", stream="regulab")



# --- the definition note (Wan, 22 Nov 2026) ------------------------------------------------------

FOOT = "Definisi: PIF = Fail maklumat dan bukti keselamatan kosmetik, disimpan syarikat dan ditunjukkan kepada NPRA bila diminta."


def test_a_slides_foot_reaches_the_studio_renderer_and_the_words_kept_on_the_job(monkeypatch, _uploads):
    seen = {}
    monkeypatch.setattr(studio_cards, "render", lambda items, **kw: seen.update(items=items) or [_jpeg() for _ in items])
    words = [{"title": "Cover hook", "points": []}, {"title": "Satu", "points": ["a"]},
             {"title": "Apa itu PIF", "points": ["b"], "foot": FOOT}, {"title": "Tiga", "points": ["c"]}]
    store = _store({"look": "grid", "slides": words})
    assert _run(store) is True
    assert [i.get("foot") for i in seen["items"]] == [None, FOOT, None]
    assert store.tables["media_generations"][0]["meta"]["slides"][2]["foot"] == FOOT


@browser
@pytest.mark.parametrize("look", ["grid", "era", "photo", "hand", "marker", "neon"])
def test_a_foot_is_drawn_in_every_look_without_changing_the_cards_size_or_touching_the_cover(look):
    from semasa import compliance
    deck = [{"title": "Kulit", "points": []}, {"title": "Apa itu PIF", "lead": "Satu fail.", "points": ["NPRA boleh minta PIF."]},
            {"title": "Tutup", "points": ["Sedia."]}]
    ground = _jpeg(800, 600)
    plain = studio_cards.render(deck, look=look, stream="regulab", ground=ground, source="NPRA", fit=True)
    withfoot = [deck[0], {**deck[1], "foot": FOOT}, deck[2]]
    noted = studio_cards.render(withfoot, look=look, stream="regulab", ground=ground, source="NPRA", fit=True)
    a, b = Image.open(io.BytesIO(plain[1])).convert("L"), Image.open(io.BytesIO(noted[1])).convert("L")
    assert a.size == b.size == (1080, 1350)
    from PIL import ImageChops
    band = (0, 1260, 1080, 1350)
    assert ImageChops.difference(a.crop(band), b.crop(band)).getbbox(), "the note is drawn at the foot"
    assert noted[0] == plain[0] and noted[2] == plain[2], "the cover and the closing slide carry none"
    assert compliance.normalise_slides([{"title": "x", "foot": FOOT}])[0]["foot"] == FOOT


def _jn_pic(bg, fg):
    im = Image.new("RGB", (1024, 640), bg)
    from PIL import ImageDraw
    ImageDraw.Draw(im).ellipse((330, 120, 700, 520), fill=fg)
    b = io.BytesIO()
    im.save(b, "JPEG")
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


@browser
def test_the_journal_caption_can_be_read_on_a_dark_picture_and_the_text_is_upright_and_large():
    # Wan, 5 Dec 2026: "jangan italic, besarkan saiz sikit, tulisan sekarang tak nampak": the caption was dark green on the
    # picture's own bottom edge, which on a dark picture is dark
    item = {"title": "Ringkasnya", "lead": "Produk yang dah muktamad boleh dimohon awal.",
            "note": "Mohon awal, cetak logo bila sijil ada.", "art_label": "Mohon awal, cetak kemudian"}

    def draw(bg, fg):
        return studio_cards.render([{**item, "art_url": _jn_pic(bg, fg)}], look="journal", stream="regulab", final=True)[0]
    dark, light = draw("#2b2b30", "#4b6b8b"), draw("#efe7d8", "#2f6b4f")
    d, li = (Image.open(io.BytesIO(x)).convert("RGB") for x in (dark, light))
    w, h = d.size
    # the caption strip is the lower part of the card; on the dark picture its text must be a LIGHT pixel on a dark one
    strip = d.crop((int(w * 0.2), int(h * 0.62), int(w * 0.8), int(h * 0.80)))
    lum = sorted(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in strip.getdata())
    assert lum[0] < 70 and lum[-1] > 230, "light letters on the dark strip"
    strip = li.crop((int(w * 0.2), int(h * 0.62), int(w * 0.8), int(h * 0.80)))
    lum = sorted(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in strip.getdata())
    assert lum[-1] > 200 and lum[0] < 90, "dark letters on the light strip"
    src = (ROOT / "web" / "src" / "lib" / "cards" / "studio.js").read_text(encoding="utf-8")
    jn = src[src.index("async function renderJournalCard"):src.index("/* Draw every slide.")]
    assert "italic" not in jn and "Caveat" not in jn, "no italic and no handwriting face in the Journal card"



def test_every_carousel_and_poster_look_takes_the_serif_title_and_calibri_for_its_words():
    # Wan, 6 Dec 2026: serif titles, larger, and "text font change to calibri for content, title font remain"
    src = (ROOT / "web" / "src" / "lib" / "cards" / "studio.js").read_text(encoding="utf-8")
    assert "export const TITLE_SERIF = 'Newsreader" in src and "export const BODY_SANS = 'Calibri, Carlito," in src
    assert "Patrick" not in src and "HAND_SANS" not in src
    over = src[src.index("for (const S of Object.values(SKINS)) {"):src.index("/** The skin a spec is drawn in")]
    assert "head: TITLE_SERIF" in over and "body: BODY_SANS" in over and "caps: false" in over, "every poster look, Line map too"
    assert "const HAND_HEAD = TITLE_SERIF;" in src and "const HAND_BODY = BODY_SANS;" in src
    assert "const JN_BODY = BODY_SANS;" in src
    num = src[src.index("function skNum("):src.index("function skNum(") + 3000].split("\n}\n")[0]
    assert "SK_HAND" not in num and "SK_MARK" not in num, "the point numbers too"
    jn = src[src.index("async function renderJournalCard"):src.index("/* Draw every slide.")]
    assert '"600 " + tpx + "px " + JN_SERIF' in jn and "Math.round((bare ? 112 : 96) * u)" in jn, "a larger, heavier title"
    assert "italic" not in jn and "Caveat" not in jn
    css = (ROOT / "web" / "public" / "cards" / "fonts.css").read_text(encoding="utf-8")
    assert "font-family: 'Carlito'" in css and css.count("font-family: 'Lora'") == 2 and "Patrick" not in css
    for f in ("Carlito400-latin.woff2", "Carlito700-latin.woff2", "Carlito400-latin-ext.woff2", "Carlito700-latin-ext.woff2"):
        assert (ROOT / "web" / "public" / "cards" / "fonts" / f).stat().st_size > 10_000
    # Wan, 23 Dec 2026, "Use 05 Lora": the three house styles alone take the Canva templates' faces
    house = src[src.index("if (S.house) Object.assign(S, {"):][:160]
    assert "head: HOUSE_SERIF" in house and "body: SK_TEXT" in house and "const HOUSE_SERIF = 'Lora," in src
    from semasa import slides
    assert slides.CONTENT.name == "Carlito-Regular.ttf" and slides.CONTENT.is_file()
    block = slides.layout({"title": "Aliran", "points": ["Hantar melalui QUEST"]}, "point", 900, 1.0, False)
    assert block.body_font.path.endswith("Carlito-Regular.ttf") and block.title_font.path.endswith("Fraunces-SemiBold.ttf")
    assert block.title_font.size == 76 and block.body_font.size == 44, "the classic title and words, a size larger"
