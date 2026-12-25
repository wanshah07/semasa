"""Everything on a cover sits inside the 3:4 Instagram's profile grid shows (Wan, 25 Dec 2026: "make sure cover page fit for each
platform and not cutoff/overflow")."""

import io
from datetime import UTC, datetime

import pytest
from PIL import Image, ImageChops
from test_rerender import BASE, Zernio, _post, _slides, _store

from semasa import canva_render, carousel, house_frame, rerender
from semasa import media_generator as mg

NOW = datetime(2026, 11, 11, 1, 30, tzinfo=UTC)
LONG = "Senarai semak label makanan dalam Garis Panduan KKM 2023 untuk pengilang"
LABEL = "Farmaseutikal & suplemen (NPRA/PBKD)"


def outside(img: Image.Image, plain: Image.Image) -> bool:
    """True when anything drawn on `img` and not on `plain` lies outside what the grid shows."""
    left, right = house_frame.grid_box(img.size)
    box = ImageChops.difference(img.convert("RGB"), plain.convert("RGB")).convert("L").point(lambda v: 255 * (v > 24)).getbbox()
    assert box, "nothing was drawn"
    return box[0] < left or box[2] > right


def test_the_canva_cover_box_is_inside_the_grid():
    left, right = house_frame.grid_box((1080, 1080))
    assert (left, right) == (135, 945) and house_frame.grid_box((1080, 1350)) == (34, 1046)
    for name in ("cover_label", "cover_title", "cover_lead"):
        assert canva_render.SPEC["fit"][name][2] <= right - left, name
    for words in mg.ARTWORK_LABELS.values():
        kind, size, width, most, spacing = canva_render.SPEC["fit"]["cover_label"]
        assert canva_render.lines_of(words.upper(), kind, size, width, spacing) <= most, words


@pytest.mark.parametrize("look", ["teal", "green", "black"])
def test_the_pages_own_square_cover_is_inside_the_grid(look):
    """studio.js draws the same cover when Canva cannot (and in the page's preview): the same crop, measured on the picture."""
    from semasa import studio_cards
    one, none = (Image.open(io.BytesIO(studio_cards.render(
        [{"title": t, "points": []}, {"title": "B", "points": ["satu", "dua"]}], look=look, stream="regulab", eyebrow=e,
        size=(1080, 1080), final=True)[0])) for t, e in ((LONG, LABEL), ("a", "")))
    assert not outside(one, none)


@pytest.mark.parametrize("theme", ["teal", "green", "black"])
def test_semasas_own_square_cover_is_inside_the_grid(theme):
    size = (1080, 1080)
    made = carousel.house_cover(LONG, LABEL, size=size, theme=theme, pager=(1, 10))
    bare = carousel.house_ground(size, None, theme)
    bare.paste(Image.new("RGB", (1080, house_frame.FOOT_H), house_frame._band(0, 0).getpixel((4, 28))), (0, 1080 - 57))
    assert not outside(made, bare)


def test_a_tall_pictures_footer_is_inside_the_grid_and_an_inner_page_keeps_its_own():
    for size, front, safe in (((1080, 1350), False, True), ((1080, 1080), True, True), ((1080, 1080), False, False)):
        page = Image.new("RGB", size, "white")
        house_frame.footer(page, "regulab", front=front)
        bare = Image.new("RGB", size, "white")
        bare.paste(Image.new("RGB", (1080, 57), page.getpixel((4, size[1] - 28))), (0, size[1] - 57))
        assert outside(page, bare) is not safe, (size, front)
    out = Image.open(io.BytesIO(house_frame.band_png((1080, 1350))))
    assert out.size == (1080, house_frame.FOOT_H)


def test_putting_the_footer_on_twice_changes_nothing_more():
    buf = io.BytesIO()
    Image.new("RGB", (1080, 1350), (240, 240, 240)).save(buf, "PNG")
    one = Image.open(io.BytesIO(house_frame.refooted(buf.getvalue()))).convert("RGB")
    two = Image.open(io.BytesIO(house_frame.refooted(house_frame.refooted(buf.getvalue())))).convert("RGB")
    assert max(hi for _, hi in ImageChops.difference(one, two).getextrema()) < 30


# --- the waiting posts ----------------------------------------------------------------------------------------------------


def _canva(mid="m1", **meta):
    return _slides(mid, **{"look": "teal", "canva": {"pages": ["cover", "p1"]}, "sha256": ["a", "b"], "domain": "halal_my",
                           **meta})


@pytest.fixture
def bucket(monkeypatch):
    files, gone = {}, []
    monkeypatch.setattr(rerender.db, "upload_generated", lambda st, path, data, ct: files.update({path: data}) or BASE + path)
    monkeypatch.setattr(mg, "_drop_files", lambda st, i, paths: gone.extend(paths))
    monkeypatch.setattr(rerender.db, "log_event", lambda *a, **k: None)
    monkeypatch.setattr("semasa.ideas.load_settings", lambda st: {})
    return files, gone


