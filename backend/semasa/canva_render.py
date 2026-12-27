"""Canva renders the house carousels (Wan, 16 Dec 2026: "can semasa render and use template in canva and auto export to queue in
semasa?" / "Canva renders it"; and before that: "MAKE SURE FOLLOW THIS 100%, DO NOT CHANGE ANYTHING").

Wan's Canva carousel (GAYA RASMI, 12 pages since 17 Dec 2026, 1080x1080) is three Brand Templates, one per house style
(rules/canva_templates.json): the same fillable fields in all three. For a teal, green or black ws.regulab carousel the worker

  1. sorts the written slides onto the Canva pages: the first slide is the cover, the last the SUMBER page, and between them a
     "date | what happens" slide is the timeline, a table of three columns is the heatmap, a "what to do now" slide of
     "Question? | Action" rows is the flow chart, and every other slide is one of the numbered pages 01 to 06;
  2. checks every word fits its Canva box at the Canva size, with the same fonts (Canva does not shrink text to fit: a cover
     title of three lines runs into the line under it). A slide that does not fit, or a set Canva's pages cannot hold, is
     not forced: the carousel is drawn by Semasa's own house renderer instead (studio.js), so no slot is missed;
  3. uploads the pictures (the post's photo under the veil, its cut-out in the circles, the comic), fills the template
     (POST /v1/autofills), has Canva export the pages the post uses (POST /v1/exports, PNG 1080x1080) and returns them as
     JPEG bytes for media_generator to store and attach like any carousel. Nothing here posts anything: the pictures go to
     the post, and Wan's Approve click is still the only gate.

The template's pages keep their order (cover, comic, timeline, 01-06, heatmap, flow chart, SUMBER); a page the post does not use
is simply not exported, and the page count ("03 / 07") is written for the pages that are.

Canva's sign-in: the Connect API's refresh token changes on every use, so it lives in semasa_canva_auth (supabase/104) and the
new one is written back at once. CANVA_CLIENT_ID and CANVA_CLIENT_SECRET are GitHub secrets. Wan connects once through the
canva-oauth edge function. Until settings.canva_render.enabled is true and the sign-in exists, nothing here runs.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

from . import compliance, glossary, house_frame
from .log import get_logger

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "rules" / "canva_templates.json").read_text())
API = "https://api.canva.com/rest/v1"
LOOKS = tuple(SPEC["templates"])                  # teal, green, black
SINGLE = SPEC["single"]                           # the 4:5 single card and Kak Lin poster templates
MAX_POINTS = sum(1 for k in SPEC["pages"] if k[0] == "p" and k[1:].isdigit())   # numbered pages 01-06
SETTINGS_KEY = "canva_render"
POLL_S, POLL_MAX = 2.0, 90                        # a job is polled every 2 s for at most 3 minutes
LOCK, LEASE_S, EARLY_S = "lock:", 90, 120         # a refresh holds the sign-in row for 90 s; a token is renewed 2 min early
SAFETY = 1.02                                     # the templates' own faces are measured (Lora, Open Sans): 2% to spare
# Canva set a quoted headline wider than the face it was measured with: "'hospital grade' ke?" passed at 794 of 800 and Canva
# wrapped it, so the cover's third line ran through the template's divider (22 Dec 2026). Room kept per quote mark, in type size.
QUOTE_ROOM = 0.1

DATE = re.compile(r"^\s*(\d{1,2}\s+[A-Za-zÀ-ÿ]{3,}\.?\s+\d{4}|[A-Za-zÀ-ÿ]{3,}\.?\s+\d{4}|(19|20)\d{2})\s*$")
FLOW = re.compile(r"carta alir|langkah|apa (perlu|patut|harus) (buat|dibuat|dilakukan)|flow ?chart|\bsteps?\b|what to do",
                  re.I)
OK = re.compile(r"^(✓|✔|ya\b|yes\b|boleh|dibenarkan|allowed|patuh|lulus|ok\b)", re.I)
BAD = re.compile(r"^(✗|✘|x\b|tidak|tak\b|dilarang|banned|prohibited|not allowed|gagal|haram)", re.I)
# a must is amber too, as Semasa's own poster has it (Wan, 27 Dec 2026: "Colour all four": "Wajib cetak" stood on white)
MUST = re.compile(r"^(wajib|mesti\b|required|mandatory|must\b)", re.I)
LABELS = {"time": "GARIS MASA", "heat": "HEATMAP STATUS", "flow": "CARTA ALIR", "comic": "KOMIK", "end": "SUMBER"}
# the colours' meaning on a table whose writer gave none: only what `tone` reads, never a claim about the market (23 Dec 2026: a
# table of documents was printed with "Tidak dibenarkan di pasaran" under it)
KEYS = {"bm": ("Boleh atau ya", "Tidak atau dilarang"), "en": ("Allowed, or yes", "Not allowed, or no")}
KEYS_MUST = {"bm": "Boleh, ya atau wajib", "en": "Allowed, yes or required"}      # a table that has a must in it
# the two squares the template prints before the key (left, top, right, bottom on the 1080 page; the same in all three looks), and
# a spot of bare page above them: a colour no cell of the table has loses its square (27 Dec 2026: "P95" and "bw" had one each)
SWATCHES = {"ok": (56, 876, 97, 917), "bad": (556, 876, 597, 917)}
SWATCH_PAPER = (76, 872)
TABLE_V = 2        # a table page: 2 = a must is amber, and the key names only colours the table has


GRID_V = 2         # the cover's layout: 2 = everything inside the 3:4 Instagram's profile grid shows (25 Dec 2026)


class Skip(Exception):
    """The post cannot be drawn on the Canva pages as written: Semasa's own house renderer draws it instead."""


class CanvaError(Exception):
    """Canva refused or did not finish: the post is drawn by Semasa's own house renderer instead."""


# --- 1. the pages ---------------------------------------------------------------------------------------------------------

def cells(point: str) -> list[str]:
    return [c.strip() for c in str(point or "").split("|")]


def tone(text: str) -> str:
    t = str(text or "").strip()
    return "bad" if BAD.match(t) else "ok" if OK.match(t) or MUST.match(t) else "neutral"


def kind_of(slide: dict[str, Any]) -> str:
    """Which middle page a slide is: time, heat, flow or point."""
    rows = [cells(p) for p in slide.get("points") or []]
    if len(rows) == 3 and all(len(r) == 2 and DATE.match(r[0]) for r in rows):
        return "time"
    if len(rows) >= 2 and all(len(r) >= 3 for r in rows):
        return "heat"
    if len(rows) == 3 and all(len(r) == 2 for r in rows) and FLOW.search(str(slide.get("title") or "")):
        return "flow"
    return "point"


def table_parts(slide: dict[str, Any]) -> tuple[list[str] | None, list[list[str]]]:
    """A heat table's head (None when it has none) and its rows. The writer opens the table with "Perkara | col | col | col"
    (ideas.HOUSE_RULES, enrich.ENRICH): that row is the head whatever its columns say. A column named "Boleh guna" read as a
    status made a fourth row, and Canva refused the whole set (17 Dec 2026, two of the 21 tables added to the drafts)."""
    rows = [cells(p) for p in slide["points"]]
    lead = rows[0][0].strip().casefold() if rows and rows[0] else ""
    head = rows[0] if lead in ("perkara", "item") or not any(
        tone(c) != "neutral" and not MUST.match(c) for c in rows[0][1:]) else None       # a column may be named "Wajib"
    return head, rows[1:] if head else rows


