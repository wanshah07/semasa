"""Every comic in one design (Wan, 24 Dec 2026: "make sure only this style comic design to be used, not other"): the clean modern
style, Kak Lin and Encik Adam, and only the picture makers that draw them as described. No network."""

import io
from datetime import UTC, datetime

import pytest
from fakestore import FakeStore
from PIL import Image

from semasa import (
    canva_render,
    comic,
    comic_daily,
    comic_job,
    comic_library,
    comic_sample,
    comic_writer,
    media_generator,
    rerender,
)

NOW = datetime(2026, 12, 24, 1, 30, tzinfo=UTC)
OWN = {"id": "pensel-kasar", "name": "Pensel kasar", "prompt": "Rough graphite pencil sketch on cream paper, heavy hatching."}


def test_the_library_is_one_style_and_one_cast_whatever_is_asked_or_saved():
    lib = comic_library.library({"styles": [OWN], "default_style": "pensel-kasar", "default_series": "nota-makmal"})
    assert [s["id"] for s in lib["styles"]] == [lib["default_style"]] == ["moden-bersih"]
    assert [s["id"] for s in lib["series"]] == [lib["default_series"]] == ["kak-lin-tanya"]
    assert comic_library.style_of(lib, "chibi-comel", OWN)["id"] == "moden-bersih"
    got = comic_library.series_of(lib, "isu-semasa-harian")
    assert got["id"] == "kak-lin-tanya" and got["cast"]["B"]["name"] == "Encik Adam"
    assert comic_daily.config({"comic_series": {"series": "isu-semasa-harian"}})["series"] == "kak-lin-tanya"


def test_only_the_gpt_picture_makers_are_asked_even_when_none_can_draw(monkeypatch):
    monkeypatch.setattr(media_generator, "has_credentials", lambda n, s, store: True)
    assert comic_job.maker_chain(None, None) == ["chatgpt", "openai"]
    assert comic_job.maker_chain(None, None, "openai") == ["openai", "chatgpt"]
    assert comic_job.maker_chain(None, None, "cloudflare") == ["chatgpt", "openai"]
    monkeypatch.setattr(media_generator, "has_credentials", lambda n, s, store: n == "cloudflare")
    assert comic_job.maker_chain(None, None) == ["openai"]            # it fails there with the reason, never a stranger


class Zernio:
    def __init__(self, fail=False):
        self.deleted, self.fail = [], fail

    def delete(self, post_id, account_id=""):
        if self.fail:
            raise RuntimeError("refused")
        self.deleted.append(post_id)


def _store(status="scheduled", date="2026-12-29", published=True, done="done"):
    rec = {"instagram": {"id": "z1", "route": "zernio", "status": "scheduled", "account": "a"}} if published else {}
    post = {"id": "p1", "stream": "regulab", "status": status, "date": date, "slot": "11:45", "media_ids": ["x", "old"],
            "published": rec, "errors": {}, "text": {"bm": {"instagram": "kapsyen"}}}
    old = {"id": "old", "mode": "slides", "status": "done", "meta": {"design": "comic", "slide_urls": ["o"]}}
    new = {"id": "new", "mode": "slides", "status": done, "created_at": "2026-12-24", "post_id": None,
           "meta": {"design": "comic", "slide_urls": ["n"], "redraw_of": "old"}}
    return FakeStore(semasa_posts=[post], media_generations=[old, new], semasa_log=[])


def test_a_scheduled_comic_gets_its_new_drawing_and_keeps_its_approval_words_and_slot():
    store, z = _store(), Zernio()
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": z}, now=NOW)
    post = store.tables["semasa_posts"][0]
    assert out["done"] == 1 and z.deleted == ["z1"]
    assert post["media_ids"] == ["x", "new"] and post["published"] == {} and post["status"] == "approved"
    assert (post["date"], post["slot"], post["text"]) == ("2026-12-29", "11:45", {"bm": {"instagram": "kapsyen"}})
    assert [m["status"] for m in store.tables["media_generations"]] == ["done", "done"]
    again = rerender.run_comics(store, {"p1"}, clients={"zernio": z}, now=NOW)
    assert again["candidates"] == 0, "the new drawing is on the post: nothing is swapped twice"


