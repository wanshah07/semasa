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
FONTS = ROOT / "web" / "public" / "cards" / "fonts"
TITLE = Path(__file__).resolve().parent / "fonts" / "Lora-Bold.ttf"      # the Canva headline's face
SANS_BOLD = FONTS / "OpenSans700-latin.woff2"
SANS = FONTS / "OpenSans400-latin.woff2"

M, FOOT_H, LABEL_Y, LABEL_FRONT_Y = 60, 57, 185, 330
FOOT_FILL = (0, 128, 128)            # #008080, the same on all three templates
HANDLE = "ws.regulab"
SITE = "kkmhalalconsultant.com"
WHITE = (255, 255, 255)
PAPER = (242, 242, 244)              # #F2F2F4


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


def footer(img: Image.Image, stream: str = "regulab") -> None:
    """The footer band across the foot of `img`, in place. ws.regulab gets Wan's Canva band itself (four channel marks), so a
    page drawn here ends exactly as a Canva page does (Wan, 22 Dec 2026: "last page CTA wajib ada footer")."""
    w, h = img.size
    k = w / 1080
    fh = round(FOOT_H * k)
    if stream != "linkedin" and BAND.exists():
        with Image.open(BAND) as band:
            img.paste(band.convert("RGB").resize((w, fh), Image.Resampling.LANCZOS), (0, h - fh))
        return
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - fh, w, h], fill=FOOT_FILL)
    if stream == "linkedin":
        return
    cy = h - fh // 2
    x = _icons(d, round(40 * k), cy, round(30 * k)) + round(14 * k)
    d.text((x, cy), HANDLE, font=sans(27 * k), fill=WHITE, anchor="lm")
    d.text((w - round(28 * k), cy), SITE, font=sans(24 * k), fill=WHITE, anchor="rm")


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


def pager(img: Image.Image, page: int, total: int, colour: tuple[int, int, int] = WHITE) -> None:
    """The page count "01 / 09" at the top right; nothing for a single picture."""
    if total <= 1:
        return
    w = img.size[0]
    k = w / 1080
    ImageDraw.Draw(img).text((w - round(M * k), round(70 * k)), f"{page:02d} / {total:02d}", font=sans(18 * k, bold=False),
                             fill=colour, anchor="ra")


def label(img: Image.Image, text: str, y: int, colour: tuple[int, int, int]) -> None:
    """The small label in capitals, flush left; shrunk to one line, never wrapped."""
    w = img.size[0]
    k = w / 1080
    text = " ".join(str(text or "").split()).upper()
    if not text:
        return
    size = 28 * k
    while size > 14 * k and sans(size).getlength(text) > w - 2 * M * k:
        size -= 1
    ImageDraw.Draw(img).text((round(M * k), y), text, font=sans(size), fill=colour)