def table_key(note: str, body: list[list[str]], lang: str) -> tuple[str, str]:
    """The two lines under a table: the amber one and the red one. The writer's own ("Wajib = ... | Tidak = ...") when the note
    has two, else the default. A line that explains a colour no cell has is left out; one that is not about a colour at all
    ("bw: berat badan") stays, and `render` takes the square before it away."""
    have = {tone(c) for r in body for c in r[1:]}
    own = cells(note)
    if len(own) == 2:
        return tuple(k if t in have or tone(k) == "neutral" else "" for k, t in zip(own, ("ok", "bad"), strict=True))
    must = any(MUST.match(c) for r in body for c in r[1:])
    ok, bad = KEYS_MUST[lang] if must else KEYS[lang][0], KEYS[lang][1]
    return ok if "ok" in have else "", bad if "bad" in have else ""


def put_table(out: Plan, s: dict[str, Any], lang: str) -> None:
    """A table slide's words and cell colours on the plan's heat page."""
    t = out.text
    head, body = table_parts(s)
    t.update(heat_label=LABELS["heat"], heat_title=str(s.get("title") or ""), heat_lead=str(s.get("lead") or ""))
    for c in range(3):
        t[f"heat_col{c + 1}"] = head[c + 1] if head else ""
    t["heat_key_ok"], t["heat_key_bad"] = table_key(str(s.get("note") or ""), body, lang)
    for r, row in enumerate(body, 1):
        t[f"heat_row{r}"] = row[0]
        for c, cell in enumerate(row[1:], 1):
            tn, f = tone(cell), f"heat_r{r}c{c}"
            out.tiles[f"{f}_bg"] = tn
            t[f], t[f"{f}_dark"] = (cell, "") if tn == "bad" else ("", cell)


def table_fits(slide: dict[str, Any]) -> bool:
    head, body = table_parts(slide)
    return len(body) == 3 and all(len(r) == 4 for r in body) and (not head or len(head) == 4)


def as_words(slide: dict[str, Any]) -> dict[str, Any]:
    """A table Wan's 3 by 3 page cannot hold, as a numbered page: each row a sentence, "Item: column cell, column cell"."""
    head, body = table_parts(slide)
    said = []
    for r in body:
        cols = (head or [])[1:] + [""] * len(r)
        said.append(f"{r[0]}: " + ", ".join(f"{h.lower()} {c}".strip() for h, c in zip(cols, r[1:], strict=False)))
    return {**slide, "points": said, "note": ""}


def body_of(slide: dict[str, Any]) -> str:
    """A numbered page's paragraph: the lead, then each point as its own sentence (a "Heading | detail" point reads as
    "Heading: detail")."""
    parts = [str(slide.get("lead") or "").strip()]
    for p in slide.get("points") or []:
        c = [x for x in cells(p) if x]
        line = ": ".join(c) if len(c) == 2 else " ".join(c)
        parts.append(line if re.search(r"[.!?]$", line) else line + ".")
    return " ".join(x for x in parts if x).strip()


SENTENCE = re.compile(r"(?<=[.!?])\s+")
# a title that numbers itself ("01 | ...", "2. ...", "03 - ..."): the page already prints its number large (Wan's sample of
# 17 Dec 2026 read "01 | Kira sebagai ramuan" under "01"). Only a number followed by a separator: "4-MBC" stays.
OWN_NUMBER = re.compile(r"^\s*\d{1,2}\s*(?:[|.):]|\s[-–—])\s*")


def distinct(cover_title: str, slide: dict[str, Any]) -> tuple[str, str]:
    """A numbered page's title and paragraph, never the cover's title again (Wan, 25 Nov 2026: "make sure cover and slide 1
    content is different"; seen again in the Canva sample of 17 Dec 2026, where page 01 repeated "1 Hari 1 Ilmu Berfaedah").
    When the page carries the cover's title, the first sentence of its lead becomes the title and the rest of what it says is the
    paragraph; nothing is added. A page with nothing else to say keeps its title as written.
    The first sentence becomes the title only when it fits the title box as written (Wan, 17 Dec 2026: "tighten the
    shortener"); a sentence too long for one line is never cut into a title. The page then has no title of its own and its
    paragraph keeps every word."""
    title, body = str(slide.get("title") or ""), body_of(slide)
    if plain(title).casefold() != plain(cover_title).casefold():
        return title, body
    lead = str(slide.get("lead") or "").strip()
    if not lead:
        return title, body
    first, *rest = SENTENCE.split(lead)
    new_body = body_of({**slide, "lead": " ".join(rest)}) or str(slide.get("note") or "").strip()
    if not new_body:
        return title, body
    head = first.rstrip(". ")
    kind, size, width, most, spacing = SPEC["fit"]["p_title"]
    if lines_of(plain(head), kind, size, width, spacing) > most:
        return "", body
    return head, new_body


@dataclass
class Plan:
    look: str
    pages: list[str]                                        # template page keys, in template order
    text: dict[str, str] = field(default_factory=dict)
    tiles: dict[str, str] = field(default_factory=dict)     # heat cell field -> tile key (ok/bad/neutral)
    pictures: dict[str, str] = field(default_factory=dict)  # image field -> what goes there (ground/sticker/comic)
    kit: str = "carousel"                                   # "carousel" (1080 square) or "single" (4:5 card and Kak Lin)
    shortened: list[str] = field(default_factory=list)      # the fields `fit` had the writer shorten
    lang: str = "bm"                                        # the footnote's label: "Definisi" (bm) or "Definition" (en)
    feet: dict[str, list[tuple[str, str]]] = field(default_factory=dict)   # page key -> its footnote's (term, meaning)
    slide_no: dict[str, int] = field(default_factory=dict)  # page key -> the number of the written slide on it (`_n`), when given


EMPH = re.compile(r"\*([^*\n]+)\*")
FIGURE = re.compile(r"\d[\d.,/:%-]*")
# chat shorthand the shortener must not bring in (Wan's sample, 17 Dec 2026: "dlm" on a card)
ABBREV = re.compile(r"\b(dlm|yg|utk|dgn|tdk|tak2|kpd|drpd|sbg|spt|sbb|krn|ttg|bg|blh|jgn|mcm|tpi|lps|sblm|thn|bln|org)\b")


def figures(text: Any) -> set[str]:
    """The figures in a text, as compared: "2028." at the end of a sentence and "2028" in a table cell are one figure, and the
    "4-" of "4-MBC" counts as 4. Only the trailing punctuation the pattern swallows is dropped; "5%" stays "5%"."""
    return {f.rstrip(".,:;/-") or f for f in FIGURE.findall(str(text or ""))} - {""}


BIG_FIGURE = re.compile(r"^[~≈<>+\-]?\s*(RM\s?)?\d[\d.,]*\s*(%|x|×|k)?$", re.I)     # studio.js RE_HOUSE_FIG


STRAY_STAR = re.compile(r"\*(?=\w)|(?<=\w)\*")      # an unpaired marker left on a word ("*Upload Label Utama")


def plain(text: Any) -> str:
    """The words as Canva prints them: the writer's *emphasis* markers taken out (a text box cannot colour one word), spaces
    tidied. A lone asterisk is text and stays."""
    return " ".join(STRAY_STAR.sub("", EMPH.sub(r"\1", str(text or ""))).split())