def test_a_draft_stays_a_draft():
    store = _store(status="draft", published=False)
    assert rerender.run_comics(store, {"p1"}, clients={}, now=NOW)["done"] == 1
    assert store.tables["semasa_posts"][0]["status"] == "draft"


@pytest.mark.parametrize("kind", ["refused", "close", "dry", "not drawn"])
def test_a_post_that_cannot_be_swapped_is_left_as_it_was(kind):
    store = _store(date="2026-12-24" if kind == "close" else "2026-12-29", done="processing" if kind == "not drawn" else "done")
    now = datetime(2026, 12, 24, 3, 0, tzinfo=UTC) if kind == "close" else NOW
    out = rerender.run_comics(store, {"p1"}, dry=kind == "dry", clients={"zernio": Zernio(fail=kind == "refused")}, now=now)
    post = store.tables["semasa_posts"][0]
    assert out["done"] == 0 and post["media_ids"] == ["x", "old"] and post["status"] == "scheduled" and post["published"]


def _framed(monkeypatch, art=None, ready=True):
    """A scheduled Kak Lin poster in the older Canva frame, its files, and what Canva was given to frame."""
    buf, given = io.BytesIO(), {}
    poster = Image.new("RGB", comic.POSTER, (242, 242, 244))
    poster.paste((10, 200, 30), comic_job.CANVA_BOX)
    poster.save(buf, "PNG")
    plain = io.BytesIO()
    Image.new("RGB", (1080, 1080), (250, 240, 220)).save(plain, "PNG")
    files = {"old.jpg": buf.getvalue(), "art.jpg": plain.getvalue()}

    class Bucket:
        def download(self, path):
            return files[path]

        def remove(self, paths):
            for x in paths:
                files.pop(x)

    store = _store()
    store.tables["media_generations"].pop()
    store.storage = type("S", (), {"from_": lambda self, b: Bucket()})()
    store.tables["media_generations"][0]["meta"] = {
        "design": "comic", "stream": "regulab", "citation": "Soalan lazim (FAQ)", "slide_urls": ["o"], "slide_paths": ["old.jpg"],
        "comic": {"script": comic_sample.SCRIPT, "episode": 7, "canva": {"look": "teal"}, **({"art": art} if art else {})}}

    def canva(store, row_id, c, picture, script, *a):
        if not ready:
            c["canva_fallback"] = "off"
            return None
        given.update(picture=picture, source=script["source"], args=a)
        c["canva"] = {"look": "teal", "v": comic_job.FRAME_V}
        return b"new"
    monkeypatch.setattr(comic_job, "canva_kaklin", canva)
    monkeypatch.setattr(rerender.db, "upload_generated",
                        lambda st, path, data, ct: files.setdefault(path, data) and f"https://c/{path}")
    return store, files, given


def test_an_older_frame_is_made_again_from_the_comic_on_the_poster_and_nothing_is_drawn(monkeypatch):
    store, files, given = _framed(monkeypatch)
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)
    post, row = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert out["done"] == 1 and post["media_ids"] == ["x", "old"] and post["status"] == "approved" and post["published"] == {}
    assert given["picture"].size == (838, 837) and given["picture"].getextrema() == ((10, 10), (200, 200), (30, 30))
    assert row["status"] == "done" and row["generated_media_url"] == row["meta"]["slide_urls"][0] != "o"
    assert "old.jpg" not in files and row["meta"]["slide_paths"][0] in files
    assert rerender.run_comics(store, {"p1"}, clients={}, now=NOW)["candidates"] == 0


