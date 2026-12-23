"""Wan, 22 Dec 2026: the cover is the hook alone; the CTA page carries the Canva footer; a carousel's caption names its source."""

import io

from PIL import Image

from semasa import canva_render, caption_fit, carousel, glossary, house_frame, ideas

SLIDES = [{"title": "Vitamin lebih had, boleh ke?", "lead": "Tak boleh. Ada had rasmi.", "points": []},
          {"title": "Had rasmi", "lead": "Semua makanan mesti ikut had vitamin.", "points": []},
          {"title": "Semak had dulu.", "points": []}]


def near(a, b, slack=12):
    return all(abs(x - y) <= slack for x, y in zip(a, b, strict=True))


def test_the_cover_carries_the_hook_and_no_subtext():
    p = canva_render.plan(SLIDES, look="teal", eyebrow="Makanan", citation="X", sumber=False, appended=1)
    assert p.text["cover_title"] == "Vitamin lebih had, boleh ke?"
    assert p.text["cover_lead"] == ""
    assert "cover_title" not in canva_render.over_long(p)      # two lines in Wan's box


def test_a_quoted_hook_is_counted_wider_than_its_letters_and_short_hooks_fit():
    spec = canva_render.SPEC["fit"]["cover_title"]
    kind, size, width, most, spacing = spec
    lines = lambda t: canva_render.lines_of(t, kind, size, width, spacing)      # noqa: E731
    # Canva set a quoted headline wider than its letters and wrapped it once more; the allowance for quotes stays with Lora
    f = canva_render._font(kind, size)
    words = ["'" + ch * k + "'" for ch in "il.t" for k in range(8, 80)]
    near_the_edge = [t for t in words if f.getlength(t) * canva_render.SAFETY <= width and lines(t) == 99]
    assert near_the_edge, "a quoted run that only just fits by its letters is counted as too wide"
    assert lines("Pewarna rambut salon nampak macam air jernih, ramai sangka bebas kimia.") == 4 > most
    for fine in ("Boleh claim 'hospital grade'?", "Jangan tulis 'active ingredient'!", "Vitamin lebih had, boleh ke?",
                 "FEFO atau FIFO, nak guna mana?", "Dua saiz, kena upload dua?"):
        assert lines(fine) <= most, fine                        # as Canva drew them


def test_the_follow_card_ends_on_the_canva_footer():
    card = Image.open(io.BytesIO(carousel.follow_jpeg(6, 7))).convert("RGB")
    band = Image.open(house_frame.BAND).convert("RGB")
    assert card.size == (1080, 1080) and band.size == (1080, house_frame.FOOT_H)
    for xy in ((5, 30), (48, 28), (300, 30), (900, 30)):
        assert near(card.getpixel((xy[0], 1080 - house_frame.FOOT_H + xy[1])), band.getpixel(xy), 40), xy


def test_linkedin_keeps_a_bare_band():
    page = Image.new("RGB", (1080, 1350), (255, 255, 255))
    house_frame.footer(page, "linkedin")
    assert {page.getpixel((x, 1320)) for x in range(0, 1080, 7)} == {house_frame.FOOT_FILL}


def test_refooted_leaves_bytes_that_are_no_picture():
    assert house_frame.refooted(b"not a picture") == b"not a picture"


def test_source_line_has_no_address_and_no_private_label():
    assert glossary.source_line("NPRA, Garis Panduan https://npra.gov.my/x", "bm") == "Sumber: NPRA, Garis Panduan"
    assert glossary.source_line("Wan's FAQ: FIFO dan FEFO untuk stok", "bm") == "Sumber: Soalan lazim (FAQ)"
    assert glossary.source_line("NPRA", "en") == "Source: NPRA"
    assert glossary.source_line("", "bm") == ""


def test_source_line_sits_before_the_follow_line_once():
    cap = "Ayat pertama.\n\nDefinisi: PIF = fail produk.\n\nFollow untuk tip regulatori yang senang faham.\n\n#NPRA"
    text = {"bm": {"instagram": cap}}
    out = ideas.with_source(ideas.with_source(text, "NPRA", "regulab", SLIDES), "NPRA", "regulab", SLIDES)
    assert out["bm"]["instagram"].split("\n\n") == [
        "Ayat pertama.", "Definisi: PIF = fail produk.", "Sumber: NPRA",
        "Follow untuk tip regulatori yang senang faham.", "#NPRA"]


def test_source_line_only_on_a_regulab_carousel():
    text = {"bm": {"instagram": "Ayat."}}
    assert ideas.with_source(text, "NPRA", "linkedin", SLIDES) == text
    assert ideas.with_source(text, "NPRA", "regulab", []) == text


def test_trimming_keeps_the_source_line():
    cap = "Hook.\n\n" + "\n\n".join(["Ayat panjang sikit untuk isi ruang." * 3] * 12) + "\n\nSumber: NPRA\n\n#NPRA"
    out = caption_fit.fit_caption(cap, 400)
    assert caption_fit.units(out) <= 400 and "Sumber: NPRA" in out and out.endswith("#NPRA")
    chain = caption_fit.fit_thread(cap, 200, 3)
    assert "Sumber: NPRA" in chain