def fold(points: list[dict[str, Any]], spare: int) -> list[dict[str, Any]]:
    """The numbered pages joined, the two shortest neighbours first, until `spare` pages are left (Wan, 24 Dec 2026: a carousel
    of 11 pictures, and Facebook and Threads take 10). No word is lost: a joined page too long for its box is `fit`'s to
    shorten, under its own rules. Slides with an ayat page between them are not neighbours. The list is returned longer than
    asked when nothing more can be joined."""
    from . import carousel
    out = list(points)
    while len(out) > spare:
        best = None
        for i, (a, b) in enumerate(zip(out, out[1:], strict=False)):
            if "_n" in a and "_n" in b and b["_n"] - a.get("_to", a["_n"]) > 1:
                continue
            both = carousel.join({**a, "note": ""}, {**b, "note": ""})        # a page's note is never printed
            size = len(body_of(a)) + len(body_of(b))
            if both and (best is None or size < best[0]):
                best = (size, i, {**both, **({"_to": b.get("_to", b["_n"])} if "_n" in b else {})})
        if best is None:
            break
        out[best[1]:best[1] + 2] = [best[2]]
    return out


def plan(slides: list[dict[str, Any]], *, look: str, eyebrow: str, citation: str, comic: dict[str, Any] | None = None,
         has_ground: bool = False, has_sticker: bool = False, strict: bool = True, sumber: bool = True,
         inserted: int = 0, appended: int = 0, most: int = compliance.MAX_PICTURES) -> Plan:
    """`sumber=False` leaves Wan's SUMBER page out (22 Dec 2026): a last slide that is only a closing line is not drawn, and one
    with points is a page like the others. `inserted` pages are put after the cover and `appended` after the last page by the
    caller, and the page numbers count them. The numbered pages are joined (`fold`) until all of it is at most `most` pictures.

    The Canva pages and every field's words for a written carousel. Raises Skip when the set does not fit Wan's pages;
    with strict=False a word too long for its box is left for `fit` to shorten instead."""
    if look not in LOOKS:
        raise Skip(f"{look} has no Canva template")
    if len(slides) < 3:
        raise Skip("a Canva carousel needs a cover, at least one page and the SUMBER page")
    first, last, middle = slides[0], slides[-1], slides[1:-1]
    if not sumber:
        middle = slides[1:] if last.get("points") else middle
    elif last.get("points"):
        raise Skip("the last slide has points; the SUMBER page carries one closing line only")
    lang = "en" if any(str(s.get("foot") or "").lstrip().lower().startswith("definition") for s in slides) else "bm"
    out = Plan(look=look, pages=["cover"], lang=lang)
    t = out.text
    t["cover_label"] = (eyebrow or "").upper()
    t["cover_title"] = str(first.get("title") or "").strip()
    t["cover_lead"] = ""             # the hook alone on the cover (Wan, 22 Dec 2026: "no need subtext")
    if comic:
        out.pages.append("comic")
        t["comic_label"] = LABELS["comic"]
        t["comic_title"] = str(comic.get("title") or "").strip()
        caps = list(comic.get("captions") or [])[:4]
        for i in range(4):
            t[f"comic_cap{i + 1}"] = caps[i] if i < len(caps) else ""
        out.pictures["comic_image"] = "comic"
    points = []
    seen: dict[str, dict[str, Any]] = {}
    for s in middle:
        k = kind_of(s)
        if k == "point":
            points.append(s)
        elif k in seen:
            points.append(s)                                 # a second chart of one kind is a numbered page
        else:
            seen[k] = s
    if "heat" in seen and not table_fits(seen["heat"]):
        points.append(as_words(seen.pop("heat")))
    if not points and not seen:
        raise Skip("no page between the cover and SUMBER")
    others = len(out.pages) + len(seen) + int(sumber) + inserted + appended
    points = fold(points, most - others)
    if len(points) + others > most:
        raise Skip(f"{len(points) + others} pictures; a post takes {most}")
    if len(points) > MAX_POINTS:
        raise Skip(f"{len(points)} numbered pages; Wan's template has {MAX_POINTS} (01-{MAX_POINTS:02d})")
    if "time" in seen:
        s = seen["time"]
        out.pages.append("time")
        t.update(time_label=LABELS["time"], time_title=str(s.get("title") or ""),
                 time_note=str(s.get("note") or s.get("lead") or ""))
        for i, row in enumerate(cells(p) for p in s["points"]):
            t[f"time_date{i + 1}"], t[f"time_text{i + 1}"] = row[0], row[1]
    for i, s in enumerate(points, 1):
        out.pages.append(f"p{i}")
        title, body = distinct(t["cover_title"], s)
        title = OWN_NUMBER.sub("", title, count=1)          # "01 | Kira sebagai ramuan" beside the page's own big 01
        t.update({f"p{i}_num": f"{i:02d}", f"p{i}_title": title, f"p{i}_body": body})
        out.feet[f"p{i}"] = glossary.pairs_of(glossary.clean_foot(s.get("foot"), lang))
        t[f"p{i}_foot"] = foot_text(out.feet[f"p{i}"], lang)
        out.pictures[f"p{i}_pic"] = "sticker" if has_sticker else "ground" if has_ground else "blank"
    if "heat" in seen:
        out.pages.append("heat")
        put_table(out, seen["heat"], lang)
    if "flow" in seen:
        s = seen["flow"]
        out.pages.append("flow")
        t.update(flow_label=LABELS["flow"], flow_title=str(s.get("title") or ""), flow_top=str(s.get("lead") or ""),
                 flow_note=str(s.get("note") or ""))
        for i, row in enumerate(cells(p) for p in s["points"]):
            t[f"flow_q{i + 1}"], t[f"flow_a{i + 1}"], t[f"flow_yes{i + 1}"] = row[0], row[1], "YA"
    if sumber:
        out.pages.append("end")
        t.update(end_label=LABELS["end"], end_title=str(last.get("note") or last.get("title") or "").strip(),
                 end_source=str(citation or "").strip())
    if has_ground:
        out.pictures.update(cover_bg="ground", **({"end_bg": "ground"} if sumber else {}))
    out.pictures["cover_pic"] = "sticker" if has_sticker else "ground" if has_ground else "blank"
    order = list(SPEC["pages"])
    out.pages.sort(key=order.index)
    on = {"cover": first, **seen, **{f"p{i}": s for i, s in enumerate(points, 1)}}
    out.slide_no = {k: s["_n"] for k, s in on.items() if isinstance(s.get("_n"), int)}
    total = len(out.pages) + inserted + appended
    for n, page in enumerate(out.pages, 1):
        t[f"{page}_pager"] = f"{n + (inserted if n > 1 else 0):02d} / {total:02d}"
    return _done(out, strict)


def without_verses(slides: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[tuple[int, dict[str, Any]]]]:
    """(the slides Canva draws, [(its place, the verse slide)]). Canva has no page for an ayat al-Quran and would print the slide
    without its verse (four approved posts, found 23 Dec 2026 before any was drawn), so Semasa draws that page itself and `placed`
    puts it back. Each slide Canva draws carries its place in the written set (`_n`)."""
    verses = [(n, s) for n, s in enumerate(slides) if s.get("ayat")]
    if not verses:
        return slides, []
    if slides[0].get("ayat"):
        raise Skip("the cover is an ayat al-Quran, which the Canva cover cannot carry")
    rest = [{**s, "_n": n} for n, s in enumerate(slides) if not s.get("ayat")]
    if slides[-1].get("ayat"):
        rest.append({"title": "", "points": []})        # the verse closes the set, so the slide before it is a page of its own
    return rest, verses


