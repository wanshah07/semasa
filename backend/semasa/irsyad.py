"""Hadith and sirah posts from the Mufti of the Federal Territories' own series, Irsyad al-Hadith (Wan, 1 Dec 2026: "isikan sumber
sirah dan hadis dan sumber lain yang perlu").

THE SOURCE IS A MALAYSIAN AUTHORITY IN MALAY. muftiwp.gov.my/ms/artikel/irsyad-al-hadith lists 574 numbered entries (read
1 Dec 2026), each the Mufti's Office answering "is this hadith true, and what does it mean" with the hadith's grading and its
sources. No Malay hadith collection is open on the internet (the open ones carry English and Indonesian only), and a hadith
rendered into Malay by a model is exactly what must never happen, so a hadith post is written FROM THE ENTRY: the writer reads the
Mufti's page and says what the Mufti says, nothing it does not.

Two kinds come out of the index, chosen from the entry's TITLE alone (the page is read by the writer later):
  hadith  an entry about food, drink, health, medicine, cleanliness, dress, trade or wealth: the claims a halal, food, cosmetics
          or pharmaceutical audience hears ("Benarkah Nabi SAW melarang memakan ikan yang tidak bersisik?"), 43 of the 613 titles;
  sirah   an entry about the Prophet's life or his Companions, 11 of them (Halimah, Khadijah, Bilal, Badar and Uhud...).
The rest (the grave, the Day of Judgement, family rulings) is left alone: it is not this brand's to explain.

Pure functions over one fetched page, no key. The index is kept for six hours."""

from __future__ import annotations

import html
import re
import time
from datetime import date as _date
from typing import Any

import requests

from .log import get_logger

log = get_logger("semasa.irsyad")

HOST = "https://muftiwp.gov.my"
INDEX = HOST + "/ms/artikel/irsyad-al-hadith"
SOURCE = "Pejabat Mufti Wilayah Persekutuan (Irsyad al-Hadith)"
UA = "Mozilla/5.0 (compatible; semasa-worker/1.0)"
ENTRY = re.compile(r'href="(/ms/artikel/irsyad-al-hadith/\d+-[^"]+)"[^>]*>(.*?)</a>', re.S)
PREFIX = re.compile(r"^\s*irsyad\s+al-?hadith\s+siri\s+ke\s*-?\s*(\d+)\s*[:\-]?\s*", re.I)
SIRAH = re.compile(
    r"\b(?:sirah|kelahiran\s+nabi|hijrah|perang\s+(?:badar|uhud|khandaq|hunain)|khadijah|halimah|abu\s+talib|mikraj|"
    r"fathu\s+makkah|gua\s+hira|wahyu\s+pertama|bilal|abu\s+bakar|umar\s+al-khattab|nabi\s+(?:saw\s+)?merawat)\b", re.I)
HADITH_TOPIC = re.compile(
    r"\b(?:makan\w*|minum\w*|halal|haram|jual|beli|perniagaan|berniaga|amanah|jujur|dusta|bersih\w*|kebersihan|ubat\w*|rawat\w*|"
    r"berubat|bekam|madu|garam|kulit|wangi\w*|haruman|celak|inai|rambut|pakaian|susu|daging|sembelih\w*|ikan|kurma|zaitun|"
    r"habbatussauda|penyakit|sakit|kesihatan|sihat|rezeki|harta|upah|timbang\w*|sukat\w*|riba)\b", re.I)
# a grave, the Day of Judgement, a wife's duties and a ruling on prayer are not this brand's to explain, and a title that repeats
# a repugnant claim ("minum air kencing Nabi") is not made a post even though the Mufti's answer is that the hadith is false
OFF_BRAND = re.compile(
    r"\b(?:kubur|kiamat|neraka|syurga|mazi|kencing|najis|jenazah|zina|nikah|isteri|suami|lelaki|wanita|larangan|hukum|solat|"
    r"saidina\s+ali|ahlul\s+bait|syiah|khilaf|membenci|wuduk|wudhuk|batal\w*)\b", re.I)
