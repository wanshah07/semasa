"""Who a post made from Wan's own FAQ is credited to.

The FAQ bank is ws.regulab's own work: practitioners' questions with practitioners' answers. Most answers name no instrument, and
the writer was told to put "the regulator the ANSWER names" in the citation, so 18 approved posts said "NPRA, Soalan lazim (FAQ)"
or "Menurut NPRA dalam soalan lazimnya" for words NPRA never published (found 25 Dec 2026). A regulator is credited only for what
it wrote. So: an own FAQ answer that names no instrument is credited to ws.regulab, in the citation, the caption and the artwork,
and an instrument the writer names (a manual, a guideline, a regulation with its number) stays."""
from __future__ import annotations

import re
from typing import Any

BODY = (r"(?:Kementerian Kesihatan Malaysia(?: \(KKM\))?|KKM|NPRA|BPFK|JAKIM(?:/JAIN)?|JAINJ(?: \(Johor\))?|JAINS|JAIN|MAIN|BKKM|"
        r"FSQD|MDA|BPOM|HSA)")
OWN = "Soalan lazim (FAQ) ws.regulab"
LOW = "soalan lazim (FAQ) ws.regulab"        # the same inside a sentence
_FAQ = r"(?:\(?soalan lazim(?:nya)?(?:,? ?\(?FAQ\)?\)?|\))?|\bFAQ\b)"
_ANY_FAQ = re.compile(_FAQ, re.I)
_INSTRUMENT = re.compile(r"\d|manual|guideline|garis panduan|akta|peraturan|perintah|pekeliling|direktif|act\b|regulation|"
                         r"standard|annex|penjelasan|kenyataan", re.I)

# the ways a caption hands ws.regulab's own answer to a regulator, each with the words that say whose it is
_BM = [
    (re.compile(rf"\b(?:rujukan rasmi )?{BODY},? (?:di )?(?:dalam )?(?:jawapan )?{_FAQ}(?: rasmi(?: dia)?)?"
                r"(?! ws\.regulab)", re.I), LOW),
    (re.compile(rf"{_FAQ}(?: rasmi)?(?: halal)?,? {BODY}(?: sendiri)?", re.I), LOW),
]
_EN = [
    (re.compile(rf"\b(?:the )?{BODY}(?:['’]s)?,? (?:own |official )?(?:frequently asked questions|{_FAQ})(?! ws\.regulab)", re.I),
     "the ws.regulab FAQ"),
]


def is_own(idea: dict[str, Any]) -> bool:
    """True for an idea made from the FAQ bank whose answer names no instrument."""
    from .ideas import FAQ_SOURCE
    if idea.get("source_name") != FAQ_SOURCE or idea.get("source_url"):
        return False
    return (idea.get("brief") or {}).get("instrument_missing") is not False \
        and not re.search(r"(?m)^\s*Sumber:", str(idea.get("source_summary") or ""))


def own_name(stream: str) -> str:
    """The credit in this stream's voice: LinkedIn carries no ws.regulab name (rule 7)."""
    return "Soalan lazim (FAQ)" if stream == "linkedin" else OWN


def citation(text: Any, stream: str = "regulab") -> str:
    """The citation with every part that credits a regulator for the FAQ, or names a regulator alone, turned into our own."""
    keep: list[str] = []
    for part in (p.strip(" .") for p in str(text or "").split(";")):
        if part and not _ANY_FAQ.search(part) and _INSTRUMENT.search(part):
            keep.append(part)
    return "; ".join(keep) or own_name(stream)


def words(text: Any, lang: str = "bm", stream: str = "regulab") -> Any:
    """A caption, a hook or a slide line with the same credit. Nothing else in it changes."""
    if not isinstance(text, str) or not text:
        return text
    for rx, put in (_EN if lang == "en" else _BM):
        if stream == "linkedin":
            put = "an industry FAQ" if lang == "en" else "soalan lazim (FAQ)"

        def swap(m: re.Match[str], put: str = put) -> str:
            opens = re.search(r"(?:^|[.!?:]\s*|\n\s*)$", m.string[:m.start()])         # the first word of a sentence or a line
            return put[0].upper() + put[1:] if opens else put
        text = rx.sub(swap, text)
    return text


def everywhere(value: Any, lang: str = "bm", stream: str = "regulab") -> Any:
    """`words` on every string of a slide list, a poster or a comic script."""
    if isinstance(value, dict):
        return {k: everywhere(v, lang, stream) for k, v in value.items()}
    if isinstance(value, list):
        return [everywhere(v, lang, stream) for v in value]
    return words(value, lang, stream)


def captions(text: dict[str, Any], stream: str = "regulab") -> dict[str, Any]:
    return {lg: everywhere(inner, "en" if lg == "en" else "bm", stream) for lg, inner in (text or {}).items()}
