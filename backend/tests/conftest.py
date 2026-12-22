import pathlib

import pytest

FIX = pathlib.Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture():
    def _read(name: str) -> str:
        return (FIX / name).read_text(encoding="utf-8")
    return _read


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """A test that reaches the internet passes or fails on the day's weather, and in CI it would
    fetch real sites. Any real HTTP call fails the test loudly instead; a test that needs a page
    patches the function that fetches it."""
    import requests

    def refuse(*a, **k):
        raise AssertionError(f"a test tried to reach the network: {a[:2]}")
    monkeypatch.setattr(requests.Session, "request", refuse)
    try:      # quran.py and the other httpx callers: a test that needs a verse passes its own client
        import httpx
        monkeypatch.setattr(httpx.Client, "send", refuse)
    except ImportError:
        pass


@pytest.fixture(autouse=True)
def no_browser_launch(monkeypatch):
    """fetch.Browser launches a real Chromium, whose egress no_network cannot see (it is not
    `requests`). A test that reaches a browser path must pass its own stand-in page_html; a real
    launch fails loudly here instead of leaking live egress under the offline guarantee. Gated
    browser tests (e.g. test_nexabot) opt in via SEMASA_CHROME and drive their own launcher, not
    fetch.Browser."""
    from semasa import fetch

    def refuse_start(self):
        raise AssertionError("a test tried to launch a real browser: pass a stand-in page_html instead")
    monkeypatch.setattr(fetch.Browser, "start", refuse_start)


@pytest.fixture(autouse=True)
def no_expert_browser(monkeypatch):
    """Expert content (semasa.experts) opens a real browser for its handles and its daily search. Under test the sweep gets no
    pages at all; a test of the reading passes its own stand-in pages to experts.sweep."""
    from semasa import experts
    monkeypatch.setattr(experts, "browse", lambda run: run({}))


@pytest.fixture(autouse=True)
def no_live_ai_questions(monkeypatch):
    """The AI team router asks gateways a live five-token question at decision time (semasa.ai_team.Live). A test that wants it
    passes its own stand-in to route(); the real one never runs under test."""
    monkeypatch.setenv("AI_TEAM_LIVE", "0")


@pytest.fixture(autouse=True)
def no_sticker_makers(monkeypatch):
    """The poster's small picture is made by Cloudflare or Unsplash (semasa.stickers.make); under test no picture is made, and a
    test of the laying passes its own sticker to stickers.lay / on_slides."""
    from semasa import stickers
    monkeypatch.setattr(stickers, "make", lambda s, subject: None)


@pytest.fixture(autouse=True)
def no_caption_floor(request, monkeypatch):
    """The writer is asked once more for a caption under its floor (ideas.CAPTION_FLOOR). Most tests feed the writer a one-line
    caption, so they run with no floor; a test marked `caption_floor` runs with the real one."""
    if "caption_floor" not in request.keywords:
        from semasa import ideas
        monkeypatch.setattr(ideas, "CAPTION_FLOOR", {})


@pytest.fixture(autouse=True)
def writer_on(request, monkeypatch):
    """Most motion tests were written for the AI writer's path. The worker composes films itself by default (26 Oct 2026),
    so those tests switch the writer back on; a test marked `composed` runs the default path."""
    if "composed" in request.keywords:
        monkeypatch.delenv("MOTION_WRITER", raising=False)
    else:
        monkeypatch.setenv("MOTION_WRITER", "1")


FITTED: dict = {}      # the length the last film was fitted to: the fake ffprobe answers with it (a film is as long as it needs)


@pytest.fixture(autouse=True)
def remember_the_fitted_length(monkeypatch):
    from semasa import motion
    real = motion.fit_scenes

    def fit(*a, **k):
        out = real(*a, **k)
        FITTED["total"] = out[1]
        return out
    monkeypatch.setattr(motion, "fit_scenes", fit)
    FITTED.clear()


@pytest.fixture(autouse=True)
def proofread_without_a_writer(request, monkeypatch):
    """The proofreader asks the writer one more question (semasa/proofread.py). Tests that count or script the writer's answers
    were written before it existed, so by default it runs its deterministic step only; `real_proofread` runs all of it."""
    if "real_proofread" in request.keywords:
        return
    from semasa import proofread
    real = proofread.proofread
    monkeypatch.setattr(proofread, "proofread", lambda llm, fields, lang: real(None, fields, lang))


@pytest.fixture(autouse=True)
def no_remotion_here(monkeypatch):
    """Whether Remotion is installed on the machine running the tests must not change what they see: its preview and its
    renders are tested on their own, with `ready` switched on and a stand-in runner."""
    from semasa import motion_remotion
    monkeypatch.setattr(motion_remotion, "ready", lambda: False)