MAX_TRIES = 3
KEEP_SECONDS, RETRY_SECONDS = 6 * 3600, 600
_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def parse(page: str) -> list[dict[str, Any]]:
    """Every entry of the index page: {url, siri, title}, newest first, once each, the series prefix taken off the title."""
    seen: dict[str, dict[str, Any]] = {}
    for path, raw in ENTRY.findall(page):
        title = re.sub(r"<[^>]+>", "", html.unescape(raw))
        title = " ".join(title.split())
        m = PREFIX.match(title)
        siri = int(m.group(1)) if m else None
        title = PREFIX.sub("", title).strip(" :-")
        if not title or path in seen:
            continue
        seen[path] = {"url": HOST + path, "siri": siri or _siri_of(path), "title": title}
    return list(seen.values())


def _siri_of(path: str) -> int | None:
    m = re.search(r"siri-ke-(\d+)", path)
    return int(m.group(1)) if m else None


def entries(get: Any = None) -> list[dict[str, Any]]:
    """The index, kept six hours (a failed read ten minutes). Never raises: no answer is no hadith post today."""
    hit = _CACHE.get(INDEX)
    if hit and hit[0] > time.time() and get is None:
        return hit[1]
    found: list[dict[str, Any]] = []
    try:
        res = (get or requests.get)(INDEX, headers={"User-Agent": UA}, timeout=30)
        if getattr(res, "status_code", 200) == 200:
            found = parse(res.text)
    except Exception as exc:  # noqa: BLE001
        log.info("irsyad index not read: %s", str(exc)[:100])
    if get is None:
        _CACHE[INDEX] = (time.time() + (KEEP_SECONDS if found else RETRY_SECONDS), found)
    return found


_KEEP = {"saw": "SAW", "swt": "SWT", "ra": "RA", "as": "AS", "nabi": "Nabi", "allah": "Allah", "saidatina": "Saidatina",
         "saidina": "Saidina", "khadijah": "Khadijah", "bilal": "Bilal", "umar": "Umar", "abu": "Abu", "bakar": "Bakar",
         "al-khattab": "al-Khattab", "badar": "Badar", "uhud": "Uhud", "halimah": "Halimah", "jumaat": "Jumaat", "quran": "Quran",
         "al-quran": "al-Quran", "habbatussauda": "Habbatussauda", "‘aisyah": "‘Aisyah", "'aisyah": "'Aisyah"}


def tidy(title: str) -> str:
    """An all-capitals title in sentence case, with the honorifics (SAW, SWT, RA) and the names kept right; mixed case is left."""
    letters = [c for c in title if c.isalpha() and c.isascii()]
    if not letters or sum(c.isupper() for c in letters) < 0.7 * len(letters):
        return title
    words = [_KEEP.get(w.lower().strip(",.?!:;"), w.lower()) if not re.search(r"[^\x00-\u024f\u2018\u2019]", w) else w
             for w in title.split()]
    out = " ".join(words)
    return out[:1].upper() + out[1:]


def kind_of(title: str) -> str | None:
    """sirah, hadith or None for an entry's title."""
    if OFF_BRAND.search(title) and not SIRAH.search(title):
        return None
    if SIRAH.search(title):
        return "sirah"
    return "hadith" if HADITH_TOPIC.search(title) else None


def item_for(kind: str, day: str, found: list[dict[str, Any]], skip: set[str] | None = None) -> dict[str, Any] | None:
    """The candidate of one kind for a date: the eligible entries taken in turn by date, a refused page (`skip`) passed over, at
    most MAX_TRIES tried. Shaped like a feed item; the writer reads the entry's own page."""
    skip = skip or set()
    pool = [e for e in found if kind_of(e["title"]) == kind and e["url"] not in skip]
    if not pool:
        return None
    n = _date.fromisoformat(day[:10]).toordinal()
    e = pool[n % len(pool)]
    series = f" (Irsyad al-Hadith siri ke-{e['siri']})" if e.get("siri") else " (Irsyad al-Hadith)"
    title = tidy(e["title"])
    return {"id": f"irsyad:{e['siri'] or e['url']}", "section": kind, "source": SOURCE, "kind": kind, "title": title,
            "url": e["url"], "summary": f"{title}{series}. Sumber: {SOURCE}.", "why": None, "domain": None,
            "raw": {"irsyad": e["siri"]}, "published_at": None, "created_at": None, "open": True, "extra": kind}