def placed(p: Plan, verses: list[tuple[int, dict[str, Any]]], comics: int) -> list[tuple[str, int]]:
    """The whole set in order, as (what, which one): each Canva page by its place in `p.pages`, the comic pages after the cover,
    and each verse after the page that holds the slide written before it. The page counts are set to match."""
    after: dict[int, list[int]] = {}
    for v, (n, _) in enumerate(verses):
        before = [k for k in p.pages if p.slide_no.get(k, n) < n]
        # a slide `settle` ran on to a second page is followed by the verse after its last page
        at = max(before, key=lambda k: (p.slide_no[k], p.pages.index(k))) if before else "cover"
        after.setdefault(p.pages.index(at), []).append(v)
    out: list[tuple[str, int]] = []
    for i in range(len(p.pages)):
        out.append(("canva", i))
        if i == 0:
            out += [("comic", c) for c in range(comics)]
        out += [("verse", v) for v in after.get(i, [])]
    for spot, (what, i) in enumerate(out, 1):
        if what == "canva":
            p.text[f"{p.pages[i]}_pager"] = f"{spot:02d} / {len(out) + 1:02d}"         # + 1: the follow card
    return out


def _done(p: Plan, strict: bool) -> Plan:
    for k, v in list(p.text.items()):
        p.text[k] = plain(v)
    if strict:
        check(p)
    return p


def plan_card(slide: dict[str, Any], *, look: str, eyebrow: str, citation: str, has_ground: bool = False,
              has_sticker: bool = False, strict: bool = True) -> Plan:
    """The 4:5 single card (ideas.HOUSE_POSTER_RULES), page 1 of the single template. A title that is one striking figure
    ("336", "RM 10,000", "40%") is drawn alone, the first point (at most 3 words) becomes the label over it and the rest
    explain it, as studio.js houseFact draws it; any other title is the headline under the topic label."""
    if look not in LOOKS:
        raise Skip(f"{look} has no Canva template")
    title = plain(slide.get("title"))
    points = [plain(x) for x in (slide.get("points") or []) if plain(x)]
    lead = plain(slide.get("lead"))
    fig = title if BIG_FIGURE.match(title) else ""
    label = points[0] if fig and points and len(points[0]) <= 24 else ""
    rest = points[1:] if label else points
    words = " ".join(x if re.search(r"[.!?]$", x) else x + "." for x in [lead, *rest] if x)
    out = Plan(look=look, pages=["card"], kit="single")
    out.text.update(card_label=(label or eyebrow or "").upper(), card_title=fig or title, card_lead=words,
                    card_source=f"Sumber: {citation}".strip() if str(citation or "").strip() else "")
    if not out.text["card_title"]:
        raise Skip("the card has no title")
    if has_ground:
        out.pictures["card_bg"] = "ground"
    out.pictures["card_pic"] = "sticker" if has_sticker else "ground" if has_ground else "blank"
    return _done(out, strict)


_LABELLED = re.compile(r"^\s*(?:(?:Sumber|Source)\s*:\s*)+", re.I)


def plan_kaklin(*, look: str, series: str, episode: str, title: str, source: str, strict: bool = True) -> Plan:
    """The 4:5 Kak Lin poster, page 2 of the single template: the series name, the episode, the title, the square comic and
    its source, in the colour of the block the episode follows (house_cycle)."""
    if look not in LOOKS:
        raise Skip(f"{look} has no Canva template")
    source = _LABELLED.sub("", str(source or ""))       # the script's line carries its own "Sumber:" (comic_writer.source_line)
    out = Plan(look=look, pages=["kaklin"], kit="single")
    out.text.update(kl_label=str(series or "").upper(), kl_episode=str(episode or "").upper(), kl_title=str(title or ""),
                    kl_source=f"Sumber: {source}".strip() if str(source or "").strip() else "")
    out.pictures["kl_image"] = "kaklin"
    return _done(out, strict)


# --- 2. does every word fit -----------------------------------------------------------------------------------------------

@lru_cache(maxsize=64)
def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    """The template's own face at its size: Lora bold for a title, Open Sans (regular or bold) for the rest (Wan, 23 Dec 2026:
    "Use 05 Lora")."""
    path = {"serif": house_frame.TITLE, "sans_bold": house_frame.SANS_BOLD}.get(kind, house_frame.SANS)
    return ImageFont.truetype(str(path), size)


def lines_of(text: str, kind: str, size: int, width: int, spacing: float = 0) -> int:
    """How many lines `text` wraps to in a box `width` wide, word by word as Canva wraps; a word wider than the box counts as
    too many lines (Canva would break it mid-word)."""
    f = _font(kind, size)
    def w(s: str) -> float:
        quotes = sum(s.count(q) for q in "'\"‘’“”") if kind == "serif" else 0
        return f.getlength(s) * SAFETY + len(s) * spacing * size + quotes * QUOTE_ROOM * size

    n, cur = 0, ""
    for para in str(text or "").split("\n"):
        cur = ""
        for word in para.split():
            if w(word) > width:
                return 99
            trial = f"{cur} {word}".strip()
            if cur and w(trial) > width:
                n += 1
                cur = word
            else:
                cur = trial
        n += 1 if cur or not para else 0
    return n


def spec_of(name: str) -> list[Any] | None:
    fit = SPEC["fit"]
    if name in fit:
        return fit[name]
    for pre, key in (("comic_cap", "comic_cap"), ("time_date", "time_date"), ("time_text", "time_text"),
                     ("heat_col", "heat_col"), ("heat_row", "heat_row"), ("heat_key", "heat_key"), ("flow_q1", "flow_q1"),
                     ("flow_q", "flow_q"), ("flow_a", "flow_a")):
        if name.startswith(pre):
            return fit[key]
    if re.match(r"heat_r\dc\d", name):
        return fit["heat_cell"]
    if re.match(r"p\d_title$", name):
        return fit["p_title"]
    if re.match(r"p\d_body$", name):
        return fit["p_body"]
    if re.match(r"p\d_foot$", name):
        return fit["p_foot"]
    return None


def over_long(p: Plan) -> dict[str, tuple[int, int]]:
    """Each field whose words wrap to more lines than its box holds: name -> (lines it takes, lines the box holds)."""
    out = {}
    for name, text in p.text.items():
        sp = spec_of(name)
        if not sp or not text:
            continue
        kind, size, width, most, spacing = sp
        n = lines_of(text, kind, size, width, spacing)
        if n > most:
            out[name] = (n, most)
    return out


def check(p: Plan) -> None:
    too_long = [f"{name} ({n} lines, the box holds {most})" for name, (n, most) in over_long(p).items()]
    if too_long:
        raise Skip("too long for Wan's Canva boxes: " + "; ".join(too_long[:6]))


