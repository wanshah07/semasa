"""Wan, 22 Dec 2026: the follow card ends a set, no SUMBER page, whole square comic pages, Q&A comics, teal."""
import io

from PIL import Image
from test_canva_render import CITE, DECK

from semasa import canva_render as cr
from semasa import carousel, comic, comic_writer, house_cycle


def _size(data: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(data)).size


def test_without_the_sumber_page_the_pages_count_the_comic_and_the_follow_card():
    p = cr.plan(DECK, look="teal", eyebrow="NPRA", citation=CITE, sumber=False, inserted=1, appended=1)
    assert "end" not in p.pages and "end_source" not in p.text and "end_bg" not in p.pictures
    total = len(p.pages) + 2
    assert p.text["cover_pager"] == f"01 / {total:02d}"
    assert p.text["p1_pager"].endswith(f"/ {total:02d}") and not p.text["p1_pager"].startswith("02")   # 02 is the comic


def test_a_last_slide_with_points_is_drawn_when_there_is_no_sumber_page():
    deck = DECK[:-1] + [{"title": "Akhir sekali", "lead": "Semak label.", "points": ["Nama produk."]}]
    p = cr.plan(deck, look="teal", eyebrow="NPRA", citation=CITE, sumber=False)
    assert any(v == "Akhir sekali" for k, v in p.text.items() if k.endswith("_title"))


def test_the_follow_card_is_the_size_of_the_pages_and_carries_no_count():
    assert _size(carousel.follow_jpeg(6, 7)) == (1080, 1080)


def test_a_comic_page_is_square_and_the_whole_comic_is_on_it():
    art = Image.new("RGB", (1080, 1080), (200, 30, 30))
    script = {"title": "Label sampel kena ada apa?", "source": "NPRA"}
    assert _size(comic.frame_square(art, script, episode="Siri Kak Lin Tanya · Episod 3")) == (1080, 1080)
    tall = io.BytesIO()
    Image.new("RGB", (1080, 1350), (10, 10, 10)).save(tall, "JPEG")
    assert _size(comic.squared(tall.getvalue())) == (1080, 1080)
    assert comic.squared(b"not a picture") == b"not a picture"


def test_a_carousel_comic_is_questions_and_answers():
    good = {"panels": [{"lines": [{"who": "A", "text": "Kena upload?"}, {"who": "B", "text": "Saiz biasa je."}]}] * 4}
    assert comic_writer.qa_problem(good) == ""
    one_sided = {"panels": [*good["panels"][:3], {"lines": [{"who": "B", "text": "Faham."}]}]}
    assert "panel 4" in comic_writer.qa_problem(one_sided)


def test_a_stray_asterisk_never_reaches_canva_and_the_round_is_drawn_teal():
    assert cr.plain("*Upload Label Utama") == "Upload Label Utama" and cr.plain("5 * 3 = 15") == "5 * 3 = 15"
    for house in ("green", "black"):
        assert house_cycle.brief_for(house_cycle.Turn(house=house, frame=house, place=1))["look"] == "teal"