def test_the_kept_drawing_gets_the_scripts_words_again(monkeypatch):
    store, _files, given = _framed(monkeypatch, art={"path": "art.jpg", "wordless": True})
    assert rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)["done"] == 1
    assert given["picture"].size == (1080, 1080) and given["picture"].convert("L").getextrema()[0] < 60, "the bubbles are on it"


def test_a_frame_canva_cannot_make_leaves_the_post_queued_with_its_poster(monkeypatch):
    store, files, _ = _framed(monkeypatch, ready=False)
    z = Zernio()
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": z}, now=NOW)
    assert out["failed"] == 1 and "Canva could not frame it" in out["lines"][0] and z.deleted == [] and "old.jpg" in files
    assert store.tables["semasa_posts"][0]["status"] == "scheduled"


def _bare(monkeypatch, frame="", size=comic.POSTER):
    """A scheduled poster from before the Canva frame: no meta.comic.canva and no kept drawing."""
    store, files, given = _framed(monkeypatch)
    buf = io.BytesIO()
    poster = Image.new("RGB", size, (6, 67, 41) if frame else (255, 255, 255))
    poster.paste((10, 200, 30), comic_job.HOUSE_BOX if frame else comic_job.PLAIN_BOX)
    poster.save(buf, "PNG")
    files["old.jpg"] = buf.getvalue()
    c = store.tables["media_generations"][0]["meta"]["comic"]
    c.pop("canva")
    if frame:
        c["frame"] = frame
    return store, files, given


@pytest.mark.parametrize("frame", ["", "green"])
def test_the_white_and_the_dark_posters_are_framed_again_too(monkeypatch, frame):
    store, _files, given = _bare(monkeypatch, frame)
    assert rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)["done"] == 1
    assert given["picture"].getextrema() == ((10, 10), (200, 200), (30, 30)), "the whole comic, and nothing of the old frame"
    assert store.tables["semasa_posts"][0]["status"] == "approved"
    assert rerender.run_comics(store, {"p1"}, clients={}, now=NOW)["candidates"] == 0


def test_a_poster_of_another_size_is_left_alone(monkeypatch):
    store, _files, _ = _bare(monkeypatch, size=(1080, 1080))
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)
    assert out["failed"] == 1 and store.tables["semasa_posts"][0]["status"] == "scheduled"


def _carousel(monkeypatch, **meta):
    store, files, _ = _bare(monkeypatch)
    files.update({"c0.jpg": b"0", "c1.jpg": b"1", "c2.jpg": b"2"})
    job = {**store.tables["media_generations"][0], "id": "job"}
    job["meta"]["carousel_page"] = True
    car = {"id": "car", "mode": "slides", "status": "done", "generated_media_url": "u0", "meta": {
        "stream": "regulab", "comic_page_job": "job", "comic_pages": 1, "canva": {"pages": ["cover", "p1"]},
        "slide_urls": ["u0", "u1", "u2"], "slide_paths": ["c0.jpg", "c1.jpg", "c2.jpg"], "sha256": ["a", "b", "c"], **meta}}
    store.tables["media_generations"] = [job, car]
    store.tables["semasa_posts"][0]["media_ids"] = ["car"]
    return store, files, car


def test_only_the_comic_page_of_a_carousel_is_changed(monkeypatch):
    store, files, car = _carousel(monkeypatch)
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)
    row = next(m for m in store.tables["media_generations"] if m["id"] == "car")
    post = store.tables["semasa_posts"][0]
    assert out["done"] == 1 and post["status"] == "approved" and post["media_ids"] == ["car"] and post["slot"] == "11:45"
    m = row["meta"]
    assert (m["slide_urls"][0], m["slide_urls"][2], m["sha256"][0], m["sha256"][2]) == ("u0", "u2", "a", "c")
    assert m["slide_urls"][1] != "u1" and m["sha256"][1] != "b" and row["generated_media_url"] == "u0"
    assert "c1.jpg" not in files and {"c0.jpg", "c2.jpg"} <= set(files)
    page = Image.open(io.BytesIO(files[m["slide_paths"][1]]))
    assert page.size == (1080, 1080)
    assert rerender.run_comics(store, {"p1"}, clients={}, now=NOW)["candidates"] == 0


