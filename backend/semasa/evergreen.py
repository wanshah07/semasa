"""Evergreen posts from the FAQ bank: how to apply, which documents are needed, and a trivia fact (Wan, 1 Dec 2026: "buang isu
semasa, tambah trivia, sejarah, cara nak apply/mohon, dokumen apa yang perlu").

None of these rests on today's news, so they never go stale and a quiet regulator week no longer leaves a slot empty. The facts
come from Wan's own FAQ bank (semasa_faqs: a READY answer that was given, not an AI guess, not flagged for a check), classified by
the question it answers:

  apply   how to apply or register ("Bagaimana memohon...", "Apakah prosedur...", "Cara daftar...");
  docs    what has to be submitted ("Dokumen apa yang diperlukan...", "Apakah syarat...", "Borang...");
  trivia  one short, checkable fact ("Berapa lama...", "Apakah maksud...", "Siapa..."), the answer short enough to stand alone.

Nothing is added to an answer. Most of the bank names no instrument (816 of 871 answers come from "FAQ · Halal Executive"), so an
item that names none is marked `instrument_missing` and the writer is told to cite nothing it was not given: a post that needs a
reference then names only the body the answer names (never a `[SAHKAN: ...]` marker: Semasa has none, and one that reaches a
post is a hard flag, compliance.SAHKAN). Pure functions, no network."""

from __future__ import annotations

import re
from datetime import date as _date
from typing import Any

KINDS = ("apply", "docs", "trivia")
NAMES = {"apply": ("Cara mohon", "How to apply"), "docs": ("Dokumen diperlukan", "Documents needed"),
         "trivia": ("Trivia", "Trivia")}

DOCS = re.compile(r"\b(?:dokumen|borang|syarat|diperlukan|perlu\s+(?:dikemukakan|dikemukakan|disediakan|dihantar)|lampiran|"
                  r"senarai\s+semak|checklist|required\s+documents?|documents?\s+(?:needed|required))\b", re.I)
APPLY = re.compile(r"\b(?:mohon|memohon|permohonan|daftar|mendaftar|pendaftaran|notifikasi|prosedur|proses|cara|langkah|"
                   r"bagaimana\s+(?:untuk|nak|hendak|cara)|how\s+to|apply|register)\b", re.I)
TRIVIA = re.compile(r"\b(?:berapa|bila|siapa|apakah\s+maksud|apa\s+maksud|apakah\s+perbezaan|kenapa|mengapa|tahukah|"
                    r"apakah\s+(?:logo|nombor|kod|tempoh|had))\b", re.I)
TRIVIA_MAX = 320                  # a trivia answer is short enough to stand alone
ANSWER_MIN = 60                   # shorter than this says too little to write a post from


def kind_of(question: Any, answer: Any) -> str | None:
    """apply, docs or trivia for one FAQ row, else None. The documents test wins over the apply test: a question about what to
    submit is a documents post even when it also says "memohon"."""
    q, a = str(question or "").strip(), str(answer or "").strip()
    if len(a) < ANSWER_MIN or not re.search(r"[^\W\d_]{3}", q):
        return None
    if DOCS.search(q):
        return "docs"
    if APPLY.search(q):
        return "apply"
    if TRIVIA.search(q) and len(a) <= TRIVIA_MAX:
        return "trivia"
    return None


def kind_for(day: str) -> tuple[str, ...]:
    """The kinds to try for a date, the day's own first: the three take turns by date, so each comes round every third day."""
    n = _date.fromisoformat(day[:10]).toordinal() % len(KINDS)
    return tuple(KINDS[(n + i) % len(KINDS)] for i in range(len(KINDS)))


def item_from(row: dict[str, Any], kind: str, domain: str | None) -> dict[str, Any]:
    """A FAQ row as a feed-shaped item that passes the ws.regulab-only list and the rota (open: it is evergreen on purpose)."""
    question = str(row.get("question_bm") or row.get("question_en") or row.get("raw_question") or "").strip()
    answer = str(row.get("answer_bm") or row.get("answer_en") or "").strip()
    instrument = str(row.get("instrument") or "").strip()
    return {"id": f"faq:{row['id']}", "section": "faq", "source": "FAQ", "kind": "faq", "title": question,
            "url": f"faq://{row['id']}",
            "summary": answer + (f"\n\nSumber: {instrument}" if len(instrument) >= 4 else ""),
            "why": None, "domain": domain, "raw": {"faq_id": str(row["id"])}, "published_at": None,
            "created_at": row.get("created_at"), "open": True, "evergreen": kind, "instrument_missing": len(instrument) < 4}


def choose(rows: list[dict[str, Any]], day: str, domains: dict[str, str], spent_ids: set[str] | None = None,
           spent_titles: set[str] | None = None, kinds: tuple[str, ...] = KINDS) -> dict[str, Any] | None:
    """The FAQ item for a date: the first of `kinds` in the date's order that has an unused row, newest row first. A row with an
    instrument is preferred inside a kind. None when the bank holds nothing fit."""
    spent_ids, spent_titles = spent_ids or set(), spent_titles or set()
    ready = []
    for r in rows:
        q = str(r.get("question_bm") or r.get("question_en") or r.get("raw_question") or "").strip()
        a = str(r.get("answer_bm") or r.get("answer_en") or "").strip()
        if str(r.get("id")) in spent_ids or q.lower() in spent_titles or r.get("answer_source") == "ai":
            continue
        k = kind_of(q, a)
        if k:
            ready.append((k, r))
    for kind in (k for k in kind_for(day) if k in kinds):
        mine = [r for k, r in ready if k == kind]
        mine.sort(key=lambda r: len(str(r.get("instrument") or "").strip()) < 4)       # stable: newest first inside a group
        if mine:
            row = mine[0]
            return item_from(row, kind, domains.get(str(row.get("category") or "")))
    return None