FIT = """You make the words on a ws.regulab Canva artwork short enough for each text box. You get JSON {"fields": {name:
{"text": "...", "max_chars": n}}}. Return JSON {"fields": {name: "the shorter text"}, "abbrev": {"SHORT": "the words it stands
for"}} with EVERY name you were given, each at most its max_chars characters and not much shorter than that.
Say the same thing in fewer, plainer words, for a 16-year-old who is just learning this or a shop owner who has never read a
regulation (Wan, 17 Dec 2026: "ayat untuk content semua kaku"). Write whole, natural sentences, never notes: "Buat notifikasi
dulu, baru jual." not "Notifikasi sebelum jual pasaran." A title stays a short phrase or question a reader understands alone.
Never chop out the small words to fit ("Boleh tambah vitamin lebih dari had?", never "Tambah vitamin lebih had?"): say a
simpler thing in a whole sentence instead. When plain Malay would be hard to follow, mix in the English word people actually
say. A technical or trade term is written in English.
Keep every figure, date, clause or entry number, product, ingredient and body name exactly as written, and add no fact,
figure or name the text does not have. Same language as given: Bahasa Malaysia stays Malaysian Malay, never Indonesian; an
ingredient or scientific term keeps its original form (chitosan, never kitosan). No asterisks, emoji, hashtags, URL or call to
action. Never use chat shorthand (no dlm, yg, utk, dgn, tdk, kpd, drpd, sbg, spt).
One exception, and only on the numbered pages (names p1_ to p6_): you may replace words of that text with their usual
capital-letter abbreviation (undang-undang -> UU, Kementerian Kesihatan Malaysia -> KKM) when it saves room. Every
abbreviation you bring in goes in "abbrev" with the exact words it stands for; it is printed as a footnote on that page.
"abbrev": {} when you bring in none.
A field may carry "refused": your last answer for it and why it could not be used. Fix exactly that."""

# fields the shortener never touches (Wan, 17 Dec 2026: "tighten the shortener"): a label is the code's own, a source is the
# citation and must stay whole, a footnote is a definition, pager and number are figures. Too long: Semasa draws the set.
KEEP_WHOLE = re.compile(r"(_label|_source|_foot|_pager|_num|_episode)$")
WORD = re.compile(r"[^\W_]+(?:[-'’][^\W_]+)*")
SHORT_FORM = re.compile(r"^[A-Z]{2,6}$")
NUMBERED = re.compile(r"^(p\d)_(title|body)$")
MIN_SHARE = 0.5         # a shortening keeps at least half of the room it was given: "RIFM." for a two-line title is no title


def words(text: str) -> set[str]:
    return {w.casefold() for w in WORD.findall(str(text or ""))}


NAME = re.compile(r"\b(?:[A-Z][A-Za-z]*[A-Z][A-Za-z0-9]*|[A-Z]{2,})\b")


def names(text: str) -> set[str]:
    """The names a text carries in capitals: NPRA, JAKIM, MoE, INCI, PIF (a word with two capitals or more). A shortening keeps
    every one and brings in none but a defined abbreviation."""
    return set(NAME.findall(str(text or "")))


def foot_text(pairs: list[tuple[str, str]], lang: str) -> str:
    """A numbered page's footnote ("Definisi: PIF = ...; UU = undang-undang.") from its (term, meaning) pairs, the last pair
    dropped until it fits the footnote line on Wan's page; "" for none."""
    kind, size, width, most, spacing = SPEC["fit"]["p_foot"]
    kept = list(pairs)
    while kept:
        text = glossary.clean_foot([{"term": t, "meaning": m} for t, m in kept], lang, limit=len(kept))
        if text and lines_of(text, kind, size, width, spacing) <= most:
            return text
        kept.pop()
    return ""


def room_for(name: str, text: str) -> int:
    """The characters the writer may use: the longest run of the field's own first words that fits its box, measured the way
    Canva wraps (17 Dec 2026: a length ratio gave a one-line title 14 characters where 25 fit, and the titles came back as
    two-word stubs)."""
    kind, size, width, most, spacing = spec_of(name) or [None] * 5
    toks = text.split()
    best = ""
    for k in range(1, len(toks) + 1):
        trial = " ".join(toks[:k])
        if lines_of(trial, kind, size, width, spacing) > most:
            break
        best = trial
    return max(6, int(len(best) * 0.95))


def trim_source(p: Plan, name: str = "kl_source") -> None:
    """A source line too long for its box, cut at a word and ended with "…" (24 Dec 2026: two Kak Lin posters kept the old frame
    because a journal title took a third line). Only here: no other words are ever cut."""
    if name not in over_long(p):
        return
    text = re.sub(r"\s*\([^()]*\)\s*$", "", p.text[name])         # "(narrative review, PubMed)" goes first
    kind, size, width, most, spacing = spec_of(name) or [None] * 5
    toks = text.split()
    while len(toks) > 1 and lines_of(text, kind, size, width, spacing) > most:
        toks.pop()
        text = " ".join(toks).rstrip(" ,;:.(“\"'") + "…"
    p.text[name] = text


def accept(p: Plan, name: str, old: str, new: str, max_chars: int, abbrev: dict[str, str]) -> list[tuple[str, str]] | None:
    """The footnote pairs a shortening brings in ([] for none) when the writer's shorter text may replace `old`, else None.
    The rules (Wan, 17 Dec 2026, "tighten the shortener ... jadikan abbreviation sbg foot note"): shorter and not cut to a
    stub (at least MIN_SHARE of its room, and more than one word when it had more); every figure kept, none brought in; every
    name in capitals (NPRA, JAKIM, MS 2634, INCI) kept and none brought in; no chat shorthand; a capital-letter abbreviation
    only on a numbered page, only for words the text had, and only when its meaning fits that page's footnote.
    The writer may REWORD (Wan, same day: "ayat untuk content semua kaku"): dropping words only left notes such as "Notifikasi
    sebelum jual pasaran.", so a shortening is judged by the facts it keeps, not by being a subset of the old words."""
    if not new or len(new) >= len(old) or len(new) < MIN_SHARE * max_chars:
        return None
    if len(WORD.findall(old)) > 1 and len(WORD.findall(new)) < 2:
        return None
    if figures(new) != figures(old):
        return None
    if set(ABBREV.findall(new.lower())) - set(ABBREV.findall(old.lower())):
        return None
    had = words(old)
    if names(old) - names(new):
        return None                                  # a body, standard or ingredient name lost
    brought = [w for w in dict.fromkeys(names(new)) if w not in names(old)]
    if not brought:
        return []
    page = NUMBERED.match(name)
    if not page:
        return None
    pairs = []
    for w in brought:
        mean = " ".join(str(abbrev.get(w) or "").split())
        if not SHORT_FORM.match(w) or not mean or not words(mean) <= had:
            return None
        pairs.append((w, mean))
    known = {t.casefold() for t, _ in p.feet.get(page.group(1), [])}
    want = p.feet.get(page.group(1), []) + [x for x in pairs if x[0].casefold() not in known]
    text = foot_text(want, p.lang)
    shown = {t.casefold() for t, _ in glossary.pairs_of(text)}
    if not all(w.casefold() in shown for w, _ in pairs):
        return None
    return pairs


def why_refused(p: Plan, name: str, old: str, new: str, max_chars: int) -> str:
    """What the writer is told about a shortening that cannot be used, so the next answer is not the same one."""
    if not new:
        return "no answer was given for it"
    if len(new) >= len(old):
        return "it is not shorter"
    if len(new) < MIN_SHARE * max_chars:
        return f"too little is left; use about {max_chars} characters"
    if lost := sorted(figures(old) - figures(new)):
        return "these figures must stay: " + ", ".join(lost)
    if extra := sorted(figures(new) - figures(old)):
        return "these figures are not in the text: " + ", ".join(extra)
    if lost := sorted(names(old) - names(new)):
        return "these names must stay: " + ", ".join(lost)
    if extra := sorted(names(new) - names(old)):
        return "these names or abbreviations are not allowed here: " + ", ".join(extra)
    return "it uses chat shorthand or an unexplained abbreviation"