def test_a_wordless_drawing_gets_todays_words_on_its_carousel_page(monkeypatch):
    store, files, _ = _carousel(monkeypatch)
    comic_meta = store.tables["media_generations"][0]["meta"]["comic"]
    comic_meta["art"] = {"path": "art.jpg", "wordless": True}
    comic_meta["script"] = {k: v for k, v in comic_meta["script"].items() if k not in ("cast", "names")}      # as it is stored
    assert rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)["done"] == 1
    path = store.tables["media_generations"][1]["meta"]["slide_paths"][1]
    page = Image.open(io.BytesIO(files[path])).convert("RGB")
    r, g, b = page.getpixel((540, 560))
    assert r > 230 and g > 220 and b > 190, "the kept drawing, not the old poster (green here)"


def test_a_comic_whose_drawn_words_are_long_is_framed_again_all_the_same(monkeypatch):
    store, _files, given = _bare(monkeypatch)
    lines = [{"who": "A", "text": "perkataan panjang " * 12}, {"who": "B", "text": "jawapan " * 20}]
    panels = [{"scene": "s", "lines": lines}] * 4
    store.tables["media_generations"][0]["meta"]["comic"]["script"] = {"title": "Tajuk", "panels": panels}
    out = rerender.run_comics(store, {"p1"}, clients={"zernio": Zernio()}, now=NOW)
    assert out["done"] == 1 and given["source"] == "Sumber: Soalan lazim (FAQ)"


@pytest.mark.parametrize("meta", [{"comic_pages": 0}, {"comic_page_jobs": ["job", "b"]}, {"stream": "linkedin"},
                                  {"slide_paths": ["c0.jpg"]}])
def test_a_carousel_whose_comic_page_is_not_certain_is_not_touched(monkeypatch, meta):
    store, _files, _ = _carousel(monkeypatch, **meta)
    assert rerender.run_comics(store, {"p1"}, clients={}, now=NOW)["candidates"] == 0


@pytest.mark.parametrize(("written", "printed"), [
    ("Dokumen rujukan akuan makanan, hlm 17. Penerbit dokumen tidak dinyatakan dalam sumber.",
     "Sumber: Dokumen rujukan akuan makanan, hlm 17."),
    ("PubMed, “Persistence of siloxanes.” Authors, year and DOI tidak diberikan dalam SOURCE.",
     "Sumber: PubMed, “Persistence of siloxanes.”"),
    ("Regulation 3A, daripada dokumen peraturan makanan dalam rujukan Wan. Halaman tidak dinyatakan dalam sumber.",
     "Sumber: Regulation 3A."),
    ("Akta Makanan 1983, Seksyen 23, hlm 4", "Sumber: Akta Makanan 1983, Seksyen 23, hlm 4"),
    ("Penulis tidak dinyatakan dalam sumber.", "")])
def test_the_writers_notes_are_not_printed_as_a_source(written, printed):
    assert comic_writer.source_line(written, "regulab") == printed


def test_a_source_too_long_for_its_box_is_cut_at_a_word_and_keeps_the_frame():
    long = "Journal of Oleo Science, " + "Effects of Bamboo Shoot Sheath Extract on Skin Barrier Parameters in a Mouse Model " * 3
    plan = canva_render.plan_kaklin(look="teal", series="Kak Lin Tanya", episode="EP 1", title="Tajuk", source=long, strict=False)
    canva_render.trim_source(plan)
    assert plan.text["kl_source"].endswith("…") and "kl_source" not in canva_render.over_long(plan)
    assert long.startswith(plan.text["kl_source"].removeprefix("Sumber: ").rstrip("…"))
