"""The Komik film is the Kak Lin comics' own style (Wan, 24 Dec 2026: "Lock motion video Komik to Kak Lin style too"): the
same two people, drawn by the makers that keep them the same, no stock photo, and a page without the old halftone and its red,
yellow and blue ink."""
import io

import pytest
from PIL import Image

from semasa import chatgpt_login, comic_library, motion_storyboard
from semasa import motion_gpt_images as gi
from semasa import motion_remotion as mr
from semasa import motion_skins as ms


def _jpg(size=(1536, 1024)):
    b = io.BytesIO()
    Image.new("RGB", size, (250, 240, 220)).save(b, "JPEG")
    return b.getvalue()


class Login:
    def __init__(self, on=True, fail=None):
        self.on, self.fail, self.asked = on, fail, []

    def settings(self):
        return {"enabled": self.on, "model": "gpt", "max_images": 6}

    def draw(self, prompt, size, model):
        self.asked.append((prompt, size))
        if self.fail:
            raise self.fail
        return _jpg()

    def ok(self):
        pass

    def failed(self, *_a):
        pass


class Maker:
    def __init__(self, on=True):
        self.on, self.asked = on, []

    def ready(self):
        return self.on

    def max_images(self):
        return 6

    def draw(self, prompt, *, resolution="square"):
        self.asked.append((prompt, resolution))
        return _jpg()


SCENES = [{"id": "s1", "heading": "Air minuman biasa", "lines": ["Tengok label"], "role": "fact"},
          {"id": "s2", "heading": "Bila perlu", "shot": "Kak Lin holds a plain bottle and asks Encik Adam",
           "photo": "assets/stock.jpg", "photo_credit": "Someone"},
          {"id": "brand-outro", "heading": "Follow", "photo": "assets/end.jpg"}]


@pytest.fixture(autouse=True)
def no_extra_logins(monkeypatch):
    monkeypatch.setattr(chatgpt_login, "extra_logins", lambda _store: [])


def _draw(tmp_path, design="comic", **makers):
    makers = {"login": Login(), "gemini": Maker(), "cloudflare": Maker(), "openai": Maker(), **makers}
    out, note = gi.draw_scenes(None, {"brief": "air minuman"}, SCENES, tmp_path, design=design, palette={}, ambient="",
                               resolution="portrait", style_name="Neon city", **makers)
    return out, note, makers


def test_the_look_is_the_comics_locked_style_and_its_two_people():
    lib = comic_library.library()
    style = comic_library.style_of(lib, comic_library.ONLY["style"])
    cast = comic_library.series_of(lib, comic_library.ONLY["series"])["cast"]
    assert style["prompt"] in gi.LOOK["comic"]
    assert all(cast[k]["name"] in gi.LOOK["comic"] and cast[k]["look"] in gi.LOOK["comic"] for k in "AB")
    assert "halftone" not in gi.LOOK["comic"]


def test_a_scene_is_one_wide_panel_with_their_faces_and_no_words(tmp_path):
    out, note, m = _draw(tmp_path)
    prompts = [p for p, _ in m["login"].asked]
    assert set(out) == {"s1", "s2"} and [s for _, s in m["login"].asked] == [chatgpt_login.SIZES["landscape"]] * 2
    for p in prompts:
        assert gi.COMIC_SHAPE in p and "no speech bubbles" in p and "No clear faces" not in p and "no clear faces" not in p
        assert "Neon city" not in p, "another style reference never bends the locked one"
    assert "Show the two people below" in prompts[0] and "Kak Lin holds a plain bottle" in prompts[1]
    assert "2 of 2" in note and "ChatGPT 2" in note


def test_openai_draws_what_chatgpt_cannot_and_the_free_makers_are_never_asked(tmp_path):
    login = Login(fail=chatgpt_login.ChatGPTError("limit", limit=True))
    out, note, m = _draw(tmp_path, login=login)
    assert set(out) == {"s1", "s2"} and len(login.asked) == 1 and [r for _, r in m["openai"].asked] == ["landscape"] * 2
    assert m["gemini"].asked == [] and m["cloudflare"].asked == [] and "OpenAI 2" in note