def settle(p: Plan) -> Plan:
    """What the writer could not shorten and a page can carry without losing a word: a numbered page's paragraph too long for
    its box runs on to a second page, split between sentences (Wan, 22 Dec 2026: "Make sure all draft use the format"). The
    plan is returned as it is when the pages would pass the template's MAX_POINTS, the set would pass the pictures a post takes,
    or one sentence alone is too long."""
    kind, size, width, most, spacing = SPEC["fit"]["p_body"]
    old = [k for k in p.pages if re.fullmatch(r"p\d", k)]
    pages: list[tuple[str, str, list[tuple[str, str]]]] = []
    came: list[int | None] = []                    # the written slide each page came from (`placed` puts the ayat pages by it)
    for k in old:
        chunks, cur = [], ""
        for sentence in SENTENCE.split(p.text[f"{k}_body"]):
            trial = f"{cur} {sentence}".strip()
            if cur and lines_of(trial, kind, size, width, spacing) > most:
                chunks.append(cur)
                cur = sentence
            else:
                cur = trial
        chunks.append(cur)
        if any(lines_of(c, kind, size, width, spacing) > most for c in chunks):
            return p
        pages += [(p.text[f"{k}_title"], c, p.feet.get(k, []) if i == 0 else []) for i, c in enumerate(chunks)]
        came += [p.slide_no.get(k)] * len(chunks)
    added = len(pages) - len(old)
    if not added or len(pages) > MAX_POINTS or int(p.text["cover_pager"].split("/")[1]) + added > compliance.MAX_PICTURES:
        return p
    picture = p.pictures.get(f"{old[0]}_pic", "blank")
    p.pages = [k for k in p.pages if k not in old] + [f"p{i}" for i in range(1, len(pages) + 1)]
    p.pages.sort(key=list(SPEC["pages"]).index)
    p.feet = {k: v for k, v in p.feet.items() if k not in old}
    p.slide_no = {**{k: v for k, v in p.slide_no.items() if k not in old},
                  **{f"p{i}": n for i, n in enumerate(came, 1) if n is not None}}
    for i, (title, body, feet) in enumerate(pages, 1):
        p.feet[f"p{i}"] = feet
        p.text.update({f"p{i}_num": f"{i:02d}", f"p{i}_title": title, f"p{i}_body": body, f"p{i}_foot": foot_text(feet, p.lang)})
        p.pictures[f"p{i}_pic"] = picture
    total = int(p.text["cover_pager"].split("/")[1]) + added
    start = next((int(p.text[f"{k}_pager"].split("/")[0]) for k in p.pages[1:] if p.text.get(f"{k}_pager")), 2)
    first = min(start, *(int(p.text[f"{k}_pager"].split("/")[0]) for k in old if p.text.get(f"{k}_pager")))
    p.text["cover_pager"] = f"01 / {total:02d}"
    for n, k in enumerate(p.pages[1:], first):
        p.text[f"{k}_pager"] = f"{n:02d} / {total:02d}"
    return p


def reuse(p: Plan, was: dict[str, Any]) -> Plan:
    """The shortened words of the last drawing (meta.canva: pages, shortened) put back, for a redraw that may change nothing but a
    term: the writer asked again words an approved page differently (23 Dec 2026: three pages came back as five). Raises Skip when
    the set cannot come out page for page as it was; the caller then leaves the old artwork."""
    def numbered(pages: Any) -> list[str]:
        return [k for k in pages or [] if re.fullmatch(r"p\d", str(k))]
    if numbered(was.get("pages")) != numbered(p.pages):
        raise Skip("its pages were split when it was drawn, so the same words cannot be laid out again")
    kept = was.get("shortened") or {}
    for n in over_long(p):
        new = plain(kept.get(n))
        if not new or names(new) - names(p.text[n]):        # an abbreviation the writer brought in had its own footnote
            raise Skip(f"{n} has no earlier wording to use again")
        p.text[n] = new
        p.shortened.append(n)
    if left := over_long(p):
        raise Skip("too long with the new term: " + ", ".join(left))
    return p


def prefer(p: Plan, was: dict[str, Any]) -> Plan:
    """The shortened words of the last drawing put back wherever the written words are still too long, so a redraw of a post Wan
    approved keeps the wording he read; `fit` then shortens only what the box still cannot hold. Nothing is put back when that
    drawing had its pages split another way: its p3 may be another page's words."""
    def numbered(pages: Any) -> list[str]:
        return [k for k in pages or [] if re.fullmatch(r"p\d", str(k))]
    if numbered(was.get("pages")) != numbered(p.pages):
        return p
    kept = was.get("shortened") or {}
    for n in over_long(p):
        new = plain(kept.get(n))
        if new and len(new) < len(p.text[n]) and figures(new) == figures(p.text[n]) and not names(new) - names(p.text[n]):
            p.text[n] = new
            p.shortened.append(n)
    return p


def fit(p: Plan, llm: Any, rounds: int = 4) -> Plan:
    """The plan with every over-long field shortened by the writer until it fits its box (Wan, 16 Dec 2026: Canva does not
    shrink type, and the first three live carousels all fell back because a title or a body ran past its box). `accept` holds
    the rules a shortening must pass; one that fails is refused and the field stays as written. Raises Skip when anything still
    does not fit, and Semasa draws the set."""
    refused: dict[str, dict[str, str]] = {}
    for _ in range(rounds):
        over = {n: v for n, v in over_long(p).items() if not KEEP_WHOLE.search(n)}
        if not over or len(over) < len(over_long(p)):
            break                                   # nothing to shorten, or a field that is never shortened is too long
        if not llm or not getattr(llm, "configured", False):
            break
        room = {n: room_for(n, p.text[n]) for n in over}
        ask = {"fields": {n: {"text": p.text[n], "max_chars": room[n], **({"refused": refused[n]} if n in refused else {})}
                          for n in over}}
        try:
            # retries=0 (17 Dec 2026): a thinking model that answers nothing spent the whole 300 s budget on its own retries,
            # so the next model in the chain was never asked and three carousels fell back for want of an answer. 6000: the
            # 1600 it had went on thinking alone (22 Dec 2026)
            out = llm.chat_json(FIT, json.dumps(ask, ensure_ascii=False), max_tokens=6000, retries=0)
        except Exception as exc:  # noqa: BLE001 - check() below says what is still too long
            log.info("canva words not shortened: %s", str(exc)[:120])
            break
        got = (out or {}).get("fields") if isinstance(out, dict) else None
        if not isinstance(got, dict):
            break
        abbrev = out.get("abbrev") if isinstance(out.get("abbrev"), dict) else {}
        abbrev = {str(k).strip(): str(v) for k, v in abbrev.items()}
        for n in over:
            new = plain(got.get(n))
            pairs = accept(p, n, p.text[n], new, room[n], abbrev)
            if pairs is None:
                refused[n] = {"answer": new, "why": why_refused(p, n, p.text[n], new, room[n])}
                log.info("canva: shortening of %s refused (%s): %r", n, refused[n]["why"], new[:80])
                continue
            refused.pop(n, None)
            p.text[n] = new
            if n not in p.shortened:
                p.shortened.append(n)
            if pairs:
                page = n.split("_")[0]
                known = {t.casefold() for t, _ in p.feet.get(page, [])}
                p.feet[page] = p.feet.get(page, []) + [x for x in pairs if x[0].casefold() not in known]
                p.text[f"{page}_foot"] = foot_text(p.feet[page], p.lang)
    if p.kit == "carousel":
        settle(p)
    check(p)
    return p


# --- 3. pictures ----------------------------------------------------------------------------------------------------------