def test_only_the_first_picture_changes_and_the_queued_copy_is_swapped(monkeypatch, bucket):
    files, gone = bucket
    seen = []
    monkeypatch.setattr(canva_render, "render", lambda c, p, **k: seen.append(p) or [b"new cover"])
    store, z = _store([_post()], [_canva()]), Zernio()
    out = rerender.run_covers(store, clients={"zernio": z}, now=NOW)
    assert out["done"] == 1 and out["failed"] == 0, out
    row, post = store.tables["media_generations"][0], store.tables["semasa_posts"][0]
    urls = row["meta"]["slide_urls"]
    assert urls[0] == row["generated_media_url"] != BASE + "old1.jpg" and urls[1] == BASE + "old2.jpg"
    assert row["status"] == "done" and row["meta"]["sha256"][1] == "b" and gone == ["old1.jpg"]
    assert list(files.values()) == [b"new cover"]
    assert post["status"] == "approved" and post["published"] == {} and (post["date"], post["slot"]) == ("2026-11-12", "13:00")
    assert len(z.deleted) == 2
    plan = seen[0]
    assert plan.pages == ["cover"] and plan.text["cover_title"] == "T" and plan.text["cover_pager"] == "01 / 02"
    assert plan.text["cover_label"] == "HALAL MALAYSIA (JAKIM/JAIN)" and plan.pictures["cover_bg"] == "ground"
    assert set(plan.pictures) == {"cover_bg", "cover_pic"}, "no photograph chosen: its topic's (cards_library.house_ground)"
    assert rerender.run_covers(store, clients={}, now=NOW)["candidates"] == 0, "done once"


def test_the_words_wan_approved_are_the_words_drawn_again(monkeypatch, bucket):
    seen = []
    monkeypatch.setattr(canva_render, "render", lambda c, p, **k: seen.append(p) or [b"x"])
    media = _canva(canva={"pages": ["cover"], "shortened": {"cover_title": "Pendek"}})
    rerender.run_covers(_store([_post(published={}, status="approved")], [media]), clients={}, now=NOW)
    assert seen[0].text["cover_title"] == "Pendek"


@pytest.mark.parametrize("why", ["canva", "sender", "soon", "sent", "ground", "dry"])
def test_a_cover_that_cannot_be_swapped_stays_as_it_is(monkeypatch, bucket, why):
    def draw(c, p, **k):
        if why == "canva":
            raise canva_render.CanvaError("down")
        return [b"new"]
    monkeypatch.setattr(canva_render, "render", draw)
    post = _post(published={"instagram": _rec_sent()} if why == "sent" else None)
    media = _canva(**({"bg": "lib:gone"} if why == "ground" else {}))
    monkeypatch.setattr(mg, "slide_ground", lambda st, row: (None, None))
    store = _store([post], [media])
    now = datetime(2026, 11, 12, 4, 0, tzinfo=UTC) if why == "soon" else NOW
    z = Zernio(fail_on="z1" if why == "sender" else None)
    out = rerender.run_covers(store, clients={"zernio": z}, now=now, dry=why == "dry")
    assert out["done"] == 0
    row = store.tables["media_generations"][0]
    assert row["meta"]["slide_urls"] == [BASE + "old1.jpg", BASE + "old2.jpg"] and row["status"] == "done"
    assert row["generated_media_url"] == BASE + "old1.jpg" and "old1.jpg" not in bucket[1]


def _rec_sent():
    return {"id": "z1", "route": "zernio", "status": "sent", "account": "a"}


def test_a_comic_or_poster_gets_its_footer_only(monkeypatch, bucket):
    buf = io.BytesIO()
    Image.new("RGB", (1080, 1350), (250, 250, 250)).save(buf, "JPEG", quality=95)

    class R:
        content = buf.getvalue()

        def raise_for_status(self):
            return None
    monkeypatch.setattr("requests.get", lambda url, timeout=0: R())
    media = _slides("m1", design="comic", look="comic", sha256=["a"])
    media["meta"].update(slide_urls=[BASE + "old1.jpg"], slide_paths=["old1.jpg"])
    store = _store([_post(status="draft", published={})], [media])
    assert rerender.run_covers(store, clients={}, now=NOW)["done"] == 1
    made = Image.open(io.BytesIO(next(iter(bucket[0].values())))).convert("RGB")
    assert made.size == (1080, 1350) and all(v > 240 for v in made.getpixel((540, 1200))) and made.getpixel((4, 1330))[0] < 40
    assert store.tables["semasa_posts"][0]["status"] == "draft"


@pytest.mark.parametrize("meta", [{"stream": "linkedin"}, {"look": "grid"}, {"canva": None}, {"carousel_page": True}])
def test_other_artwork_is_left_alone(meta):
    assert rerender._cover_todo(_canva(**meta)) == ""
