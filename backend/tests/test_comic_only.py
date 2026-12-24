"""Every comic in one design (Wan, 24 Dec 2026: "make sure only this style comic design to be used, not other"): the clean modern
style, Kak Lin and Encik Adam, and only the picture makers that draw them as described. No network."""

import io
from datetime import UTC, datetime

import pytest
from fakestore import FakeStore
from PIL import Image

from semasa import comic, comic_daily, comic_job, comic_library, comic_sample, media_generator, rerender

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
