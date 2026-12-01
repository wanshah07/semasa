"""Is this caption too technical for a shopkeeper? (Wan, 1 Dec 2026: "jangan bagi post terlampau teknikal dan tak faham untuk
orang baca untuk ws regulab", then "buat 1 hari 1 ilmu berfaedah tapi jangan terlampau teknikal atau tak menarik")

Four measures over the body of a ws.regulab caption, none of them a judgement of the facts: how long its sentences run, how long
its longest numbered point is, how many acronyms a shopkeeper may not know, and how many clause or entry references sit in the
body. The citation, the definition line, the hashtags and the hook's own opening line are not counted: a reference belongs in the
citation and the definition line, and a term explained there has been explained. Over a limit the writer is asked once to say it
again plainly (ideas.py); what it gives back stands only if it is measurably plainer. Pure functions, no network."""

from __future__ import annotations

import re
from typing import Any

MAX_SENTENCE = 20          # words, on average
MAX_POINT = 40             # words, in the longest numbered point
MAX_ACRONYMS = 3           # distinct, outside the list a shopkeeper in these trades knows
MAX_REFS = 2               # clause, entry, annex or section numbers in the body
KNOWN = frozenset({"NPRA", "KKM", "JAKIM", "BKKM", "FSQD", "KPDN", "HALAL", "SAW", "SWT", "RA", "AS", "UK", "EU", "AI", "SME",
                   "SSM", "MS", "GMP", "ASEAN", "RM", "COVID", "FDA", "ID", "PDF", "QR", "SPHM"})
ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,}\b")
REF = re.compile(r"\b(?:klausa|perenggan|peraturan|seksyen|subseksyen|jadual|annex|lampiran|perkara|artikel|article|entri|entry)"
                 r"\s*\d+", re.I)
SKIP = re.compile(r"^\s*(?:definisi|definition|sumber|source|rujukan)\s*:|^\s*#", re.I)
POINT = re.compile(r"^\s*\d+[.)]\s+")


def body(caption: Any) -> str:
    """The caption without its first line (the hook), its definition and source lines and its hashtags."""
    lines = [ln for ln in str(caption or "").splitlines()[1:] if ln.strip() and not SKIP.match(ln)]
    return "\n".join(lines)


def measure(caption: Any) -> dict[str, Any]:
    text = body(caption)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.split()) >= 2]
    avg = sum(len(s.split()) for s in sentences) / len(sentences) if sentences else 0.0
    points = [len(POINT.sub("", ln).split()) for ln in text.splitlines() if POINT.match(ln)]
    acronyms = sorted({m.group(0) for m in ACRONYM.finditer(text)} - KNOWN)
    refs = REF.findall(text)
    return {"avg_sentence": round(avg, 1), "longest_point": max(points, default=0), "acronyms": acronyms, "refs": len(refs)}


def too_technical(m: dict[str, Any]) -> bool:
    return (m["avg_sentence"] > MAX_SENTENCE or m["longest_point"] > MAX_POINT or len(m["acronyms"]) > MAX_ACRONYMS
            or m["refs"] > MAX_REFS)


def score(m: dict[str, Any]) -> float:
    """How far over the limits a caption is (0 = within every one): so a rewrite can be compared with what it replaces."""
    return (max(0.0, m["avg_sentence"] - MAX_SENTENCE) + max(0, m["longest_point"] - MAX_POINT) / 2
            + 3 * max(0, len(m["acronyms"]) - MAX_ACRONYMS) + 3 * max(0, m["refs"] - MAX_REFS))


def ask_plainer(m: dict[str, Any]) -> str:
    why = []
    if m["avg_sentence"] > MAX_SENTENCE:
        why.append(f"sentences run {m['avg_sentence']} words on average (at most {MAX_SENTENCE})")
    if m["longest_point"] > MAX_POINT:
        why.append(f"one numbered point is {m['longest_point']} words (at most {MAX_POINT})")
    if len(m["acronyms"]) > MAX_ACRONYMS:
        why.append("it stacks acronyms a shopkeeper does not know (" + ", ".join(m["acronyms"][:6]) + ")")
    if m["refs"] > MAX_REFS:
        why.append(f"it names {m['refs']} clause or entry numbers in the body")
    return ("\n\nYOUR LAST CAPTION IS TOO TECHNICAL FOR A SHOPKEEPER (" + "; ".join(why) + "). Write the whole answer again "
            "in the same JSON and on the same hook shape, in everyday words: keep only the 3 or 4 facts a shopkeeper needs, "
            f"each ONE short sentence of at most {MAX_SENTENCE} words; say what a rule MEANS for the shop, not what it is "
            "called; "
            "put clause numbers, form names and acronyms in the citation and the definition line only; and add ONE picture from "
            "everyday life (a comparison or a tiny example) where the fact is abstract. Add no fact the SOURCE does not give.")