@pytest.fixture(autouse=True)
def storyboard_approved(request, monkeypatch):
    """Every film now stops at its storyboard until Wan approves it (supabase/071, semasa/motion_review.py). Most motion tests
    were written for a whole film, so this stand-in plays Wan: when a run stops at 'review' it approves the saved storyboard,
    unchanged, and runs the worker again, exactly as the page's Approve does (the row keeps the caller's attempts). A test
    marked `storyboard_gate` runs the worker as it is and sees the stop."""
    if "storyboard_gate" in request.keywords:
        return
    from types import SimpleNamespace

    from semasa import motion
    real = motion.process
    # the storyboard's pictures are stored when it is written and fetched back once approved (Wan, 10 Nov 2026): the stand-in
    # keeps what was stored and serves it, so the approved film uses the pictures of its storyboard without the network
    stored: dict[str, bytes] = {}
    upload = motion.db.upload_generated

    def remember(db_, path, data, content_type):
        url = upload(db_, path, data, content_type)
        if path.startswith("motion/storyboard/"):
            stored[str(url)] = data
        return url

    def served(url):
        if url not in stored:
            raise OSError("not a stored storyboard picture")
        return SimpleNamespace(content=stored[url], raise_for_status=lambda: None)
    monkeypatch.setattr(motion.db, "upload_generated", remember)
    monkeypatch.setattr(motion, "picture_response", served)

    def process(store, llm, row, settings, **k):
        out = real(store, llm, row, settings, **k)
        try:
            got = store.table(motion.TABLE).select("*").eq("id", row["id"]).execute().data or []
        except Exception:  # noqa: BLE001 - a fake store without the row: nothing to approve
            return out
        if not got or got[0].get("status") != "review" or not got[0].get("storyboard"):
            return out
        stamp = "2026-11-07T00:00:00+00:00"
        store.table(motion.TABLE).update({"status": "pending", "storyboard_approved_at": stamp}).eq("id", row["id"]).execute()
        again = {**row, "storyboard": got[0]["storyboard"], "storyboard_approved_at": stamp, "status": "working",
                 "stage_times": got[0].get("stage_times") or row.get("stage_times")}
        return real(store, llm, again, settings, **k)
    monkeypatch.setattr(motion, "process", process)


@pytest.fixture(autouse=True)
def no_live_threads_browser(monkeypatch):
    """threads_web.fetch and social_web.fetch open a real Chromium on threads.com, facebook.com and instagram.com, which
    no_network cannot see (it is not `requests`). Under test they read nothing; a test of a reader passes its own page to
    its collect()."""
    from semasa import social_web, threads_web

    monkeypatch.setattr(threads_web, "fetch", lambda cfg, now=None: ([], ""))
    monkeypatch.setattr(social_web, "fetch", lambda platform, cfg, now=None: ([], ""))


@pytest.fixture(autouse=True)
def film_as_is(monkeypatch):
    """Fitting a film to its platform's shape (film_ratio) downloads it and runs ffmpeg: a publisher test sends a film address
    that is not a real file, so it takes the film as it is. test_film_ratio.py exercises the real function."""
    from semasa import film_ratio

    monkeypatch.setattr(film_ratio, "for_stream", lambda store, film, stream: film)


@pytest.fixture(autouse=True)
def no_thumbnail_downloads(monkeypatch):
    """The housekeeping run makes missing library thumbnails (semasa/thumbs.py) by downloading the picture; a test never reaches
    the network for it. A test that wants a download passes its own `fetch`."""
    from semasa import thumbs

    def refuse(url):
        raise OSError(f"no network in tests: {url}")
    monkeypatch.setattr(thumbs, "_fetch", refuse)


@pytest.fixture
def drawn_illustrations(monkeypatch):
    """A card's illustration is MANDATORY (Wan, 25 Nov 2026: "for slide/carousel/single card/cover wajib ada illustration based on
    the content"), so a slide job with no picture maker fails instead of drawing a bare card. A test that is about something else
    (the look, the ground, the squeeze, the shapes) opts in here: every slide and the cover are handed a drawing, nothing is made
    or uploaded. test_illustrated.py is the one place the pictures themselves are tested."""
    import base64
    import io

    from PIL import Image

    from semasa import illustrated
    buf = io.BytesIO()
    Image.new("RGB", (900, 600), (239, 235, 224)).save(buf, "JPEG")
    drawing = buf.getvalue()
    uri = "data:image/jpeg;base64," + base64.b64encode(drawing).decode("ascii")
    monkeypatch.setattr(illustrated, "with_art", lambda store, s, row, meta, items, stream, llm=None, **k: [
        {**it, "art_url": uri, "art_label": ""} if illustrated._has_words(it) and not it.get("ayat") else it for it in items])
    monkeypatch.setattr(illustrated, "cover_art", lambda *a, **k: drawing)
    return drawing


@pytest.fixture(autouse=True)
def blank_stem_shape_for_film_tests(request, monkeypatch):
    """Shape 18 ("___ dah mati...") was retired as unnatural (1 Dec 2026), and tests/hooked.py needs a shape that opens with a
    blank: its stem is empty, so a freeform test heading can claim it without lying about its opening words, and no other
    built-in shape can do that. Every test that is not about the retired set sees it offered again; a test that is marks
    itself `retired_shapes`."""
    if request.node.get_closest_marker("retired_shapes"):
        return
    from semasa import hook_bank
    monkeypatch.setattr(hook_bank, "RETIRED", hook_bank.RETIRED - {18})


@pytest.fixture(autouse=True)
def _numbered_hooks_unless_storyline(request, monkeypatch):
    """Posts are written as a storyline, not on a hook shape (Wan, 3 Dec 2026), and the numbered hooks stay behind
    `settings.writing.hooks`. The hook tests below that date are about that switched-on path, so they see it on; a test about the
    storyline itself marks itself `storyline` and sees the real default."""
    if request.node.get_closest_marker("storyline"):
        return
    from semasa import storyline
    monkeypatch.setattr(storyline, "hooks_on", lambda settings: True)



@pytest.fixture
def any_look(monkeypatch):
    """The other designs, as they work when ws.regulab is not held to the house format (ideas.HOUSE_ONLY)."""
    from semasa import ideas
    monkeypatch.setattr(ideas, "HOUSE_ONLY", False)
