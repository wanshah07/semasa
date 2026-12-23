"""The ws.regulab house poster: one 4:5 picture in the carousel's frame (Wan, 23 Dec 2026: "do not use poster design as attached
anymore, create poster that adapt logo and footer like carousel, more aesthetic - have table comparison, numbering listing or flow
(either one)").

The page itself is web/src/lib/cards/housePoster.js; this module serves it to the worker's own Chrome from the checkout (the same
routed origin studio_cards.py uses, nothing fetched from the internet), lets it fit its type to the words and takes the picture.
No AI picture and no credit: the words, drawn. A poster that cannot hold its words raises SlideError and nothing is cut.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import studio_cards
from .house_frame import BAND
from .slides import SlideError

MODULE = studio_cards.LIB / "cards" / "housePoster.js"
SIZE = (1080, 1350)
THEMES = ("teal", "green", "black")
# The looks a ws.regulab POSTER is drawn in this design for: the house styles, and the hand-drawn poster it replaces.
LOOKS = (*THEMES, "hand")
MAX_SOURCE = 170                        # two lines at the foot; the whole citation is in the caption

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<script type="module">import * as P from "/housePoster.js"; window.__poster = P; window.__ready = true;</script></body></html>"""


def wants(kind: str, stream: str, look: str) -> bool:
    return kind == "poster" and stream == "regulab" and look in LOOKS


def _serve(route: Any) -> None:
    path = route.request.url[len(studio_cards.ORIGIN):].split("?", 1)[0]
    if path == "/poster.html":
        return route.fulfill(status=200, content_type="text/html", body=PAGE)
    if path == "/housePoster.js":
        return route.fulfill(status=200, content_type="application/javascript", body=MODULE.read_text("utf-8"))
    if path == "/house-footer.png":
        return route.fulfill(status=200, content_type="image/png", body=Path(BAND).read_bytes())
    return studio_cards._serve(route)


def short_source(citation: str) -> str:
    """The citation as the poster's foot prints it: whole when it fits two lines, else cut at a word with an ellipsis."""
    text = " ".join(str(citation or "").split())
    return text if len(text) <= MAX_SOURCE else text[:MAX_SOURCE].rsplit(" ", 1)[0].rstrip(" ,;:(") + "…"


def render(slide: dict[str, Any], *, look: str = "teal", eyebrow: str = "", source: str = "", stream: str = "regulab") -> bytes:
    """The poster as JPEG bytes."""
    if not MODULE.is_file():
        raise SlideError("the poster file is missing from this checkout (web/src/lib/cards/housePoster.js)")
    if not str(slide.get("title") or "").strip() or not slide.get("points"):
        raise SlideError("the poster needs a title and its points")
    from playwright.sync_api import sync_playwright
    opts = {"theme": look if look in THEMES else "teal", "stream": stream, "eyebrow": eyebrow, "source": short_source(source),
            "sourceWord": "Sumber" if stream != "linkedin" else "Source",
            "assets": f"{studio_cards.ORIGIN}/cards/", "footer": f"{studio_cards.ORIGIN}/house-footer.png"}
    with sync_playwright() as p:
        browser = studio_cards._launch(p)
        try:
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
            page.route(f"{studio_cards.ORIGIN}/**", _serve)
            page.goto(f"{studio_cards.ORIGIN}/poster.html")
            page.wait_for_function("window.__ready === true", timeout=30_000)
            html, fitter = page.evaluate("([s, o]) => [window.__poster.posterHtml(s, o), window.__poster.fit.toString()]",
                                         [slide, opts])
            page.set_content(html, wait_until="load")
            missing = page.evaluate("""async () => { await document.fonts.ready;
                const bad = [...document.fonts].filter((f) => f.status === "error").map((f) => f.family);
                const img = [...document.images].filter((i) => !i.naturalWidth).map((i) => i.className);
                return [...bad, ...img]; }""")
            if missing:
                raise SlideError("the poster's fonts or logo did not load: " + ", ".join(missing))
            got = page.evaluate(f"({fitter})()")
            if not got.get("ok"):
                raise SlideError(f"{got.get('why')}: shorten its points")
            return page.screenshot(type="jpeg", quality=93, clip={"x": 0, "y": 0, "width": SIZE[0], "height": SIZE[1]})
        finally:
            browser.close()
