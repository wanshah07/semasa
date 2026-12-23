"""Carousel slides, drawn here with Pillow: words in, JPEGs out. No AI, no cost per slide.

The words come from the draft (`semasa_posts.slides`, written by the writer and edited by Wan);
a render job (`media_generations`, mode `slides`) carries a SNAPSHOT of them, so the pictures are
exactly what was asked for and the page can tell when the words have moved on since.

Rules carried over from ws.regulab Studio, each one learned the hard way:
  * every word is kept. A slide that cannot fit at the smallest type size FAILS the render with
    the slide named; it is never cut, and nothing (not the badge, not a picture) costs a point;
  * a token too wide for the column (a MAL number, a DOI, a long reference) is split by
    character instead of running off the edge;
  * `*word*` is emphasis: drawn in the accent colour, and the asterisks never reach the picture;
  * the content block is centred between the header and the footer. That is only safe because
    nothing here sizes itself off where the block starts;
  * ws.regulab: the website is on the artwork footer and nowhere else. LinkedIn: no ws.regulab
    identity at all, no logo, no website, no name;
  * the closing slide carries the source line, so the instrument is on the artwork.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import compliance

FONTS = Path(__file__).resolve().parent / "fonts"
# the ws.regulab logo, trimmed to its ink
BRAND_LOGO = Path(__file__).resolve().parents[2] / "web" / "public" / "cards" / "logo-ink.png"
# Lora for the title, Open Sans for every other word, as on every card and film (Wan, 23 Dec 2026)
DISPLAY = FONTS / "Lora-Bold.ttf"
BODY = FONTS / "OpenSans-Regular.ttf"
BODY_BOLD = FONTS / "OpenSans-SemiBold.ttf"
CONTENT = BODY

# 4:5 on both streams (24 Oct 2026): Instagram's portrait grid cut the square ws.regulab cards at the sides
SIZES = {"regulab": (1080, 1350), "linkedin": (1080, 1350)}
# The Design tab's shapes (web/src/pages/DesignTab.jsx): a feed square, a 4:5 portrait poster and a 9:16 story.
FORMATS = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920)}

# The regulab theme of the page (web/src/design/themes/regulab.css), so the cards look like home.
PAPER = (250, 247, 242)
INK = (28, 25, 23)
MUTED = (120, 113, 108)
ACCENT = (176, 121, 42)
LINE = (230, 221, 206)
ON_GROUND_INK = (255, 255, 255)
ON_GROUND_MUTED = (226, 222, 216)
ON_GROUND_ACCENT = (246, 206, 160)

MARGIN = 88
HEAD_H = 64            # eyebrow + counter row
FOOT_H = 64            # the ws.regulab website row (kept on LinkedIn as plain margin)
MIN_SCALE = 0.5         # 6 Dec 2026: was 0.55; the base sizes grew by a tenth, so the smallest drawn size stays where it was
SCALE_STEP = 0.05

_EMPH = re.compile(r"\*([^*\n]+)\*")


class SlideError(ValueError):
    """A render that must not go ahead; the message is shown to Wan on the job."""


# --- the words ----------------------------------------------------------------------

def normalise(raw: Any) -> list[dict[str, Any]]:
    """Force [{title, points[]}] with sane limits; empty slides are dropped. One definition,
    shared with the compliance scan (and mirrored in the page), so all three agree."""
    return compliance.normalise_slides(raw)


def same_words(a: Any, b: Any) -> bool:
    """True when two slide lists carry the same words (what the scan and the page compare)."""
    return compliance.slides_key(a) == compliance.slides_key(b)


# --- layout ---------------------------------------------------------------------------

@dataclass
class Run:
    text: str
    emph: bool


@dataclass
class Line:
    runs: list[Run] = field(default_factory=list)
    width: float = 0.0


def tokens(text: str) -> list[Run]:
    """Words with an emphasis flag. A matched *pair* on one line is a marker; a lone * is text."""
    out: list[Run] = []
    pos = 0
    for m in _EMPH.finditer(text):
        out += [Run(w, False) for w in text[pos:m.start()].split()]
        out += [Run(w, True) for w in m.group(1).split()]
        pos = m.end()
    out += [Run(w, False) for w in text[pos:].split()]
    return out


def strip_emphasis(text: str) -> str:
    return _EMPH.sub(r"\1", text)


# Pillow draws nothing at all for a letter a face does not have, so a cover read "EFSA semak enzyme -amilase" (23 Dec 2026). Lora
# has no Greek and no subscripts: written out in a title. Open Sans has them. Neither has an arrow or a tick.
_GREEK = str.maketrans({"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ω": "omega", "λ": "lambda",
                        "μ": "µ", "Ω": "ohm", **{chr(0x2080 + i): str(i) for i in range(10)}})
_SIGNS = str.maketrans({"→": "›", "⇒": "›", "←": "‹", "✓": "√", "✔": "√", "✗": "×", "↑": "+", "↓": "−"})


def drawable(text: Any, font: ImageFont.FreeTypeFont) -> str:
    """The text with every letter this font would leave blank written another way."""
    said = str(text or "").translate(_SIGNS)
    return said.translate(_GREEK) if "Lora" in str(getattr(font, "path", "")) else said


def hard_split(word: str, font: ImageFont.FreeTypeFont, width: float) -> list[str]:
    """Split a token wider than the column by character. A token that fits is returned whole."""
    if font.getlength(word) <= width:
        return [word]
    parts, cur = [], ""
    for ch in word:
        if cur and font.getlength(cur + ch) > width:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def wrap(text: str, font: ImageFont.FreeTypeFont, width: float) -> list[Line]:
    space = font.getlength(" ")
    lines: list[Line] = []
    cur = Line()
    for run in tokens(drawable(text, font)):
        for piece in hard_split(run.text, font, width):
            w = font.getlength(piece)
            add = w if not cur.runs else space + w
            if cur.runs and cur.width + add > width:
                lines.append(cur)
                cur = Line()
                add = w
            cur.runs.append(Run(piece, run.emph))
            cur.width += add
    if cur.runs:
        lines.append(cur)
    return lines


@dataclass
class Block:
    """One laid-out slide body: title lines, then points, at one scale."""
    title_font: ImageFont.FreeTypeFont
    body_font: ImageFont.FreeTypeFont
    title: list[Line]
    points: list[list[Line]]
    title_lh: int
    body_lh: int
    gap_title: int
    gap_point: int
    bullet: bool

    @property
    def height(self) -> int:
        h = len(self.title) * self.title_lh
        if self.points:
            if self.title:
                h += self.gap_title
            h += sum(len(p) * self.body_lh for p in self.points) + self.gap_point * (len(self.points) - 1)
        return h


def _font(path: Path, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), max(8, round(size)))


def layout(slide: dict[str, Any], kind: str, width: int, scale: float, tall: bool) -> Block:
    # "single" is a poster or a lone card: one picture carrying a headline, its points and the source
    base_title = {"cover": 100 if not tall else 108, "point": 76, "close": 76, "single": 92 if not tall else 100}[kind]
    # Open Sans at 40 reads as large as Calibri did at 44
    base_body = {"cover": 38, "point": 40, "close": 40, "single": 40}[kind]
    tf = _font(DISPLAY, base_title * scale)
    bf = _font(CONTENT, base_body * scale)
    bullet = kind != "cover" and len(slide["points"]) > 1
    indent = round(34 * scale) if bullet else 0
    title = wrap(slide["title"], tf, width) if slide["title"] else []
    points = [wrap(p, bf, width - indent) for p in slide["points"]]
    return Block(tf, bf, title, points, title_lh=round(tf.size * 1.12), body_lh=round(bf.size * 1.34),
                 gap_title=round(34 * scale), gap_point=round(22 * scale), bullet=bullet)


# AUTO-FIT (Wan, 16 Nov 2026: "for all poster, single card, comic, image make auto-fit application"). A slide that is too full
# has always shrunk here (fit, down to MIN_SCALE) and failed by name when it still did not fit. The other half was weak: a
# poster of three words and one point grew to 1.35 at most and sat in the upper third of a bare card. The ceilings are higher
# now, a slide starts growing sooner, and growth stops before it would cut a word in two (pieces).
FILL_FROM = 0.6           # a slide whose words take less than this share of the room is "empty": its type grows
FILL_TARGET = 0.82        # ... until the words take this share of the room (a hook, the cover, grows the most)
# the hook (the cover) is drawn very large; a slide with a lead and three points already fills its card and is not touched
FILL_MAX = {"cover": 3.0, "single": 2.4, "point": 2.4, "close": 2.4}


def pieces(block: Any) -> int:
    """How many drawn pieces a laid-out block has. A word wider than the column is split by character (hard_split), so a
    block with more pieces than the same words had at a smaller size has a word cut in two."""
    return sum(len(ln.runs) for ln in block.title) + sum(len(ln.runs) for pt in block.points for ln in pt)


def fit(slide: dict[str, Any], kind: str, width: int, height: int, tall: bool) -> Block:
    scale = 1.0
    while scale >= MIN_SCALE - 1e-9:
        block = layout(slide, kind, width, scale, tall)
        if block.height <= height:
            return _fill(slide, kind, width, height, tall, block)
        scale = round(scale - SCALE_STEP, 2)
    raise SlideError("too long to fit even at the smallest type size; shorten it or split it into two slides")


def _fill(slide: dict[str, Any], kind: str, width: int, height: int, tall: bool, block: Block) -> Block:
    """A card that looks empty is drawn bigger (Wan, 9 Nov 2026: "make sure takde carousel or card yang empty ... Hook make sure
    besar"). Only a slide that fit at the normal size and fills under FILL_FROM of its room grows: the largest scale, in 0.05
    steps up to the kind's ceiling, at which it still fits inside FILL_TARGET of the room. Dense slides never change."""
    if height <= 0 or block.height >= FILL_FROM * height:
        return block
    whole = pieces(block)
    scale = FILL_MAX.get(kind, 1.35)
    while scale > 1.0 + 1e-9:
        bigger = layout(slide, kind, width, scale, tall)
        if bigger.height <= FILL_TARGET * height and pieces(bigger) == whole:      # fills the room and cuts no word in two
            return bigger
        scale = round(scale - SCALE_STEP, 2)
    return block


# --- drawing --------------------------------------------------------------------------

def cover_fit(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    w, h = size
    src = img.convert("RGB")
    ratio = max(w / src.width, h / src.height)
    src = src.resize((max(w, round(src.width * ratio)), max(h, round(src.height * ratio))), Image.LANCZOS)
    left, top = (src.width - w) // 2, (src.height - h) // 2
    return src.crop((left, top, left + w, top + h))


LIGHT_LUMA = 168          # the 40th percentile of a picture's brightness (0-255) above which it counts as a light ground


def ground_is_light(photo: Image.Image) -> bool:
    """A pale, airy picture (a studio gradient, a glass sphere on blush): dark ink reads on it and a dark scrim would only
    turn it grey. The same test as groundIsLight in web/src/lib/cards/studio.js, so every look treats a ground alike."""
    small = photo.convert("L").resize((32, 32), Image.BILINEAR)
    vals = sorted(small.tobytes())
    return vals[int(len(vals) * 0.4)] >= LIGHT_LUMA


GROUND_BLUR = 70           # the blur radius is the shorter side divided by this: 1080 px gives about 15
GROUND_CONTRAST = 0.72     # 1.0 is the picture as it is; lower pulls it toward flat grey


def soften_ground(photo: Image.Image) -> Image.Image:
    """A photograph under words is blurred and flattened first (Wan, 8 Nov 2026: "for any slide design which using photo as
    background, make the photo blur or less contrast so the wording still clear to read"): a sharp, contrasty picture puts edges
    and highlights across the letters even under a scrim. The same idea as coverSoft in web/src/lib/cards/studio.js."""
    radius = max(2.0, min(photo.size) / GROUND_BLUR)
    soft = photo.filter(ImageFilter.GaussianBlur(radius))
    return ImageEnhance.Contrast(soft).enhance(GROUND_CONTRAST)


def background(size: tuple[int, int], ground: bytes | None) -> tuple[Image.Image, bool]:
    """(canvas, on_ground). A ground is a photograph under a dark scrim, so white ink reads on it, unless it is a LIGHT
    picture: then it keeps dark ink under a faint white veil (Wan, 4 Oct 2026: the same background on every kind of post)."""
    w, h = size
    if ground:
        try:
            from .images import open_upright
            photo = soften_ground(cover_fit(open_upright(ground), size))
        except Exception as exc:  # noqa: BLE001 - a bad ground is reported, never drawn half
            raise SlideError(f"the background picture could not be opened ({type(exc).__name__})") from exc
        if ground_is_light(photo):
            return Image.blend(photo, Image.new("RGB", size, (255, 255, 255)), 0.22), False
        scrim = Image.new("L", (1, h))
        for y in range(h):
            scrim.putpixel((0, y), round(150 + 70 * (y / max(1, h - 1))))   # 59% at the top, 86% at the foot
        black = Image.new("RGB", size, (12, 10, 9))
        return Image.composite(black, photo, scrim.resize(size)), True
    canvas = Image.new("RGB", size, PAPER)
    ImageDraw.Draw(canvas).rectangle([MARGIN, MARGIN - 28, MARGIN + 120, MARGIN - 22], fill=ACCENT)
    return canvas, False


LOGO_H = 46            # the ws.regulab logo, top right of every ws.regulab slide (Wan, 11 Nov 2026)


@lru_cache(maxsize=4)
def brand_mark(height: int, white: bool) -> Image.Image | None:
    """The ws.regulab logo at this height, in its own colours, or knocked out in white over a photograph. None when the
    file is missing: a slide is drawn without it rather than not at all."""
    try:
        im = Image.open(BRAND_LOGO).convert("RGBA")
    except OSError:
        return None
    box = im.getchannel("A").getbbox()
    if box:
        im = im.crop(box)
    im = im.resize((round(height * im.width / im.height), height), Image.LANCZOS)
    if white:
        flat = Image.new("RGBA", im.size, (255, 255, 255, 255))
        flat.putalpha(im.getchannel("A"))
        return flat
    return im


def eyebrow_text(label: str, font: ImageFont.FreeTypeFont, width: float) -> str:
    """The small label above the slide. Decoration, not a fact, so it may be shortened to fit."""
    plain = re.sub(r"\s+", " ", strip_emphasis(label)).strip().upper()
    spaced = " ".join(plain)
    if font.getlength(spaced) <= width:
        return spaced
    if font.getlength(plain) <= width:
        return plain
    words = plain.split(" ")
    while len(words) > 1 and font.getlength(" ".join(words) + "…") > width:
        words.pop()
    return " ".join(words) + "…"


def draw_lines(d: ImageDraw.ImageDraw, lines: list[Line], x: int, y: int, font: ImageFont.FreeTypeFont,
               lh: int, ink: tuple[int, int, int], accent: tuple[int, int, int]) -> int:
    space = font.getlength(" ")
    for line in lines:
        cx = float(x)
        for i, run in enumerate(line.runs):
            if i:
                cx += space
            d.text((cx, y), run.text, font=font, fill=accent if run.emph else ink)
            cx += font.getlength(run.text)
        y += lh
    return y


FOOT_LINES = 2          # a slide's definition note ("Definisi: PIF = ...") takes two lines at most


def foot_layout(foot: str, width: int) -> tuple[list[Line], ImageFont.FreeTypeFont]:
    """The definition note of a slide as lines of at most FOOT_LINES, small and muted (Wan, 22 Nov 2026): the largest of 23, 22
    and 21 px at which it fits; when it does not, the LAST term goes (the note is "Definisi: a = x; b = y.") until it does, so
    a word is never cut. ([], font) when not even the first term fits: the caption's Definisi line still carries it."""
    text = " ".join(strip_emphasis(str(foot or "")).split())
    font = _font(BODY, 21)
    while text:
        for size in (23, 22, 21):
            font = _font(BODY, size)
            lines = wrap(text, font, width)
            if len(lines) <= FOOT_LINES:
                return lines, font
        head, sep, _ = text.rstrip(".").rpartition("; ")
        text = head.rstrip(".") + "." if sep else ""
    return [], font


SHORT_H = 600       # below this height the fixed margins, header and footer leave no room for words
SHORT_DRAW_H = 1000  # ... so a short banner is drawn at this height and scaled down to its real size


def render_one(slide: dict[str, Any], index: int, total: int, *, stream: str, eyebrow: str, source: str,
               website: str, ground: bytes | None, size: tuple[int, int] | None = None) -> Image.Image:
    size = size or SIZES.get(stream, SIZES["regulab"])
    w, h = size
    if h < SHORT_H:
        # Facebook Cover (851x315), Facebook App Ad (810x450) and LinkedIn Background (1584x396) failed with "too long
        # to fit even at the smallest type size" for a single word: the 88px margins and the header and footer take
        # the whole height. Drawn taller with the same proportions and scaled down, the layout keeps its rules.
        k = SHORT_DRAW_H / h
        big = render_one(slide, index, total, stream=stream, eyebrow=eyebrow, source=source, website=website,
                         ground=ground, size=(round(w * k), SHORT_DRAW_H))
        return big.resize((w, h), Image.LANCZOS)
    tall = h > w
    canvas, on_ground = background(size, ground)
    ink, muted, accent = (ON_GROUND_INK, ON_GROUND_MUTED, ON_GROUND_ACCENT) if on_ground else (INK, MUTED, ACCENT)
    d = ImageDraw.Draw(canvas)
    col = w - 2 * MARGIN

    small = _font(BODY_BOLD, 24)
    counter = f"{index + 1}/{total}" if total > 1 else ""       # a poster or a lone card has no page count
    logo = brand_mark(LOGO_H, on_ground) if stream != "linkedin" else None    # LinkedIn carries no ws.regulab identity
    right = w - MARGIN
    if logo:
        canvas.paste(logo, (right - logo.width, MARGIN - 12), logo)
        right -= logo.width + 32                                  # the page count sits to the left of the logo
    if counter:
        d.text((right - small.getlength(counter), MARGIN), counter, font=small, fill=muted)
    if eyebrow:
        room = (right - MARGIN) - (small.getlength(counter) + 40 if counter else 0)
        d.text((MARGIN, MARGIN), eyebrow_text(eyebrow, small, room), font=small, fill=accent)

    top = MARGIN + HEAD_H
    bottom = h - MARGIN - FOOT_H
    kind = "single" if total == 1 else "cover" if index == 0 else ("close" if index == total - 1 else "point")

    src_lines: list[Line] = []
    src_font = _font(BODY, 24)
    if kind in ("close", "single") and source.strip():
        label = "Sumber: " if stream != "linkedin" else "Source: "
        for sz in (24, 22, 20):
            src_font = _font(BODY, sz)
            src_lines = wrap(label + strip_emphasis(source.strip()), src_font, col)
            if len(src_lines) <= 4:
                break
        if len(src_lines) > 4:
            raise SlideError("the source line is too long for the closing slide; shorten the Source field")
    src_lh = round(src_font.size * 1.35)
    src_h = (len(src_lines) * src_lh + 28) if src_lines else 0
    # the definition note: small and muted at the foot of a middle slide or a lone card, under the source line, never on the
    # cover or the closing slide (the caption's Definisi line carries those)
    foot_lines: list[Line] = []
    foot_font = _font(BODY, 21)
    if kind in ("point", "single") and str(slide.get("foot") or "").strip():
        foot_lines, foot_font = foot_layout(str(slide["foot"]), col)
    foot_lh = round(foot_font.size * 1.35)
    foot_h = (len(foot_lines) * foot_lh + 24) if foot_lines else 0

    block = fit(slide, kind, col, bottom - top - src_h - foot_h, tall)
    y = top + max(0, (bottom - top - src_h - foot_h - block.height) // 2)
    y = draw_lines(d, block.title, MARGIN, y, block.title_font, block.title_lh, ink, accent)
    if block.points and block.title:
        y += block.gap_title
    indent = round(34 * block.body_font.size / 40) if block.bullet else 0
    for i, pts in enumerate(block.points):
        if block.bullet and pts:
            r = max(4, round(block.body_font.size * 0.16))
            cy = y + block.body_lh // 2
            d.ellipse([MARGIN + 2, cy - r, MARGIN + 2 + 2 * r, cy + r], fill=accent)
        y = draw_lines(d, pts, MARGIN + indent, y, block.body_font, block.body_lh, ink if kind != "cover" else muted,
                       accent)
        if i < len(block.points) - 1:
            y += block.gap_point

    if foot_lines:
        fy = bottom - len(foot_lines) * foot_lh
        d.line([MARGIN, fy - 14, MARGIN + 40, fy - 14], fill=muted, width=1)
        draw_lines(d, foot_lines, MARGIN, fy, foot_font, foot_lh, muted, muted)

    if src_lines:
        sy = bottom - foot_h - len(src_lines) * src_lh
        d.line([MARGIN, sy - 16, MARGIN + 80, sy - 16], fill=accent if on_ground else LINE, width=2)
        draw_lines(d, src_lines, MARGIN, sy, src_font, src_lh, muted, muted)

    if stream != "linkedin" and website.strip():
        foot = _font(BODY_BOLD, 26)
        d.text((MARGIN, h - MARGIN - foot.size), website.strip(), font=foot, fill=muted)
    return canvas


def render(slides: Any, *, stream: str = "regulab", eyebrow: str = "", source: str = "", website: str = "",
           ground: bytes | None = None, quality: int = 90, size: tuple[int, int] | None = None) -> list[bytes]:
    """JPEG bytes, one per slide, in order. Raises SlideError naming the slide that cannot be drawn. `size`
    overrides the stream's carousel shape (the Design tab's square, portrait and story)."""
    items = normalise(slides)
    if not items:
        raise SlideError("no slides to draw: write at least one slide")
    if stream == "linkedin":
        website = ""                                   # rule: no ws.regulab identity on LinkedIn
    out = []
    for i, s in enumerate(items):
        try:
            img = render_one(s, i, len(items), stream=stream, eyebrow=eyebrow, source=source,
                             website=website, ground=ground, size=size)
        except SlideError as exc:
            raise SlideError(f"slide {i + 1}: {exc}") from exc
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        out.append(buf.getvalue())
    return out
