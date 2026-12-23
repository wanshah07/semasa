"""Technical terms in English (Wan, 23 Dec 2026: "the word/term in content (carousel/single card poster) make sure use english -
ujian tampal > patch test"; before it, 17 Dec 2026: "for term macam kitosan ... original term chitosan").

The writer is told the rule (compliance.ORIGINAL_TERMS) and still slips, so the words of a ws.regulab post are put right here as
they are written, from one list (rules/terms_en.json). Only the term changes: the sentence round it stays Malay. Left alone: a
quoted title ("..."), a hashtag, a web address and the source line, which name something as it is printed elsewhere.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().parents[2] / "rules" / "terms_en.json"
_KEEP = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|https?://\S+|#\w+|(?im:^\s*(?:sumber|source)\s*:.*$)")


@lru_cache(maxsize=1)
def table() -> dict[str, str]:
    return json.loads(PATH.read_text(encoding="utf-8"))["terms"]


@lru_cache(maxsize=1)
def _rx() -> re.Pattern[str]:
    forms = sorted(table(), key=len, reverse=True)
    body = "|".join(re.escape(f).replace(r"\ ", r"\s+") for f in forms)
    return re.compile(rf"(?:(?<![\w-])|(?<=[α-ω]-))(?:{body})(?![\w])", re.I)


def _case(found: str, english: str) -> str:
    """Capitals follow the word replaced: "Radikal bebas" starts a sentence, "RADIKAL BEBAS" is a heading."""
    if found.isupper() and len(found) > 3:
        return english.upper()
    return english[0].upper() + english[1:] if found[0].isupper() else english


def english(text: Any) -> str:
    """The text with every listed term in English. The same term twice in a row ("patch test (ujian tampal)") is said once."""
    raw = str(text or "")

    def swap(part: str) -> str:
        out = _rx().sub(lambda m: _case(m.group(0), table()[" ".join(m.group(0).lower().split())]), part)
        return re.sub(r"\b([A-Za-z][\w -]{2,40}?)\s*\(\s*\1\s*\)", r"\1", out, flags=re.I)
    out, pos = [], 0
    for m in _KEEP.finditer(raw):
        out += [swap(raw[pos:m.start()]), m.group(0)]
        pos = m.end()
    return "".join([*out, swap(raw[pos:])])


def slides(items: Any) -> list[dict[str, Any]]:
    """A carousel's, card's or poster's words in the same way; its style keys are not words."""
    from .compliance import SLIDE_WORDS
    out = []
    for s in items or []:
        if not isinstance(s, dict):
            continue
        out.append({**s, **{k: english(s[k]) for k in ("title", *SLIDE_WORDS) if s.get(k)},
                    **({"points": [english(p) for p in s["points"]]} if isinstance(s.get("points"), list) else {})})
    return out


def art(kept: Any) -> dict[str, Any]:
    """The kept pictures of a carousel (illustrated.py) with the caption under each in English."""
    return {k: {**v, "label": english(v["label"])} if isinstance(v, dict) and v.get("label") else v
            for k, v in (kept if isinstance(kept, dict) else {}).items()}


def labels(kept: Any) -> str:
    return "\n".join(str(v.get("label") or "") for v in (kept if isinstance(kept, dict) else {}).values() if isinstance(v, dict))


def captions(text: Any, lang: str = "bm") -> dict[str, Any]:
    """The Malay captions; an English caption is already English."""
    if not isinstance(text, dict) or not isinstance(text.get(lang), dict) or lang != "bm":
        return text if isinstance(text, dict) else {}
    return {**text, lang: {k: english(v) if isinstance(v, str) else v for k, v in text[lang].items()}}


def left(text: Any) -> list[str]:
    """The Malay terms still in a text (outside quotes, tags and the source line)."""
    bare = _KEEP.sub(" ", str(text or ""))
    return list(dict.fromkeys(" ".join(m.group(0).lower().split()) for m in _rx().finditer(bare)))
