"""The Canva frame of the house styles, drawn with Pillow (Wan, 16 Dec 2026: "MAKE SURE TEMPLATE CANVA IMPLEMENT 100% DEKAT
SEMASA, KAK LIN TEMPLATE PUN SAMA MACAM ADA FOOTER YANG SAMA").

The three Canva carousels (Template 1 green, 2 teal, 3 black) share one frame, measured off them at 1080 wide:

  * the ws.regulab logo at the top left (60, 52), about 280 wide; white on a front page;
  * the page count "01 / 09" at the top right (18 px);
  * the small label in capitals (28 px, bold), the headline in Lora bold (Wan, 23 Dec 2026: "Use 05
    Lora"), both flush left;
  * a footer band 57 high across the foot in teal #008080 on every page of all three, carrying the channels' marks,
    "ws.regulab" (27 px, bold) and "kkmhalalconsultant.com" (24 px, bold, right) in white.

The page's renderer draws the same frame (web/src/lib/cards/studio.js, HOUSE_F / houseFooter); this file is the worker's copy for
the pictures drawn here: the brand cover, the logo card (carousel.py) and the Kak Lin poster (comic.py). LinkedIn keeps the band
and nothing on it: that stream carries no ws.regulab identity (rule 7). The band itself is
rules/brand/house-footer.png, cut from a page Canva drew; the drawn marks are only the fallback when that file is gone.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
BAND = ROOT / "rules" / "brand" / "house-footer.png"   # cut from a Canva-drawn page (22 Dec 2026)
TITLE = Path(__file__).resolve().parent / "fonts" / "Lora-Bold.ttf"      # the Canva headline's face
SANS_BOLD = TITLE.parent / "OpenSans-Bold.ttf"
SANS = TITLE.parent / "OpenSans-Regular.ttf"

M, FOOT_H, LABEL_Y, LABEL_FRONT_Y = 60, 57, 185, 330
FOOT_FILL = (0, 128, 128)            # #008080, the same on all three templates
HANDLE = "ws.regulab"
SITE = "kkmhalalconsultant.com"
WHITE = (255, 255, 255)
PAPER = (242, 242, 244)              # #F2F2F4

# INSTAGRAM'S PROFILE GRID (Wan, 25 Dec 2026: "make sure cover page fit for each platform and not cutoff/overflow") shows a post
# by its FIRST picture cut to 3:4: x 135 to 945 of a 1080 square, x 34 to 1046 of a 1080 x 1350 picture. The feed shows the whole
# picture. So a square front page keeps its words 150 from each side, and a 4:5 picture's footer comes in a little.
FRONT_M = 150
FRONT_IN, TALL_IN = (110, 120), 20                       # how far the footer's (left, right) ends come in
GRID = 3 / 4


def grid_box(size: tuple[int, int]) -> tuple[int, int]:
    """(left, right) of what the profile grid shows of a picture of this size."""
    w, h = size
    seen = min(w, h * GRID)
    return round((w - seen) / 2), round((w + seen) / 2)


def front_margin(size: tuple[int, int]) -> int:
    """The side margin of a front page, on a 1080 wide picture: more on a square one, whose sides the grid cuts."""
    return FRONT_M if size[1] < size[0] * 1.2 else M


@lru_cache(maxsize=32)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(8, int(size)))


def serif(size: float) -> ImageFont.FreeTypeFont:
    return font(str(TITLE), round(size))


def sans(size: float, bold: bool = True) -> ImageFont.FreeTypeFont:
    return font(str(SANS_BOLD if bold else SANS), round(size))


def _icons(d: ImageDraw.ImageDraw, x: int, cy: int, s: int) -> int:
    """Facebook, Instagram and Threads in white, each `s` wide, from x; returns the x after them."""
    top = cy - s // 2
    lw = max(2, round(s * 0.1))
    d.rounded_rectangle([x, top, x + s, top + s], radius=round(s * 0.22), fill=WHITE)
    f = font(str(SANS_BOLD), round(s * 0.92))
    d.text((x + s * 0.58, top + s * 0.98), "f", font=f, fill=FOOT_FILL, anchor="ms")
    ix = x + round(s * 1.45)
    d.rounded_rectangle([ix, top, ix + s, top + s], radius=round(s * 0.28), outline=WHITE, width=lw)
    r = s * 0.22
    d.ellipse([ix + s / 2 - r, cy - r, ix + s / 2 + r, cy + r], outline=WHITE, width=lw)
    dot = s * 0.07
    d.ellipse([ix + s * 0.76 - dot, top + s * 0.24 - dot, ix + s * 0.76 + dot, top + s * 0.24 + dot], fill=WHITE)
    tx = x + round(s * 2.9)
    d.ellipse([tx, top, tx + s, top + s], fill=WHITE)
    d.text((tx + s / 2, top + s * 0.8), "@", font=font(str(SANS_BOLD), round(s * 0.78)), fill=FOOT_FILL, anchor="ms")
    return x + round(s * 3.9)


def _band(left: int, right: int) -> Image.Image:
    """Wan's Canva footer band with its two ends brought in: the channel marks by `left`, the web address by `right`."""
    with Image.open(BAND) as opened:
        band = opened.convert("RGB")
    if not (left or right):
        return band
    out = Image.new("RGB", band.size, band.getpixel((4, band.height // 2)))
    out.paste(band.crop((30, 0, 420, band.height)), (30 + left, 0))
    out.paste(band.crop((700, 0, 1060, band.height)), (700 - right, 0))
    return out


def _ends(size: tuple[int, int], front: bool) -> tuple[int, int]:
    """How far the footer's ends come in on a picture of this size. An inner page of a square set is never in the grid."""
    ratio = size[1] / size[0]
    if 1.2 <= ratio < 1 / GRID:
        return TALL_IN, TALL_IN
    return FRONT_IN if front and ratio < 1.2 else (0, 0)


def band_png(size: tuple[int, int]) -> bytes:
    """The footer band for a single picture of this size, as a file (house_poster's page loads it)."""
    out = io.BytesIO()
    _band(*_ends(size, True)).save(out, "PNG")
    return out.getvalue()


def footer(img: Image.Image, stream: str = "regulab", front: bool = False) -> None:
    """The footer band across the foot of `img`, in place. ws.regulab gets Wan's Canva band itself (four channel marks), so a
    page drawn here ends exactly as a Canva page does (Wan, 22 Dec 2026: "last page CTA wajib ada footer"). `front`: the first
    picture of a square set, whose footer stays inside what the profile grid shows; a 4:5 picture's always does."""
    w, h = img.size
    k = w / 1080
    fh = round(FOOT_H * k)
    left, right = _ends((w, h), front)
    if stream != "linkedin" and BAND.exists():
        img.paste(_band(left, right).resize((w, fh), Image.Resampling.LANCZOS), (0, h - fh))
        return
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - fh, w, h], fill=FOOT_FILL)
    if stream == "linkedin":
        return
    cy = h - fh // 2
    x = _icons(d, round((40 + left) * k), cy, round(30 * k)) + round(14 * k)
    d.text((x, cy), HANDLE, font=sans(27 * k), fill=WHITE, anchor="lm")
    d.text((w - round((28 + right) * k), cy), SITE, font=sans(24 * k), fill=WHITE, anchor="rm")


def refooted(data: bytes) -> bytes:
    """A finished ws.regulab page with today's footer band painted over its own; bytes that are not a picture come back as
    they are (the page as stored is never lost for a footer)."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            page = opened.convert("RGB")
    except OSError:
        return data
    footer(page, "regulab")
    out = io.BytesIO()
    page.save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()


def pager(img: Image.Image, page: int, total: int, colour: tuple[int, int, int] = WHITE, m: int = M) -> None:
    """The page count "01 / 09" at the top right; nothing for a single picture."""
    if total <= 1:
        return
    w = img.size[0]
    k = w / 1080
    ImageDraw.Draw(img).text((w - round(m * k), round(70 * k)), f"{page:02d} / {total:02d}", font=sans(18 * k, bold=False),
                             fill=colour, anchor="ra")


def label(img: Image.Image, text: str, y: int, colour: tuple[int, int, int], m: int = M) -> None:
    """The small label in capitals, flush left; shrunk to one line, never wrapped."""
    w = img.size[0]
    k = w / 1080
    text = " ".join(str(text or "").split()).upper()
    if not text:
        return
    size = 28 * k
    while size > 14 * k and sans(size).getlength(text) > w - 2 * m * k:
        size -= 1
    ImageDraw.Draw(img).text((round(m * k), y), text, font=sans(size), fill=colour)
