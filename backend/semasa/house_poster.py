"""The house poster and the LinkedIn carousel, in three themes: teal, green, black (Wan, 23 Dec 2026: "create 3 design theme same
like carousel, dan from there create design carousel and single card poster for linkedn but footer have my identity Ts.ChM
Muhammad
Ridzuan with linkedn logo only"). A front block with Wan's own photograph under the theme's veil, as the Canva covers have,
then the
body on the carousels' pale paper. ws.regulab carries its logo and the Canva footer band; LinkedIn carries Wan's name and the
LinkedIn
mark and nothing of ws.regulab.

The ws.regulab poster: one 4:5 picture in the carousel's frame (Wan, 23 Dec 2026: "do not use poster design as attached
anymore, create poster that adapt logo and footer like carousel, more aesthetic - have table comparison, numbering listing or flow
(either one)").

The page itself is web/src/lib/cards/housePoster.js; this module serves it to the worker's own Chrome from the checkout (the same
routed origin studio_cards.py uses, nothing fetched from the internet), lets it fit its type to the words and takes the picture.
No AI picture and no credit: the words, drawn. A poster that cannot hold its words raises SlideError and nothing is cut.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from . import studio_cards
from .house_frame import BAND
from .slides import SlideError

MODULE = studio_cards.LIB / "cards" / "housePoster.js"
SIZE = (1080, 1350)
THEMES = ("teal", "green", "black")
LAYOUTS = ("table", "list", "flow")
# The looks a POSTER is drawn in this design for: the house styles, and the hand-drawn poster it replaces.
LOOKS = (*THEMES, "hand")
MAX_SOURCE = 170                        # two lines at the foot; the whole citation is in the caption

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<script type="module">import * as P from "/housePoster.js"; window.__poster = P; window.__ready = true;</script></body></html>"""


def wants(kind: str, stream: str, look: str) -> bool:
    """A poster of either stream, and LinkedIn's single card (ws.regulab's single card is Wan's Canva fact card)."""
    return look in LOOKS and (kind == "poster" or (kind == "card" and stream == "linkedin"))


def wants_deck(kind: str, stream: str, look: str) -> bool:
    """A LinkedIn post's own carousel in a house theme (ws.regulab's is filled by Canva)."""
    return not kind and stream == "linkedin" and look in THEMES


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


def ground_for(meta_or_post: dict[str, Any], stream: str) -> bytes | None:
    """The photograph under the theme's veil: Wan's own for the post's domain (ws.regulab) or angle (LinkedIn); no AI, no
    credit."""
    from . import cards_library
    token = cards_library.default_ground(stream, meta_or_post.get("domain"), meta_or_post.get("angle"))
    return cards_library.ground_bytes(token) if token else None


def _data(ground: bytes | None) -> str:
    if not ground:
        return ""
    from .providers.cloudflare import content_type_of
    return f"data:{content_type_of(ground)};base64," + base64.b64encode(ground).decode("ascii")


def draw(pages: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[bytes]:
    """Each (slide, options for pageHtml) as JPEG bytes, all in one browser."""
    if not MODULE.is_file():
        raise SlideError("the poster file is missing from this checkout (web/src/lib/cards/housePoster.js)")
    from playwright.sync_api import sync_playwright
    out: list[bytes] = []
    with sync_playwright() as p:
        browser = studio_cards._launch(p)
        try:
            maker = browser.new_page()
            maker.route(f"{studio_cards.ORIGIN}/**", _serve)
            maker.goto(f"{studio_cards.ORIGIN}/poster.html")
            maker.wait_for_function("window.__ready === true", timeout=30_000)
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
            page.route(f"{studio_cards.ORIGIN}/**", _serve)
            for i, (slide, opts) in enumerate(pages, 1):
                full = {"assets": f"{studio_cards.ORIGIN}/cards/", "footer": f"{studio_cards.ORIGIN}/house-footer.png", **opts}
                html, fitter = maker.evaluate("([s, o]) => [window.__poster.pageHtml(s, o), window.__poster.fit.toString()]",
                                              [slide, full])
                page.goto(f"{studio_cards.ORIGIN}/poster.html")          # the pages are drawn on the origin their files come from
                page.set_content(html, wait_until="load")
                missing = page.evaluate("""async () => { await document.fonts.ready;
                    const bad = [...document.fonts].filter((f) => f.status === "error").map((f) => f.family);
                    const img = [...document.images].filter((i) => !i.naturalWidth).map((i) => i.className);
                    return [...bad, ...img]; }""")
                if missing:
                    raise SlideError("the picture's fonts or logo did not load: " + ", ".join(missing))
                got = page.evaluate(f"({fitter})()")
                if not got.get("ok"):
                    where = f"slide {i}: " if len(pages) > 1 else ""
                    raise SlideError(f"{where}{got.get('why')}: shorten its points")
                out.append(page.screenshot(type="jpeg", quality=93, clip={"x": 0, "y": 0, "width": SIZE[0], "height": SIZE[1]}))
        finally:
            browser.close()
    return out


def _theme(look: str) -> str:
    return look if look in THEMES else "teal"


def render(slide: dict[str, Any], *, look: str = "teal", eyebrow: str = "", source: str = "", stream: str = "regulab",
           ground: bytes | None = None) -> bytes:
    """The poster: one 4:5 picture, as JPEG bytes."""
    if not str(slide.get("title") or "").strip() or not slide.get("points"):
        raise SlideError("the poster needs a title and its points")
    return draw([(slide, {"kind": "poster", "theme": _theme(look), "stream": stream, "eyebrow": eyebrow,
                          "source": short_source(source), "ground": _data(ground),
                          "sourceWord": "Sumber" if stream != "linkedin" else "Source"})])[0]


def render_deck(slides_in: list[dict[str, Any]], *, look: str = "teal", eyebrow: str = "", source: str = "",
                stream: str = "linkedin", ground: bytes | None = None) -> list[bytes]:
    """A LinkedIn carousel in a house theme, 1080 x 1350: the cover, the numbered inside pages (a page whose `layout` is table,
    list
    or flow is drawn as that chart), and the takeaway on a front of its own with the source under it."""
    if len(slides_in) < 2:
        raise SlideError("a carousel needs a cover and at least one more slide")
    total, n, pages = len(slides_in), 0, []
    base = {"theme": _theme(look), "stream": stream, "ground": _data(ground),
            "sourceWord": "Sumber" if stream != "linkedin" else "Source"}
    for i, s in enumerate(slides_in):
        opts = {**base, "pager": [i + 1, total], "eyebrow": eyebrow}
        # the takeaway is a front page when it is a short closing line; one that still carries facts is an inside page
        closing = i == total - 1 and total > 2 and len(s.get("points") or []) <= 1 and not s.get("layout")
        if i == 0:
            opts["kind"] = "cover"
            s = {**s, "eyebrow": "", "points": []}
        elif closing:
            opts.update(kind="last", source=short_source(source))
        else:
            if s.get("layout") not in LAYOUTS:
                n += 1
            opts.update(kind="page", n=n, source=short_source(source) if i == total - 1 else "")
        pages.append((s, opts))
    return draw(pages)