def test_nobody_to_draw_leaves_the_scenes_without_a_picture_not_with_a_stock_photo(tmp_path):
    out, note, m = _draw(tmp_path, login=Login(on=False), openai=Maker(on=False))
    assert out == {} and "neither ChatGPT nor OpenAI" in note and m["cloudflare"].asked == []
    scenes = [dict(s) for s in SCENES]
    gi.only_drawn(scenes, {"s1": {}}, "comic")
    assert not any(k in s for s in scenes for k in ("photo", "photo2", "photo_credit"))
    scenes = [dict(s) for s in SCENES]
    gi.only_drawn(scenes, {}, "chalk")
    assert scenes == SCENES, "every other style keeps its photos"


def test_other_styles_are_drawn_as_before(tmp_path):
    _out, _note, m = _draw(tmp_path, design="chalk")
    assert all(s == chatgpt_login.SIZES["portrait"] for _, s in m["login"].asked) and m["openai"].asked == []
    assert all(gi.NEVER in p and gi.COMIC_SHAPE not in p for p, _ in m["login"].asked)


def test_ready_asks_the_two_makers_only():
    off = Login(on=False)
    assert gi.ready(None, login=off, gemini=Maker(), cloudflare=Maker(), openai=Maker(False), design="comic") is False
    assert gi.ready(None, login=off, gemini=Maker(False), cloudflare=Maker(False), openai=Maker(), design="comic") is True
    assert gi.ready(None, login=off, gemini=Maker(), cloudflare=Maker(False), openai=Maker(False), design="chalk") is True


def test_the_shot_writer_is_told_to_draw_the_two_people():
    assert "no clear faces" not in motion_storyboard.COMIC_SYSTEM and "two drawn people" in motion_storyboard.COMIC_SYSTEM
    assert "one or both of the two people" in motion_storyboard.COMIC_SYSTEM and "no clear faces" in motion_storyboard.SYSTEM
    seen = []

    class LLM:
        def chat_json(self, system, user, max_tokens):
            seen.append(system)
            return {"scenes": [{"id": "s1", "shot": "Kak Lin points at a plain bottle", "mood": "curious"}]}
    for design in ("comic", "chalk"):
        motion_storyboard.write(None, {"brief": "x"}, SCENES[:1], gemini_llm=LLM(), design=design, look=gi.LOOK[design])
    assert seen == [motion_storyboard.COMIC_SYSTEM, motion_storyboard.SYSTEM]


def test_the_page_has_no_halftone_and_no_red_yellow_blue_ink():
    src = (mr.PROJECT / "src" / "Skins.jsx").read_text(encoding="utf-8")
    ground = src[src.index("const ComicGround"):src.index("const PixelGround")]
    assert "halftone" not in src and "COMIC_FILL" not in src and not any(c in ground for c in ("#E63946", "#1D4ED8", "#FFD23F"))
    assert ms.NAMES["comic"][0] == "Komik Kak Lin"


@pytest.mark.composed
@pytest.mark.parametrize("on", [True, False])
def test_a_whole_komik_film_shows_the_two_people_or_nothing(tmp_path, monkeypatch, on):
    from test_motion import NOW, FakeLLM, Store, _row, _runner, fake_speak

    from semasa import motion
    monkeypatch.setattr(motion.voice_mod, "speak", fake_speak)
    monkeypatch.setattr(gi, "OpenAIDrawer", lambda _store: Maker(on=False))
    stock = [{"id": "u1", "path": "assets/photo-1.jpg", "credit": "A / Unsplash"}]
    monkeypatch.setattr(motion, "fetch_photos", lambda *a, **k: ([dict(p) for p in stock], "photos: 1"))
    store, login = Store(), Login(on=on)
    row = _row(store, language="bm", voice="male", options={"design": "comic"})
    plan = {"title": "t", "photo_query": "lab", "scenes": [
        {"heading": f"Tajuk {i}", "lines": ["Tengok label dahulu"], "narration": "Satu dua tiga empat lima enam."}
        for i in range(4)]}
    assert motion.process(store, FakeLLM([plan]), {**row, "attempts": 1}, {"prompt": "", "cli": "0.8.188"}, runner=_runner(),
                          workdir=tmp_path, now=NOW, gpt_login=login)
    got = store.table(motion.TABLE).select("*").eq("id", row["id"]).execute().data[0]
    assert got["status"] == "done" and len(login.asked) == (4 if on else 0)
    assert ("Kak Lin pictures: 4 of 4 scenes drawn" if on else "neither ChatGPT nor OpenAI") in got["style_note"]
    assert [p["id"] for p in got["check_report"].get("photos") or []] == ([f"chatgpt-s{i}" for i in range(1, 5)] if on else [])
    assert "photo-1.jpg" not in next(tmp_path.rglob("index.html")).read_text(encoding="utf-8")