def circle(picture: bytes | None, cut_out: bool) -> bytes:
    """The round picture of the Canva pages (the bottle in Wan's file): a white disc with a soft shadow, and in it the post's
    cut-out or its photo filling it. Transparent outside the disc. 420 px, shown at 200-210."""
    from PIL import ImageFilter
    n, pad = 420, 18
    shadow = Image.new("L", (n, n), 0)
    ImageDraw.Draw(shadow).ellipse([pad + 3, pad + 8, n - pad + 3, n - pad + 8], fill=80)
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.putalpha(shadow.filter(ImageFilter.GaussianBlur(9)))
    face = Image.new("RGBA", (n, n), (255, 255, 255, 255))
    if picture:
        im = Image.open(io.BytesIO(picture)).convert("RGBA")
        if cut_out:
            box = int((n - 2 * pad) * 0.74)
            im.thumbnail((box, box))
            face.alpha_composite(im, ((n - im.width) // 2, (n - im.height) // 2))
        else:
            side = min(im.size)
            im = im.crop(((im.width - side) // 2, (im.height - side) // 2, (im.width + side) // 2, (im.height + side) // 2))
            face.alpha_composite(im.resize((n, n)))
    disc = Image.new("L", (n, n), 0)
    ImageDraw.Draw(disc).ellipse([pad, pad, n - pad, n - pad], fill=255)
    out.paste(face, (0, 0), disc)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def clear_png(n: int = 420) -> bytes:
    """A fully transparent square: what fills a picture circle when the post has no picture, so the page shows no circle."""
    buf = io.BytesIO()
    Image.new("RGBA", (n, n), (0, 0, 0, 0)).save(buf, "PNG")
    return buf.getvalue()


def letterbox(art: bytes, size: tuple[int, int] = (880, 660)) -> bytes:
    """The comic (square, four panels) inside the Canva frame (4:3) without cutting a panel: centred on the page's paper."""
    im = Image.open(io.BytesIO(art)).convert("RGB")
    im.thumbnail((size[0] * 2, size[1] * 2))
    w, h = size[0] * 2, size[1] * 2
    scale = min(w / im.width, h / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)))
    page = Image.new("RGB", (w, h), (242, 242, 244))
    page.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    buf = io.BytesIO()
    page.save(buf, "JPEG", quality=92)
    return buf.getvalue()


# --- 4. Canva Connect -----------------------------------------------------------------------------------------------------

def ready(store: Any) -> bool:
    """On only when Wan switched it on, the client id/secret are set and Canva has been connected."""
    if not (os.environ.get("CANVA_CLIENT_ID") and os.environ.get("CANVA_CLIENT_SECRET")):
        return False
    try:
        row = store.table("semasa_settings").select("value").eq("key", SETTINGS_KEY).limit(1).execute().data
        if not (row and (row[0].get("value") or {}).get("enabled") is True):
            return False
        return bool(store.table("semasa_canva_auth").select("id").eq("id", 1).limit(1).execute().data)
    except Exception as exc:  # noqa: BLE001 - a look-up that fails means "not now": Semasa draws it
        log.info("canva render not ready: %s", str(exc)[:120])
        return False


def _when(v: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
    except ValueError:
        return None


class Canva:
    """The few Connect API calls the render needs, with the sign-in kept in semasa_canva_auth.

    Canva rotates the refresh token on EVERY use and refuses an old one, so two workers refreshing at once (the media worker
    and a redraw run in different queues) would leave one of them holding a dead token, and a refresh token used twice can
    end the sign-in altogether. So the access token (valid for hours) is kept in the row and shared, and only one worker at a
    time may refresh: it claims the row with a 90-second lease (access_token "lock:<id>") by an update that only matches a row
    with no live token, and Postgres lets exactly one such update through. The others wait for the new token."""

    def __init__(self, store: Any, http: Any = requests) -> None:
        self.store, self.http, self._token = store, http, ""

    def _row(self) -> dict[str, Any]:
        row = self.store.table("semasa_canva_auth").select("*").eq("id", 1).limit(1).execute().data
        if not row:
            raise CanvaError("Canva is not connected (open the canva-oauth link once)")
        return row[0]

    def token(self) -> str:
        if self._token:
            return self._token
        for _ in range(60):
            r0 = self._row()
            now = datetime.now(UTC)
            at, exp = str(r0.get("access_token") or ""), _when(r0.get("expires_at"))
            if at and not at.startswith(LOCK) and exp and exp > now + timedelta(seconds=EARLY_S):
                self._token = at
                return at
            if at.startswith(LOCK) and exp and exp > now:
                time.sleep(2)                                      # another worker is refreshing: its token is moments away
                continue
            lock = LOCK + uuid.uuid4().hex
            q = (self.store.table("semasa_canva_auth")
                 .update({"access_token": lock, "expires_at": (now + timedelta(seconds=LEASE_S)).isoformat()})
                 .eq("id", 1).eq("refresh_token", r0["refresh_token"]))
            q = q.is_("expires_at", "null") if exp is None else q.lt("expires_at", (now + timedelta(seconds=EARLY_S)).isoformat())
            if not q.execute().data:
                time.sleep(1)                                      # someone else claimed it first
                continue
            return self._refresh(r0["refresh_token"], lock)
        raise CanvaError("Canva sign-in stayed busy for two minutes")

    def _refresh(self, refresh_token: str, lock: str) -> str:
        basic = base64.b64encode(f"{os.environ['CANVA_CLIENT_ID']}:{os.environ['CANVA_CLIENT_SECRET']}".encode()).decode()
        r = self.http.post(f"{API}/oauth/token", headers={"Authorization": f"Basic {basic}"},
                           data={"grant_type": "refresh_token", "refresh_token": refresh_token}, timeout=30)
        if r.status_code != 200:
            self.store.table("semasa_canva_auth").update({"access_token": None, "expires_at": None}) \
                .eq("id", 1).eq("access_token", lock).execute()
            raise CanvaError(f"Canva sign-in refused ({r.status_code}): connect Canva again")
        got = r.json()
        life = int(got.get("expires_in") or 3600)
        # the new refresh token is written back before anything else happens, whatever became of the lease
        self.store.table("semasa_canva_auth").update({
            "refresh_token": got.get("refresh_token") or refresh_token, "access_token": str(got["access_token"]),
            "expires_at": (datetime.now(UTC) + timedelta(seconds=life)).isoformat(),
            "scope": got.get("scope"), "updated_at": "now()"}).eq("id", 1).execute()
        self._token = str(got["access_token"])
        return self._token

    def _call(self, method: str, path: str, _again: bool = True, **kw: Any) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.token()}", **kw.get("headers", {})}
        r = self.http.request(method, f"{API}{path}", headers=headers, timeout=60,
                              **{k: v for k, v in kw.items() if k != "headers"})
        if r.status_code == 401 and _again:                        # the kept token died early: drop it and refresh once
            self.store.table("semasa_canva_auth").update({"access_token": None, "expires_at": None}) \
                .eq("id", 1).eq("access_token", self._token).execute()
            self._token = ""
            return self._call(method, path, False, **kw)
        if r.status_code >= 300:
            raise CanvaError(f"Canva {method} {path}: {r.status_code} {r.text[:200]}")
        return r.json() if r.content else {}

    def _wait(self, path: str, key: str) -> dict[str, Any]:
        for _ in range(POLL_MAX):
            job = self._call("GET", path).get("job") or {}
            if job.get("status") == "success":
                return job
            if job.get("status") == "failed":
                raise CanvaError(f"Canva {key} failed: {json.dumps(job.get('error') or {})[:200]}")
            time.sleep(POLL_S)
        raise CanvaError(f"Canva {key} did not finish in {int(POLL_S * POLL_MAX)} s")

    def upload(self, data: bytes, name: str) -> str:
        meta = json.dumps({"name_base64": base64.b64encode(name.encode()).decode()})
        job = self._call("POST", "/asset-uploads", data=data,
                         headers={"Content-Type": "application/octet-stream", "Asset-Upload-Metadata": meta}).get("job") or {}
        done = job if job.get("status") == "success" else self._wait(f"/asset-uploads/{job['id']}", "upload")
        return str(done["asset"]["id"])

    def autofill(self, template: str, data: dict[str, Any], title: str) -> str:
        body = {"brand_template_id": template, "title": title[:255], "data": data}
        job = self._call("POST", "/autofills", json=body).get("job") or {}
        done = job if job.get("status") == "success" else self._wait(f"/autofills/{job['id']}", "autofill")
        return str(done["result"]["design"]["id"])

    def export(self, design: str, pages: list[int], size: tuple[int, int] = (1080, 1080)) -> list[bytes]:
        body = {"design_id": design, "format": {"type": "png", "pages": pages, "width": size[0], "height": size[1]}}
        job = self._call("POST", "/exports", json=body).get("job") or {}
        done = job if job.get("status") == "success" else self._wait(f"/exports/{job['id']}", "export")
        out = []
        for url in done.get("urls") or []:
            r = self.http.get(url, timeout=60)
            if r.status_code != 200:
                raise CanvaError(f"a Canva page could not be downloaded ({r.status_code})")
            out.append(r.content)
        if len(out) != len(pages):
            raise CanvaError(f"Canva exported {len(out)} pages, {len(pages)} were asked for")
        return out


def to_jpeg(png: bytes) -> bytes:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def plan_cover(title: str, *, look: str, eyebrow: str, total: int, has_ground: bool, has_sticker: bool) -> Plan:
    """The cover page alone, for a carousel whose other pages stay as they are (rerender.redraw_cover)."""
    if look not in LOOKS:
        raise Skip(f"{look} has no Canva template")
    out = Plan(look=look, pages=["cover"])
    out.text.update(cover_label=(eyebrow or "").upper(), cover_title=str(title or "").strip(), cover_lead="",
                    cover_pager=f"01 / {total:02d}")
    if not out.text["cover_title"]:
        raise Skip("the cover has no title")
    if has_ground:
        out.pictures["cover_bg"] = "ground"
    out.pictures["cover_pic"] = "sticker" if has_sticker else "ground" if has_ground else "blank"
    return _done(out, True)


def plan_table(slide: dict[str, Any], *, look: str, lang: str, spot: int, total: int, kept: dict[str, str]) -> Plan:
    """One table page alone, picture `spot` of `total`, with the short wording it was last drawn with. Raises Skip when the words
    do not fit as they are: nothing is shortened here."""
    out = Plan(look=look, pages=["heat"], lang=lang)
    put_table(out, slide, lang)
    out.text["heat_pager"] = f"{spot:02d} / {total:02d}"
    _done(out, False)
    for n in over_long(out):
        if kept.get(n):
            out.text[n] = plain(kept[n])
    return _done(out, True)


def only_real_swatches(png: bytes, tiles: dict[str, str]) -> bytes:
    """The table page without the square of a colour no cell has."""
    gone = [box for t, box in SWATCHES.items() if t not in tiles.values()]
    if not gone:
        return png
    im = Image.open(io.BytesIO(png)).convert("RGB")
    paper = im.getpixel(SWATCH_PAPER)
    for box in gone:
        im.paste(paper, box)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def render(canva: Canva, p: Plan, *, ground: bytes | None, sticker: bytes | None, comic_art: bytes | None,
           title: str) -> list[bytes]:
    """Fill Wan's template with the plan, have Canva export the pages the post uses, and return them as JPEG bytes in order.
    A 4:5 picture gets the footer band again, its ends inside what Instagram's profile grid shows (house_frame.TALL_IN)."""
    data: dict[str, Any] = {k: {"type": "text", "text": v} for k, v in p.text.items()}
    made: dict[str, str] = {}

    def asset(key: str) -> str:
        if key not in made:
            if key == "ground":
                made[key] = canva.upload(ground or b"", "semasa-ground.jpg")
            elif key == "sticker":
                made[key] = canva.upload(circle(sticker, True), "semasa-circle.png")
            elif key == "ground_circle":
                made[key] = canva.upload(circle(ground, False), "semasa-circle.png")
            elif key == "blank":
                # no picture for the circle: nothing at all, never an empty white disc (Wan's sample, 17 Dec 2026)
                made[key] = canva.upload(clear_png(), "semasa-none.png")
            elif key == "comic":
                made[key] = canva.upload(letterbox(comic_art or b""), "semasa-comic.jpg")
            elif key == "kaklin":
                made[key] = canva.upload(to_jpeg(comic_art or b""), "semasa-kaklin.jpg")    # the square comic, as drawn
        return made[key]

    for fld, what in p.pictures.items():
        if what == "ground" and fld.endswith("_pic"):
            what = "ground_circle"
        data[fld] = {"type": "image", "asset_id": asset(what)}
    for fld, tn in p.tiles.items():
        data[fld] = {"type": "image", "asset_id": SPEC["tiles"][tn]}
    kit = SINGLE if p.kit == "single" else SPEC
    size = tuple(SINGLE["size"]) if p.kit == "single" else (1080, 1080)
    design = canva.autofill(kit["templates"][p.look], data, title)
    pngs = canva.export(design, [kit["pages"][k] for k in p.pages], size=size)
    log.info("canva: %d pages exported from design %s (%s)", len(pngs), design, p.look)
    if p.kit == "single":
        from .house_frame import refooted
        return [refooted(x) for x in pngs]
    return [to_jpeg(only_real_swatches(x, p.tiles) if k == "heat" else x) for k, x in zip(p.pages, pngs, strict=True)]


def comic_source(store: Any, row: dict[str, Any]) -> tuple[dict[str, Any] | None, bytes | None]:
    """The comic page's words and its drawing (the square art, before Semasa's own frame) from the comic job the carousel asked
    for; (None, None) when it asked for none or the drawing cannot be read."""
    from . import db
    meta = row.get("meta") or {}
    ids = [str(x) for x in (meta.get("comic_page_jobs") or []) if x] or (
        [str(meta["comic_page_job"])] if meta.get("comic_page_job") else [])
    if not ids:
        return None, None
    try:
        job = (store.table(db.MEDIA).select("meta").eq("id", ids[0]).limit(1).execute().data or [{}])[0]
        c = (job.get("meta") or {}).get("comic") or {}
        art = (c.get("art") or {}).get("path")
        script = c.get("script") if isinstance(c.get("script"), dict) else c
        caps = []
        for panel in (script.get("panels") or [])[:4]:
            lines = panel.get("lines") or []
            caps.append(str(panel.get("caption") or (lines[0].get("text") if lines else "") or ""))
        words = {"title": str(script.get("title") or c.get("title") or ""), "captions": caps}
        return words, (store.storage.from_(db.GENERATED_BUCKET).download(art) if art else None)
    except Exception as exc:  # noqa: BLE001 - no comic page from Canva: the carousel is drawn by Semasa instead
        log.info("canva: the comic could not be read (%s)", str(exc)[:120])
        return None, None
