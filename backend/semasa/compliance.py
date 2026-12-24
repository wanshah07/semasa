"""Pre-publish checks, ported from ws.regulab Studio's scanInner.

The patterns live in rules/compliance.json, which the page (web/src/lib/compliance.js)
reads too, so the badge Wan sees before he approves and the check the publisher runs
before it sends are the SAME rules. rules/cases.json is run by both test suites; a rule
that behaves differently in the two languages fails one of them.

scan(post, brand=None) -> list of {"hard": bool, "where": str, "msg": str}
A post with any hard flag must not be approved and must not be sent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import glossary

RULES_PATH = Path(__file__).resolve().parents[2] / "rules" / "compliance.json"
RULES: dict[str, Any] = json.loads(RULES_PATH.read_text(encoding="utf-8"))
QURAN: dict[str, Any] = RULES["quran"]

_WORD = re.compile(r"[a-z]+")
SAHKAN = re.compile(r"\[\s*SAHKAN\b[^\]\n]{0,200}\]?", re.I)       # an unresolved "to be verified" marker, in any field
ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFC]")
_TAG = re.compile(r"#\w+")
DOW_MS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _rx(rule: dict[str, Any]) -> re.Pattern[str]:
    return re.compile(rule["re"], re.I if "i" in rule.get("flags", "") else 0)


# A call to action is a WARNING, never a block (Wan, 23 Nov 2026: "remove blocker", on "Approval blocked: CTA share this"):
# it is still listed so it can be read, but it no longer stops Approve or the send.
HARD = [(_rx(r), r["label"]) for r in RULES["hard"]]
CTA = [(_rx(r), r["label"]) for r in RULES["cta"]]
SOFT = [(_rx(r), r["label"]) for r in RULES["soft"]]
SOCIAL_SRC = _rx(RULES["social_src"])
AGGREGATOR = _rx(RULES["aggregator"])
ANY_URL = _rx(RULES["any_url"])
NOT_ENGLISH = _rx(RULES["not_english"])
VAGUE = [_rx(r) for r in RULES["vague"]["phrases"]]
VAGUE_ANCHOR = _rx(RULES["vague"]["anchor"])
VAGUE_AHEAD = int(RULES["vague"]["ahead"])
VAGUE_FROM = str(RULES["vague"]["from"])
VAGUE_FIX = "Say exactly which, how many or from when: put the figure, the date or the entry number"
_SENT_END = re.compile(r"([.!?…])\s+")


def _esc(s: str) -> str:
    return re.escape(s)


def brand_url_re(brand: dict[str, Any]) -> re.Pattern[str]:
    parts = [RULES["brand_url_always"]]
    host = re.sub(r"^https?://", "", str(brand.get("website") or ""))
    host = re.sub(r"^www\.", "", host)
    host = re.sub(r"/.*$", "", host).strip()
    if host and "kkmhalalconsultant" not in host.lower():
        parts.append(_esc(host))
    return re.compile("(" + "|".join(parts) + ")", re.I)


def brand_mark_re(brand: dict[str, Any]) -> re.Pattern[str] | None:
    bits = []
    for key in ("website", "name", "handle", "tagline"):
        x = brand.get(key)
        if isinstance(x, str) and len(x.strip()) > 2:
            bits.append(_esc(re.sub(r"^www\.", "", x.strip(), flags=re.I)))
    if not bits:
        return None
    return re.compile(r"(?:www\.)?(?:" + "|".join(bits) + ")", re.I)


def platforms_for(stream: str) -> list[str]:
    return RULES["platforms"].get(stream, RULES["platforms"]["regulab"])


FILM_PLATFORMS: tuple[str, ...] = tuple(RULES.get("film_platforms") or ("instagram", "facebook", "tiktok"))


def film_platforms_for(stream: str) -> list[str]:
    """The stream's platforms a FILM may go to (Wan, 22 Nov 2026: "film and motion only for ig reel, facebook and tiktok"):
    Instagram (a Reel) and Facebook for ws.regulab, none for LinkedIn. TikTok is asked for per post on top (publisher)."""
    return [p for p in platforms_for(stream) if p in FILM_PLATFORMS]


def platforms_of(post: dict[str, Any]) -> list[str]:
    """The platforms THIS post goes to: the ones Wan chose (`channels`, a Motion film queued to some of them), else every
    platform of its stream. A name the stream does not have is ignored, and an empty choice means all."""
    plats = platforms_for(post.get("stream") or "regulab")
    chosen = post.get("channels")
    if isinstance(chosen, list) and chosen:
        picked = [p for p in plats if p in chosen]
        return picked or plats
    return plats


def lang_of(post: dict[str, Any]) -> str:
    return post.get("lang") or RULES["default_lang"].get(post.get("stream") or "regulab", "bm")


def text_of(post: dict[str, Any], plat: str, lang: str) -> str:
    """Language is the OUTER key and platform the inner one: text[lang][plat]."""
    t = post.get("text") or {}
    return str(((t.get(lang) or {}).get(plat)) or "")


def dow_of(iso_date: str) -> int | None:
    """Weekday of a YYYY-MM-DD date, 0 = Sunday (Studio's convention)."""
    from datetime import date
    try:
        y, m, d = (int(x) for x in iso_date[:10].split("-"))
        return (date(y, m, d).weekday() + 1) % 7
    except (ValueError, AttributeError):
        return None


def tabung(raw: Any) -> list[tuple[str, str]]:
    """Wan's own list of Indonesian words to avoid (semasa_settings.bahasa.indo, edited in Tetapan):
    [(indo, bm)], lowercase, deduped, minus anything the built-in list already catches."""
    out: list[tuple[str, str]] = []
    seen = set(RULES["indo"])
    for e in raw if isinstance(raw, list) else []:
        indo = re.sub(r"\s+", " ", _str(e.get("indo") if isinstance(e, dict) else e)).strip().lower()
        bm = _str(e.get("bm") if isinstance(e, dict) else "").strip()
        if indo and indo not in seen:
            seen.add(indo)
            out.append((indo, bm))
    return out


def indo_hits(text: str, extra: list[tuple[str, str]]) -> list[str]:
    """Messages for every Indonesian word in `text`: the built-in list, then Wan's tabung. A tabung
    entry of several words is matched as a phrase; one word is matched as a whole word."""
    low = text.lower()
    words = _WORD.findall(low)
    msgs = [f'Bahasa Indonesia word "{w}"' for w in RULES["indo"] if w in words]
    for indo, bm in extra:
        hit = indo in words if re.fullmatch(r"[a-z]+", indo) else \
            re.search(r"(?<![a-z])" + re.escape(indo) + r"(?![a-z])", low) is not None
        if hit:
            msgs.append(f'Bahasa Indonesia word "{indo}" (tabung' + (f': write "{bm}")' if bm else ")"))
    return msgs


def avoid_line(indo_extra: Any) -> str:
    """The tabung as one instruction for a writer's prompt ("" when the list is empty)."""
    items = [f'"{i}"' + (f' (write "{b}")' if b else "") for i, b in tabung(indo_extra)]
    return ("\nALSO NEVER USE these Indonesian words or phrases (Wan's own list; they have slipped through before): "
            + "; ".join(items) + ".") if items else ""


# Ingredient, chemical and scientific terms stay in their ORIGINAL form (Wan, 17 Dec 2026: "for term macam kitosan dan yang
# lain, tulis dalam original term 'chitosan'", then "minyak kadena, polisakarida semua in English"). One sentence, added to every
# writer that writes ws.regulab words (ideas, its revise, enrich, the comic writer, the Canva shortener); rules/compliance.json
# `soft` warns on the Malay-ised forms that slipped through before.
ORIGINAL_TERMS = (
    "\nTECHNICAL TERMS IN THEIR ORIGINAL FORM. An ingredient, chemical, drug, plant oil or scientific term is written in its "
    "original international form (the INCI name, or the English one), never Malay-ised: chitosan (not kitosan), polysaccharide "
    "(not polisakarida), camphor (not kamfor), methyl salicylate (not metil salisilat), cade oil (not minyak kadena), "
    "genotoxic (not genotoksik), biocompatible, antimicrobial, derivative, probiotic culture. The name of a test, a condition "
    "or a scientific idea is English too: patch test (not ujian tampal), contact dermatitis (not dermatitis sentuhan), free "
    "radical (not radikal bebas), oxidative stress, amino acid, fatty acid, collagen, enzyme, preservative (not pengawet), "
    "emulsifier, heavy metal, active ingredient (not bahan aktif), shelf life, stability test. A Latin name stays as written. "
    "Only the term changes, never the language of the post: in a Malay post the sentence around it stays Malaysian Malay and "
    "everyday words (kimia, mineral, vitamin, bakteria) stay Malay; an English post stays English.")


# Plain words for a beginner (Wan, 17 Dec 2026: "ayat untuk content semua kaku, kena improvekan bagi macam remaja baru belajar
# atau orang bukan teknikal"). The stiffness came from two places: the writer copying an instrument's legal wording ("hendaklah
# mematuhi semua perundangan ... yang berkuat kuasa") and report voice, and the Canva shortener, which then could only drop
# words and left notes ("Notifikasi sebelum jual pasaran."). One block, given to every writer of ws.regulab words.
PLAIN_VOICE = (
    "\nBAHASA MUDAH (Wan, 17 Dec 2026). Write for a 16-year-old who is just starting to learn this, or a shop owner who has "
    "never read a regulation. Explain it the way you would to a friend over teh tarik, then check every fact is still exact.\n"
    "- One idea per sentence, about 15 words at most. Start from the reader: \"Kalau korang jual ...\", \"Maksudnya ...\", "
    "\"Senang cerita ...\".\n"
    "- Never copy an instrument's legal wording into a sentence (\"hendaklah\", \"berkuat kuasa\", \"pihak berkuasa "
    "berwibawa\", \"adalah dimaklumkan\", \"menyalahi perundangan\"): say what it means (\"mesti\", \"terpakai "
    "sekarang\", the body's own name, \"langgar undang-undang\"). The instrument and clause go in the citation.\n"
    "- Verbs, not piles of nouns: \"NPRA boleh batalkan notifikasi\", not \"pembatalan notifikasi oleh pihak berkuasa\".\n"
    "- A word the reader may not know is explained right there in everyday words, or in the footnote.\n"
    "- Every slide, page and box reads as whole sentences, never as notes. A title is a short phrase or question a reader "
    "understands alone (\"Apa itu chitosan?\", \"Siapa kena minta waranti?\").\n"
    "- Never clipped or telegraphic: keep the small words people say (\"Boleh tambah vitamin lebih dari had?\", not "
    "\"Tambah vitamin lebih had?\"). No room: say less, never chop words out.\n"
    "- When a sentence in full Malay would be hard to follow, mix in English the way Malaysians talk (\"Kalau nak upload "
    "label, upload saiz biasa je.\"). A technical or trade term is written in English, never an invented Malay form.\n"
    "Stiff -> natural, for the register only (never copy these facts):\n"
    "  \"Operasi perniagaan hendaklah mematuhi semua perundangan dan peraturan yang berkuat kuasa.\" -> \"Syarikat korang "
    "mesti ikut semua undang-undang, bukan peraturan halal sahaja.\"\n"
    "  \"Ulasan ini menyenaraikan sifat yang menjadikan bahan tersebut menarik untuk produk penjagaan diri.\" -> \"Kenapa "
    "pembuat kosmetik minat bahan ni? Ulasan tu bagi empat sebab.\"\n"
    "  \"Notifikasi sebelum jual pasaran.\" -> \"Buat notifikasi dulu, baru jual.\"")


MAX_PICTURES: int = RULES["max_pictures"]      # what Facebook and Threads take on one post, every page counted
MAX_POINTS = 5            # points on ONE slide; the number of slides has no limit (Wan, 9 Nov 2026)


def _str(v: Any) -> str:
    return "" if v is None else str(v)


def normalise_slides(raw: Any) -> list[dict[str, Any]]:
    """[{title, points[]}]: the one shape the writer, the page, the renderer and this scan use.
    Mirrored exactly by normaliseSlides in web/src/lib/compliance.js."""
    out: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return out
    for s in raw:
        if isinstance(s, str):
            s = {"title": s}
        if not isinstance(s, dict):
            continue
        title = _str(s.get("title")).strip()[:240]
        pts = s.get("points")
        if isinstance(pts, str):
            pts = pts.split("\n")
        # a point is one line: the page edits points as lines, so "a\nb" stored as one point reads as two there
        lines = [ln for p in (pts if isinstance(pts, list) else []) for ln in _str(p).split("\n")]
        points = [ln.strip()[:400] for ln in lines if ln.strip()][:MAX_POINTS]
        body = _str(s.get("body")).strip()
        if body and not points:
            points = [body[:400]]
        extra = slide_extras(s)
        if title or points or any(extra.get(k) for k in SLIDE_WORDS) or extra.get("ayat"):
            out.append({"title": title, "points": points, **extra})
    return out


# AYAT AL-QURAN ON A SLIDE (Wan, 16 Nov 2026). A slide names a verse by surah:ayat in `ayat`; the Arabic (`ayat_ar`), the
# translation (`ayat_tr`) and the translation's edition and source (`ayat_ed`) are fetched from a published source by
# backend/semasa/quran.py or web/src/lib/quran.js, never typed; `ayat_ok` is Wan's tick that he checked the verse fits (a warning
# only since 4 Dec 2026, no longer a block).
# `ayat_label` ("Al-Baqarah 2:168") is never taken from what was stored: it is worked out here from the reference, so the
# name on the card cannot disagree with the verse. Mirrored exactly by ayatRef / ayatLabel / ayatExtras in compliance.js.
AYAT_REF = re.compile(r"^(\d{1,3}):(\d{1,3})(?:-(\d{1,3}))?$")
AYAT_ED = re.compile(r"^[a-z]{2}\.[a-z]{2,20}@(alquran\.cloud|quran\.com)$")
AYAT_TEXT_CAP = 6000


def ayat_ref(ref: Any) -> tuple[int, int, int] | None:
    """(surah, first ayat, last ayat) of a reference to ayat that exist, at most QURAN["max_span"] of them; else None."""
    m = AYAT_REF.match(_str(ref).strip())
    if not m:
        return None
    surah, first = int(m.group(1)), int(m.group(2))
    last = int(m.group(3)) if m.group(3) else first
    if not 1 <= surah <= len(QURAN["surahs"]):
        return None
    if not (1 <= first <= last <= int(QURAN["surahs"][surah - 1][1])) or last - first + 1 > int(QURAN["max_span"]):
        return None
    return surah, first, last


def ayat_label(ref: Any) -> str:
    p = ayat_ref(ref)
    if not p:
        return ""
    surah, first, last = p
    return f"{QURAN['surahs'][surah - 1][0]} {surah}:{first}" + (f"-{last}" if last != first else "")


def ayat_extras(s: dict[str, Any]) -> dict[str, Any]:
    ref = _str(s.get("ayat")).strip()
    if not AYAT_REF.match(ref):
        return {}
    out: dict[str, Any] = {"ayat": ref}
    for k in ("ayat_ar", "ayat_tr"):
        v = _str(s.get(k)).strip()[:AYAT_TEXT_CAP]
        if v:
            out[k] = v
    ed = _str(s.get("ayat_ed")).strip()
    if AYAT_ED.match(ed):
        out["ayat_ed"] = ed
    if _str(s.get("ayat_ok")).strip() == "1":
        out["ayat_ok"] = "1"
    lab = ayat_label(ref)
    if lab:
        out["ayat_label"] = lab
    return out


# A slide's own design (Studio's per-slide editor, brought over 27 Sep 2026): the words each design draws besides the
# headline and the points, and how it is drawn. Kept only when set, in this order, so a slide written before these
# existed compares equal to itself. Mirrored exactly by slideExtras in web/src/lib/compliance.js.
# `foot` is the small definition note under the words ("Definisi: PIF = ..."; glossary.py), `footnote` the source line.
SLIDE_WORDS = {"lead": 400, "eyebrow": 80, "chip": 60, "note": 240, "footnote": 300, "foot": 300}
SLIDE_STYLE = {
    # one letter per card family: grid, era, photo, image, hand, and the four poster looks (marker, torn, block, neon). It was
    # [gepi] until 16 Nov 2026, so a slide set to a Hand-drawn template lost its choice here and was drawn as the set's design
    "template": re.compile(r"^[gepihmtbndklswfx]_[a-z]{2,8}$"),
    "scrim": re.compile(r"^(none|light|medium|heavy)$"),
    "bg": re.compile(r"^(none|post_image|lib:g_[a-z0-9]{2,30}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"),
    "mascot": re.compile(r"^(none|[a-z]{2,20})$"),
    # typography and the character's placement (Wan, 3 Oct 2026); 100% is the default and is never stored
    "type_size": re.compile(r"^(60|70|80|90|110|120)$"),
    "font": re.compile(r"^(sans|round|hand)$"),
    "mascot_pos": re.compile(r"^(bl|bc|br)$"),
    "mascot_size": re.compile(r"^(60|80|130|160)$"),
    "layout": re.compile(r"^(table|list|flow)$"),       # the body of the house poster (house_poster.py, 23 Dec 2026)
}


# Speaker photos for the event poster (Wan, 4 Oct 2026): up to six, comma-joined and in the order of the slide's points, each
# one a file Wan uploaded to the reference bucket as "ref:<user id>/<file>" or empty ("no photo for this speaker").
# Mirrored exactly by photoTokens in web/src/lib/compliance.js.
PHOTO_TOKEN = re.compile(r"^ref:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[\w.\-]{1,120}$")
MAX_PHOTOS = 6


def photo_tokens(raw: Any) -> list[str]:
    """The tokens of a `photos` value in point order, an unusable entry becoming "" and trailing blanks dropped."""
    parts = [x.strip() for x in (raw if isinstance(raw, list) else _str(raw).split(","))][:MAX_PHOTOS]
    toks = [x if PHOTO_TOKEN.match(x) else "" for x in parts]
    while toks and not toks[-1]:
        toks.pop()
    return toks


def slide_extras(s: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, cap in SLIDE_WORDS.items():
        v = _str(s.get(k)).strip()[:cap]
        if v:
            out[k] = v
    for k, rx in SLIDE_STYLE.items():
        v = _str(s.get(k)).strip()
        if v and rx.match(v):
            out[k] = v
    toks = photo_tokens(s.get("photos"))
    if any(toks):
        out["photos"] = ",".join(toks)
    out.update(ayat_extras(s))
    return out


def slide_text(sl: dict[str, Any]) -> str:
    """Every word a slide can put on the picture, for the scan."""
    return "\n".join([sl.get("title") or "", *(sl.get("points") or []), *(sl.get(k) or "" for k in SLIDE_WORDS)])


def slide_body(sl: dict[str, Any]) -> str:
    """The words a slide SAYS, without its definition note: what the glossary check reads for the terms the slide uses."""
    return "\n".join([sl.get("title") or "", *(sl.get("points") or []), *(sl.get(k) or "" for k in SLIDE_WORDS if k != "foot")])


def drawn_words(raw: Any) -> list[Any]:
    """The words a drawn set was drawn from, without the hook slide the renderer puts in front of a content first slide
    (carousel.with_front_cover): that page is the renderer's, not a slide written here, so it never counts as a difference."""
    return [s for s in raw if not (isinstance(s, dict) and s.get("front_cover"))] if isinstance(raw, list) else []


def slides_key(raw: Any) -> str:
    """Comparable form of a slide list: equal keys mean the same words."""
    return json.dumps(normalise_slides(raw), ensure_ascii=False, separators=(",", ":"))


def thread_parts(text: str, sep: str = "---") -> list[str]:
    """A Threads caption as its posts (Wan, 10 Nov 2026: a thread, not one post): the pieces between lines holding only `sep`,
    trimmed, empty ones dropped. A caption with no separator is one post."""
    return [p.strip() for p in re.split(rf"(?m)^[ \t]*{re.escape(sep)}[ \t]*$", str(text or "")) if p.strip()]


def scan(post: dict[str, Any], brand: dict[str, Any] | None = None,
         schedule: dict[str, list[str]] | None = None, indo_extra: Any = None) -> list[dict[str, Any]]:
    brand = {**RULES["brand"], **(brand or {})}
    stream = post.get("stream") or "regulab"
    flags: list[dict[str, Any]] = []
    extra = tabung(indo_extra)

    def add(hard: bool, where: str, msg: str) -> None:
        flags.append({"hard": hard, "where": where, "msg": msg})

    lang = lang_of(post)
    burl = brand_url_re(brand)
    limits = RULES["limits"].get(stream, {})
    vague_hard = vague_blocks(post)
    for p in platforms_of(post):
        where = f"Caption ({p})"
        t = text_of(post, p, lang)
        if not t:
            add(True, where, "empty")
            continue
        lim = limits.get(p)
        if lim and lim.get("parts"):
            # a thread: every post has the limit, and there are at most `parts` of them
            posts = thread_parts(t, lim.get("separator") or "---")
            if len(posts) > lim["parts"]:
                add(True, where, f"{len(posts)} posts in the thread, over the {lim['parts']} limit")
            for n, part in enumerate(posts, 1):
                if len(part) > lim["max"]:
                    add(True, where, f"post {n} of the thread is {len(part)} chars, over the {lim['max']} limit")
        elif lim and len(t) > lim["max"]:
            add(True, where, f"{len(t)} chars, over the {lim['max']} limit")
        for rx, label in HARD:
            if rx.search(t):
                add(True, where, label)
        for rx, label in CTA:
            if rx.search(t):
                add(False, where, label)
        for rx, label in SOFT:
            if rx.search(t):
                add(False, where, label)
        if SOCIAL_SRC.search(t):
            add(True, where, "names a social source. Never say the idea came from Reddit, YouTube, a forum or a post.")
        for phrase in vague_hits(sentences(t)):
            add(vague_hard, where, f'vague: "{phrase}". {VAGUE_FIX} in that sentence or the two after it.')
        words = _WORD.findall(t.lower())
        for msg in indo_hits(t, extra):
            add(True, where, msg)
        for w, why in RULES["indo_soft"]:
            if w in words:
                add(False, where, why)
        if burl.search(t):
            add(True, where, "the ws.regulab website. The artwork footer already carries it.")
        elif ANY_URL.search(t):
            add(False, where, "a link. Naming the instrument usually reads better than pasting a URL.")
        if re.search(r"kepada\s+bapak", t, re.I):
            add(False, where, '"kepada bapak" reads as Bahasa Indonesia')
        if ARABIC.search(t):
            add(False, where, "Arabic script in the caption. Semasa does not check it. Name a verse by surah and ayat "
                              "(Al-Baqarah 2:168); the verse itself is drawn on its slide.")
        tags = len(_TAG.findall(t))
        if lim and tags > lim["hashtags"]:
            add(False, where, f"{tags} hashtags, over the {lim['hashtags']} limit")
        if p == "linkedin" and t.strip().endswith("?"):
            add(False, where, "ends with a question")
        for written in unexplained(glossary.strip_definisi(t), glossary.defined_in_caption(t)):
            add(False, where, EXPLAIN.format(written))
        if stream == "linkedin":
            hit = AGGREGATOR.search(t)
            if hit:
                add(True, where, f'cites "{hit.group(0)}", a blog or news aggregator. '
                                 "On LinkedIn cite the instrument, not where you read it.")
            mark = brand_mark_re(brand)
            if mark and mark.search(t):
                add(True, where, "a ws.regulab mark on LinkedIn. That stream is Wan's own byline.")
            if NOT_ENGLISH.search(t):
                add(True, where, "reads as Bahasa Malaysia. The LinkedIn stream is English: write the caption in English.")

    # The other language is not sent, so its problems warn; they block the moment it is switched.
    other = "en" if lang == "bm" else "bm"
    for p in platforms_of(post):
        t = text_of(post, p, other)
        if not t:
            continue
        tag = "BM" if other == "bm" else "EN"
        for rx, label in HARD + CTA:
            if rx.search(t):
                add(False, f"{tag} variant ({p})", label)
        for msg in indo_hits(t, extra):
            add(False, f"{tag} variant ({p})", msg)
        for phrase in vague_hits(sentences(t)):
            add(False, f"{tag} variant ({p})", f'vague: "{phrase}". {VAGUE_FIX} in that sentence or the two after it.')

    # AN UNRESOLVED [SAHKAN: ...] BLOCKS (5 Dec 2026). The writer is told to put the marker in the citation when an FAQ names no
    # instrument "so Wan supplies it before approval" (ideas.py), and nothing looked for it: six posts were approved and scheduled
    # with "[SAHKAN: instrumen yang menetapkannya]" as their source line. Wherever it sits (caption, slide, source), it blocks.
    marked = [("Source", str(post.get("citation") or ""))]
    marked += [(f"{p} caption ({lang})", str(v or "")) for lang, per in (post.get("text") or {}).items() if isinstance(per, dict)
               for p, v in per.items() if p in ("instagram", "facebook", "threads", "linkedin", "tiktok")]
    marked += [(f"Slide {i + 1}", slide_text(sl)) for i, sl in enumerate(normalise_slides(post.get("slides")))]
    for where, t in marked:
        m = SAHKAN.search(t)
        if m:
            add(True, where, f'unresolved marker "{m.group(0)[:80]}": supply what it asks for, or remove it')

    # The citation is printed on the artwork's source line, so it is judged like the artwork.
    cit = str(post.get("citation") or "")
    alts = [str(m.get("alt") or "") for m in (post.get("media") or []) if isinstance(m, dict)]
    for where, t in [("Source", cit)] + [(f"Picture {i + 1} alt text", a) for i, a in enumerate(alts)]:
        if not t:
            continue
        for rx, label in CTA:
            if rx.search(t):
                add(False, where, label)
        if burl.search(t):
            add(True, where, "the ws.regulab website")
        if SOCIAL_SRC.search(t):
            add(True, where, "names a social source. A post stands on the instrument, never on where the idea was spotted.")
        if stream == "linkedin":
            hit = AGGREGATOR.search(t)
            if hit:
                add(True, where, f'cites "{hit.group(0)}", a blog or news aggregator. Cite the instrument.')
            mark = brand_mark_re(brand)
            if mark and mark.search(t):
                add(True, where, "a ws.regulab mark on LinkedIn")

    # Slides are artwork: judged like a caption, and what is DRAWN must be what is written.
    caption_defined: set[str] = set()
    for p in platforms_of(post):
        caption_defined |= glossary.defined_in_caption(text_of(post, p, lang))

    def artwork(items: list[dict[str, Any]], label: str, explain: bool = False) -> None:
        for i, sl in enumerate(items):
            where = f"{label} {i + 1}"
            t = slide_text(sl)
            if explain:
                # a term the slide uses is explained by its own footnote or by the caption's Definisi line (a cover and a
                # closing slide carry no footnote, so the caption is where theirs goes)
                for written in unexplained(slide_body(sl), glossary.defined_in(sl.get("foot") or "") | caption_defined):
                    add(False, where, EXPLAIN.format(written))
            for rx, lab in HARD:
                if rx.search(t):
                    add(True, where, lab)
            for rx, lab in CTA:
                if rx.search(t):
                    add(False, where, lab)
            if SOCIAL_SRC.search(t):
                add(True, where, "names a social source. A post stands on the instrument, never on where the idea was spotted.")
            for msg in indo_hits(t, extra):
                add(True, where, msg)
            if burl.search(t):
                add(True, where, "the ws.regulab website. Only the artwork footer carries it.")
            if stream == "linkedin":
                hit = AGGREGATOR.search(t)
                if hit:
                    add(True, where, f'cites "{hit.group(0)}", a blog or news aggregator. Cite the instrument.')
                mark = brand_mark_re(brand)
                if mark and mark.search(t):
                    add(True, where, "a ws.regulab mark on LinkedIn")
            if ARABIC.search(t):
                add(False, where, "Arabic script typed on the slide. Semasa does not check it. "
                                  "Ayat al-Quran goes in the slide's Ayat field, which fetches the verse.")
            if sl.get("ayat"):
                lab = sl.get("ayat_label")
                want = QURAN["editions"]["linkedin" if stream == "linkedin" else "regulab"]["id"]
                if not lab:
                    add(True, where, f'ayat "{sl["ayat"]}" does not exist (surah:ayat, at most {QURAN["max_span"]} ayat). '
                                     "Correct the reference.")
                elif not (sl.get("ayat_ar") and sl.get("ayat_tr") and sl.get("ayat_ed")):
                    add(True, where, f"the words of {lab} have not been fetched. Press Ambil ayat: a verse is never typed.")
                elif not str(sl["ayat_ed"]).startswith(want + "@"):
                    add(True, where, f"{lab} carries another stream's translation. Press Ambil ayat again.")
                elif not sl.get("ayat_ok"):
                    # a warning, not a block (Wan, 4 Dec 2026: "unblock ayat alquran slides"): the words come from two published
                    # sources that were compared letter for letter, so the tick no longer holds a post back; it stays as a prompt
                    add(False, where, f"check {lab}: read the verse and its translation, then tick that it fits this post.")

    slides = normalise_slides(post.get("slides"))
    artwork(slides, "Slide", explain=True)
    # a vague line on a slide is pinned down on that slide or the next two (a cover may tease what slide 2 states exactly)
    for phrase in vague_hits([slide_text(sl) for sl in slides]):
        add(vague_hard, "Slides", f'vague: "{phrase}". {VAGUE_FIX} on that slide or the two after it.')
    # A carousel has as many slides as its story needs: no minimum and no maximum (Wan, 9 Nov 2026: "make sure no limit or min
    # carousel slide"). What stays is the closing line, because the last slide is where a carousel leaves its reader: a statement
    # that leaves them curious. One slide is a single card and is not a carousel.
    if len(slides) > 1:
        last = slides[-1]
        if not (last.get("title") or last.get("lead")):
            add(True, "Carousel", "write the closing line: one statement that leaves them curious. Not a question, not an ask.")
    # A poster, card or carousel from the Design tab carries its own words: the same rules, but it is not a drawing
    # of this post's slides, so it is never compared with them.
    for k, m in enumerate(post.get("media") or []):
        if isinstance(m, dict) and "artwork" in m:
            artwork(normalise_slides(m["artwork"]), f"Design {k + 1}, slide")
    drawn = [m for m in (post.get("media") or []) if isinstance(m, dict) and "slides" in m]
    # `undrawn`: the words on the job were changed (enrich, Tulis semula bahasa mudah) and the pictures not drawn again yet
    if any(m.get("undrawn") or slides_key(drawn_words(m.get("slides"))) != slides_key(slides) for m in drawn):
        add(True, "Slides", "the slide pictures carry different words from the slides written here. "
                            "Draw them again (Jana slaid) so what is sent is what was checked.")
    elif slides and not drawn:
        add(False, "Slides", "written but not drawn yet. Only drawn slides are sent.")
    pictures = sum(int(m.get("pictures") or 0) for m in (post.get("media") or []) if isinstance(m, dict))
    if stream != "linkedin" and pictures > MAX_PICTURES:
        add(False, "Pictures", f"{pictures} pictures, and Facebook and Threads take {MAX_PICTURES} at most. "
                               "Take a slide out and draw them again (Jana slaid).")

    flags.extend(fact_flags(post))
    if stream == "regulab" and post.get("domain") == "fatwa":
        body = text_of(post, "facebook", lang) + text_of(post, "instagram", lang)
        if not re.search(r"diwartakan", body, re.I):
            add(True, "Post", "fatwa: gazette warning missing (diwartakan)")
    if stream == "regulab" and "instagram" in platforms_of(post) and not (post.get("media") or []):
        add(False, "Post", "instagram needs an image")
    if stream == "regulab" and schedule and post.get("date") and post.get("domain"):
        dow = dow_of(str(post["date"]))
        allow = schedule.get(str(dow)) if dow is not None else None
        if allow and post["domain"] not in allow and post["domain"] not in RULES.get("rota_any_day", []):
            add(False, "Rota", f"{DOW_MS[dow]} carries {' and '.join(allow)}, and this is {post['domain']}. A note, not a block.")
    return flags


EXPLAIN = 'explain "{}": add a footnote (Nota kaki)'


def unexplained(body: str, defined: set[str]) -> list[str]:
    """The glossary terms `body` uses (as written) that nothing in `defined` explains. A warning only, never a block (Wan,
    22 Nov 2026): the glossary is Wan's list and a term he did not expect to need a note is his call. Mirrored by unexplained
    in web/src/lib/compliance.js."""
    return [written for e, written in glossary.used(body) if e["id"] not in defined]


def sentences(text: str) -> list[str]:
    """A caption as sentences: a full stop, ! ? or … followed by a space ends one, and so does a line break ("2.0%" does not).
    Mirrored exactly by sentences in web/src/lib/compliance.js."""
    return [s.strip() for s in _SENT_END.sub(r"\1\n", str(text or "")).split("\n") if s.strip()]


def vague_hits(units: list[str]) -> list[str]:
    """The vague phrases in `units` (a caption's sentences, or a deck's slides) that nothing pins down: no figure, date, entry
    number or Annex in the same unit or the next VAGUE_AHEAD. One phrase per unit, each named once, in order.
    Wan, 16 Nov 2026: "make sure no vague content post". Mirrored exactly by vagueHits in web/src/lib/compliance.js."""
    out: list[str] = []
    for i, unit in enumerate(units):
        for rx in VAGUE:
            m = rx.search(unit)
            if not m:
                continue
            if not VAGUE_ANCHOR.search("\n".join(units[i:i + 1 + VAGUE_AHEAD])):
                phrase = re.sub(r"\s+", " ", m.group(0)).strip().lower()
                if phrase not in out:
                    out.append(phrase)
            break
    return out


def vague_blocks(post: dict[str, Any]) -> bool:
    """A vague phrase never blocks a post any more: it is a note on every platform and every post, old or new."""
    return False        # Wan, 21 Nov 2026: no word blocker ("banyak produk" and the like): a note, never a block


def fact_plain(text: Any) -> str:
    """Words only, one space between: how a checked statement is looked for in the post as it is now."""
    return " ".join(re.sub(r"[^\w]+", " ", str(text or "").lower()).split())


def fact_flags(post: dict[str, Any]) -> list[dict[str, Any]]:
    """What the fact checker found (fact_check.py), for the statements whose words are STILL in the post: rewriting the sentence
    clears it at once. A `risk` item stops the approval unless Wan accepted that very statement ("approve with risk");
    such a flag carries `risk` and `fact` so the page and Telegram can offer it. Mirrored exactly by factFlags in
    compliance.js."""
    fc = post.get("fact_check")
    items = fc.get("items") if isinstance(fc, dict) and isinstance(fc.get("items"), list) else []
    if not items:
        return []
    lang = lang_of(post)
    said = [str(post.get("hook") or ""), *(text_of(post, p, lang) for p in platforms_for(post.get("stream") or "regulab"))]
    said += [slide_text(s) for s in normalise_slides(post.get("slides"))]
    said += [slide_text(s) for m in (post.get("media") or []) if isinstance(m, dict) and "artwork" in m
             for s in normalise_slides(m["artwork"])]
    body = f" {fact_plain(chr(10).join(said))} "
    accepted = {fact_plain(a.get("words")) for a in (fc.get("accepted") or []) if isinstance(a, dict)}
    out = []
    for it in items:
        words = _str(it.get("words")) if isinstance(it, dict) else ""
        key = fact_plain(words)
        if not key or f" {key} " not in body:
            continue
        risk, taken = it.get("level") == "risk", key in accepted
        msg = f'"{words}": {_str(it.get("why")) or "not found in the source"}'
        if _str(it.get("quote")):
            msg += f' The source says: "{_str(it.get("quote"))}"'
        if risk and taken:
            msg += " (approved with risk by you)"
        flag: dict[str, Any] = {"hard": risk and not taken, "where": "Fact check", "msg": msg}
        if risk and not taken:
            flag.update(risk=True, fact=words)
        out.append(flag)
    return out


def risks(flags: list[dict[str, Any]]) -> list[str]:
    """The statements Wan may approve with risk, when they are ALL that stops the approval; [] when anything else does."""
    hard = [f for f in flags if f["hard"]]
    return [f["fact"] for f in hard] if hard and all(f.get("risk") for f in hard) else []


def hard_count(flags: list[dict[str, Any]]) -> int:
    return sum(1 for f in flags if f["hard"])
