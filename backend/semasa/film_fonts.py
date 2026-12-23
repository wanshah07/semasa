"""The two faces of every film: Lora bold for titles and big numbers, Open Sans for every other word (Wan, 23 Dec 2026:
"MAKE SURE ALL SINGLE CARD, MOTION, VIDEO ALSO APPLY SAME FONTS"), the pair the Canva templates and the cards use.

The files are the repo's own (backend/semasa/fonts, SIL Open Font License), copied into the film's folder and named in the
page's own CSS, so what is drawn never depends on what the machine has installed. Names are written without quotes, so
either stack is also safe inside a style="..." attribute.
"""

from __future__ import annotations

import re
from pathlib import Path

FONTS = Path(__file__).resolve().parent / "fonts"
FILES = ("Lora-Bold.ttf", "OpenSans-Regular.ttf", "OpenSans-SemiBold.ttf", "OpenSans-Bold.ttf")
TITLE = "Lora,Open Sans,Georgia,serif"
SANS = "Open Sans,system-ui,-apple-system,Segoe UI,sans-serif"


def _face(family: str, file: str, weight: str) -> str:
    return (f'@font-face{{font-family:"{family}";src:url(assets/fonts/{file}) format("truetype");font-weight:{weight};}}')


CSS = (_face("Lora", FILES[0], "400 900") + _face("Open Sans", FILES[1], "300 500") + _face("Open Sans", FILES[2], "600")
       + _face("Open Sans", FILES[3], "700 900"))


def copy(folder: Path) -> None:
    """The font files, into the film's own assets."""
    to = folder / "assets" / "fonts"
    to.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        (to / name).write_bytes((FONTS / name).read_bytes())


# the pair, the Quran's own face, and a value set elsewhere stay as they are
_KEEP = re.compile(r"Lora|Open Sans|Amiri|Scheherazade|inherit|var\(", re.I)
_SERIF = re.compile(r"(?<!sans-)(?<!sans )\bserif\b|Georgia|Times|Playfair", re.I)


def _own(value: str) -> str:
    """A font list a film's page named, in the pair: a serif becomes the title face, anything else the sans."""
    return value if _KEEP.search(value) else TITLE if _SERIF.search(value) else SANS


def with_faces(html: str) -> str:
    """The page set in the pair, whoever wrote it: both faces declared once at the top of its head, and any other font it names
    (a film's page can be written by a model, which may forget the rule) turned into one of the two."""
    def css(m: re.Match[str]) -> str:
        return re.sub(r"(font-family\s*:\s*)([^;}]+)", lambda f: f.group(1) + _own(f.group(2)), m.group(0), flags=re.I)

    html = re.sub(r"<style\b[^>]*>.*?</style>", css, html, flags=re.I | re.S)
    html = re.sub(r'(style="[^"]*?font-family\s*:\s*)([^;"]+)', lambda f: f.group(1) + _own(f.group(2)), html, flags=re.I)
    if "assets/fonts/" + FILES[0] in html:
        return html
    out, n = re.subn(r"<head\b[^>]*>", lambda m: m.group(0) + f"\n<style>{CSS}</style>", html, count=1, flags=re.I)
    return out if n else f"<style>{CSS}</style>\n" + html
