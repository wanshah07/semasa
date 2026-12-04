"""NPRA's Drug Registration Guidance Document (DRGD) as a bank of post sources (Wan, 4 Dec 2026: "make sure content DRGD start to
have"; he supplied the Third Edition, 12th Revision, July 2026).

Nothing is retyped. Each topic is a stretch of the document's own text, cut between two of its own headings and kept line for line
with a "[hlm N]" marker where each page begins, so the writer can say which clause and which page a fact is on and a reader can
check it. A row is a `semasa_watch` row in the `folder` section (the same bank as Wan's OneDrive angles: autofill draws it, no
age limit, used once), with the address `drgd://third-12th-2026#<topic>` and `raw.drgd` set, which tells the writer to build the
carousel with a FLOW CHART slide and a NUMBERED slide (ideas.DRGD_SLIDES).

`python -m semasa.drgd <pdf> [--sql out.sql]` reads the PDF and prints what it found (page, clauses, characters) or writes the
idempotent SQL (`supabase/101_drgd_bank.sql`). A new revision of the DRGD is one more run. Pure functions below, no network.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

EDITION = "Drug Registration Guidance Document (DRGD) Third Edition, 12th Revision July 2026"
SOURCE_NAME = "NPRA · DRGD"
URL = "drgd://third-12th-2026#{id}"
FIRST_BODY_PAGE = 19         # the table of contents (pages 7 to 10) names every heading too: the body starts at Section A
LAST_BODY_PAGE = 82          # the appendices that follow have their own numbering and are not mined here
MAX_CHARS = 3700             # what an idea can carry (autofill keeps 4,000 characters of a source)
MIN_CHARS = 600              # a stretch shorter than this is a pointer to an appendix, not a post (6.3.1 Priority Review was 238)

HEADER = (re.compile(r"^\s*Drug Registration Guidance Document \(DRGD\)"), re.compile(r"^\s*Bahagian Regulatori Farmasi Negara"),
          re.compile(r"^\s*Page \d+ of \d+\s*$"))
PAGE_NO = re.compile(r"Page (\d+) of (\d+)")


# (id, the angle as a question in Malaysian Malay, why it matters, first heading, the heading that ends it)
TOPICS: list[tuple[str, str, str, str, str]] = [
    ("prh", "Siapa yang boleh memohon pendaftaran produk ubat di NPRA?",
     "Syarikat yang tersilap jenis atau nama tak akan sampai ke langkah pertama.",
     r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities"),
    ("tanggungjawab", "Apa tanggungjawab pemegang pendaftaran produk (PRH) selepas memohon?",
     "Tarikh akhir bayaran, jawapan kepada NPRA dan perubahan maklumat ada tempoh yang tegas.",
     r"^5\.2\s+Responsibilities", r"^5\.3\s+How to Apply"),
    ("quest", "Bagaimana memohon pendaftaran produk ubat dan bagaimana bayar yurannya?",
     "Permohonan hanya diterima melalui sistem QUEST dengan token digital.",
     r"^5\.3\s+How to Apply", r"^SECTION B"),
    ("saringan", "Apa jadi selepas permohonan dihantar: saringan, bayaran dan dokumen salinan keras?",
     "Permohonan yang tak lengkap ditolak, dan bayaran yang lewat memadam borang.",
     r"^8\.\s+SUBMISSION OF APPLICATION", r"^10\.\s+EVALUATION OF APPLICATION"),
    ("penilaian", "Berapa lama NPRA menilai permohonan, ikut jenis produk?",
     "Jangkaan tempoh penilaian menentukan bila produk boleh dipasarkan.",
     r"^10\.\s+EVALUATION OF APPLICATION", r"^11\.\s+REGULATORY OUTCOME"),
    ("keputusan", "Apa keputusan yang boleh dibuat NPRA dan bila boleh memohon semula?",
     "Permohonan yang ditolak atas sebab keselamatan atau keberkesanan ada tempoh menunggu.",
     r"^11\.\s+REGULATORY OUTCOME", r"^11\.3\s+Certificate of Registration"),
    ("sijil", "Apa yang ada pada sijil pendaftaran dan bagaimana membuat rayuan?",
     "Pendaftaran dan rayuan ada syarat dan tempoh sendiri.",
     r"^11\.3\s+Certificate of Registration", r"^SECTION C"),
    ("nama", "Apa syarat nama produk ubat yang didaftarkan?",
     "Nama yang salah atau mengelirukan boleh menyebabkan permohonan ditolak.",
     r"^7\.3\s+Product Name", r"^7\.4\s+Ingredients"),
    ("pengesahan", "Apa yang diminta untuk pengesahan keaslian produk (hologram dan penandaan)?",
     "Penandaan keaslian ialah syarat pendaftaran bagi produk tertentu.",
     r"^7\.12\s+Product Authentication", r"^7\.13\s+Language"),
    ("logohalal", "Bolehkah logo halal diletak pada label produk ubat berdaftar?",
     "Logo halal pada produk ubat ada syarat khusus.",
     r"^7\.14\s+Halal Logo", r"^7\.15\s+Directives"),
    ("pengecualian", "Produk apa yang dikecualikan daripada pendaftaran dengan NPRA?",
     "Ada pengecualian, tetapi ia mesti dimohon dan dikawal.",
     r"^4\.\s+EXEMPTIONS", r"^5\.\s+APPLICATION PROCEDURES"),
    ("tarik", "Bagaimana pendaftaran produk ubat ditarik balik?",
     "Penarikan balik ada kaedah dan akibat.",
     r"^19\.\s+WITHDRAWAL", r"^20\.\s+AMENDMENTS TO PARTICULARS"),
    ("farmakovigilans", "Apa yang pemegang pendaftaran mesti lapor selepas produk di pasaran (farmakovigilans)?",
     "Laporan kesan advers ialah tanggungjawab selepas pendaftaran.",
     r"^21\.1\s+Pharmacovigilance", r"^21\.2\s+Product Quality Monitoring"),
]


def clean_lines(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """(printed page, line) for the body pages, with the running header and footer taken off and blank lines dropped. The page
    number is the one the document prints ("Page 21 of 82"); a page that prints none keeps its place in the file."""
    out: list[tuple[int, str]] = []
    for index, text in pages:
        if not FIRST_BODY_PAGE <= index <= LAST_BODY_PAGE:
            continue
        shown = PAGE_NO.search(text)
        page = int(shown.group(1)) if shown else index
        for raw in text.splitlines():
            line = re.sub(r"[ \t]+", " ", raw).strip()
            if line and not any(h.match(line) for h in HEADER):
                out.append((page, line))
    return out


def find(lines: list[tuple[int, str]], pattern: str, after: int = 0) -> int | None:
    rx = re.compile(pattern, re.I)
    for i in range(after, len(lines)):
        if rx.match(lines[i][1]):
            return i
    return None


def clause_of(first_line: str) -> str:
    """"5.1" from "5.1 Who Shall Apply...", "10" from "10. EVALUATION...", "" when the heading has no number."""
    m = re.match(r"^(\d+(?:\.\d+)*)", first_line)
    return m.group(1) if m else ""


def excerpt(lines: list[tuple[int, str]], start: str, end: str, limit: int = MAX_CHARS) -> dict[str, Any] | None:
    """One topic: the document's own lines from `start` up to (not including) `end`, a "[hlm N]" marker where each page begins,
    cut at a line when it runs past `limit`. None when either heading is not in the text (a revision that renumbers is found
    here, not published as a wrong page)."""
    a = find(lines, start)
    if a is None:
        return None
    b = find(lines, end, a + 1)
    if b is None:
        return None
    out: list[str] = []
    size, page, truncated, last = 0, None, False, lines[a][0]
    for p, line in lines[a:b]:
        marker = f"[hlm {p}]" if p != page else ""
        if size + len(line) + len(marker) + 2 > limit and out:
            truncated = True
            break
        if marker:
            out.append(marker)
            size += len(marker) + 1
            page = p
        out.append(line)
        size += len(line) + 1
        last = p
    first_page = lines[a][0]
    return {"text": "\n".join(out), "clause": clause_of(lines[a][1]), "first_page": first_page, "last_page": last,
            "truncated": truncated}


def cite(clause: str, first: int, last: int) -> str:
    where = f"hlm {first}" if first == last else f"hlm {first} hingga {last}"
    return f"{EDITION}, Seksyen {clause}, {where}" if clause else f"{EDITION}, {where}"


def rows(pages: list[tuple[int, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    """The feed rows for every topic that was found, and the ids of the topics that were not."""
    lines = clean_lines(pages)
    found: list[dict[str, Any]] = []
    missing: list[str] = []
    for tid, title, why, start, end in TOPICS:
        got = excerpt(lines, start, end)
        if not got or len(got["text"]) < MIN_CHARS:
            missing.append(tid)
            continue
        found.append({"section": "folder", "source": SOURCE_NAME, "kind": "Garis panduan", "country": "MY", "lang": "en",
                      "summary_source": "source", "published_at": None, "title": title, "url": URL.format(id=tid),
                      "summary": got["text"], "why": why, "domain": "farmaseutikal", "relevant": True,
                      "raw": {"drgd": True, "topic": tid, "clause": got["clause"], "pages": [got["first_page"], got["last_page"]],
                              "truncated": got["truncated"], "cite": cite(got["clause"], got["first_page"], got["last_page"])}})
    return found, missing


def _q(value: Any) -> str:
    """A SQL literal in dollar quotes, so the document's own quotes and apostrophes need no escaping."""
    text = str(value)
    tag = "d"
    while f"${tag}$" in text:
        tag += "x"
    return f"${tag}${text}${tag}$"


COLUMNS = ("section", "source", "kind", "country", "lang", "summary_source", "title", "url", "summary", "why", "domain",
           "relevant")


def sql(found: list[dict[str, Any]]) -> str:
    """Idempotent: run it again for a new revision and the rows are updated in place by their address. `dismissed` is never
    touched, so a topic Wan dismissed stays dismissed."""
    head = ("-- Semasa · the DRGD as a bank of post sources (Wan, 4 Dec 2026). Generated by\n"
            "-- `python -m semasa.drgd <pdf> --sql`.\n"
            f"-- The text is {EDITION}, cut between its own headings,\n"
            "-- with [hlm N] page markers. Run once; safe to run again. Adds rows to semasa_watch (section 'folder'); no table,\n"
            "-- policy or function is created or changed.\n\n")
    body = []
    for r in found:
        vals = ", ".join("true" if r[c] is True else ("null" if r[c] is None else _q(r[c])) for c in COLUMNS)
        raw = _q(json.dumps(r["raw"], ensure_ascii=False))
        body.append(f"insert into public.semasa_watch ({', '.join(COLUMNS)}, raw)\nvalues ({vals}, {raw}::jsonb)\n"
                    "on conflict (url) do update set title = excluded.title, summary = excluded.summary, why = excluded.why,\n"
                    "  source = excluded.source, kind = excluded.kind, domain = excluded.domain, raw = excluded.raw;")
    return head + "\n\n".join(body) + "\n"


# ---- the carousel a DRGD post is drawn as: a FLOW CHART slide and a NUMBERED slide (Wan, 4 Dec 2026) ----------------------
# Both are Studio card templates that already exist (web/src/lib/cards/studio.js): e_flow draws the steps as numbered boxes joined
# by arrows ("ERA · Flow"), g_rows draws numbered panels ("Grid · Numbered"). Each takes "Heading | detail" points and draws every
# one, four at most. Rendered in the Grid look (verified 4 Dec 2026, a template named on a slide wins over the look's own rule).
FLOW, NUMBERED = "e_flow", "g_rows"
STRUCTURE = (FLOW, NUMBERED)
MAX_STEPS = 4

_RULES = """

DRGD CAROUSEL (Wan, 4 Dec 2026: "have slide with flow chart, have slide with numbering"). This post comes from NPRA's Drug
Registration Guidance Document. Keep to the slide count above, and TWO middle slides have a fixed form:
- ONE FLOW CHART slide: "template": "e_flow", a "title" of at most 8 words and 3 or 4 "points", each "Step | what happens {ref}",
  in the order the document gives them. It is drawn as numbered boxes joined by arrows. When the SOURCE is not a procedure, draw
  what follows what (a condition, then what it leads to), never a step the document does not give.
- ONE NUMBERED slide: "template": "g_rows", a "title" of at most 8 words and 3 or 4 "points", each "Item | detail {ref}", drawn as
  panels numbered 1, 2, 3. Use it for the requirements, the figures or the time limits the SOURCE gives.
- Never more than 4 points on either of them (so these two slides take the place of the "3 to 4 points" slides above, with the "|"
  between the heading and the detail), and no other slide takes a "template".
- Every other slide states its facts with the clause and the page in its lead or its points. The clause is the section number as
  the document prints it (for example "5.2(b)"), the page is the [hlm N] marker at the top of the page that holds it; give only
  what the SOURCE shows. The "citation" names "NPRA, Drug Registration Guidance Document (DRGD) Third Edition, 12th Revision July
  2026" with the clauses and pages used."""


def slides_rules(stream: str) -> str:
    """The DRGD slide rules for the writer, with the clause and the page in the stream's own language."""
    ref = "(Clause <no>, p. <no>)" if stream == "linkedin" else "(Klausa <no>, hlm <no>)"
    return _RULES.replace("{ref}", ref)


ASK = ("\n\nYOUR LAST ANSWER DID NOT HAVE THE TWO FIXED SLIDES. Missing: {what}. Answer again in the same JSON, with every other "
       "field as before: one middle slide with \"template\": \"e_flow\" (3 or 4 \"Step | what happens\" points, in the "
       "document's order) and one middle slide with \"template\": \"g_rows\" (3 or 4 \"Item | detail\" points).")


def missing(slides: Any) -> list[str]:
    """Which of the two fixed slides a drawn set lacks: "flow chart" and/or "numbered slide". A cover or a closing slide never
    counts (the first and last are not middle slides), nor a slide with no points to draw."""
    rows = [s for s in (slides if isinstance(slides, list) else []) if isinstance(s, dict)]
    middle = rows[1:-1] if len(rows) > 2 else []
    have = {s.get("template") for s in middle if s.get("points")}
    return [name for tpl, name in ((FLOW, "flow chart"), (NUMBERED, "numbered slide")) if tpl not in have]


def assign(slides: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """The last resort when the writer still left one out after being asked: name the form on a middle slide that already has the
    points for it (2 to 4 of them, no verse, no template of its own). Never writes a word. Returns (slides, still missing)."""
    out = [dict(s) for s in slides]
    for tpl, name in ((FLOW, "flow chart"), (NUMBERED, "numbered slide")):
        if name not in missing(out):
            continue
        for i in range(1, len(out) - 1):
            s = out[i]
            if not s.get("template") and not s.get("ayat") and 2 <= len(s.get("points") or []) <= MAX_STEPS:
                out[i] = {**s, "template": tpl}
                break
    return out, missing(out)


def read_pdf(path: str) -> list[tuple[int, str]]:
    from pypdf import PdfReader
    return [(i + 1, pg.extract_text() or "") for i, pg in enumerate(PdfReader(path).pages[:LAST_BODY_PAGE])]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cut the DRGD into post sources")
    ap.add_argument("pdf")
    ap.add_argument("--sql", help="write the idempotent SQL here")
    args = ap.parse_args(argv)
    found, missing = rows(read_pdf(args.pdf))
    for r in found:
        print(f"{r['raw']['topic']:16} {r['raw']['cite'].rsplit(', Seksyen ', 1)[1]:32} {len(r['summary']):5} chars"
              f"{'  (cut)' if r['raw']['truncated'] else ''}")
    if missing:
        print("NOT FOUND:", ", ".join(missing), file=sys.stderr)
    if args.sql:
        Path(args.sql).write_text(sql(found), encoding="utf-8")
        print(f"wrote {args.sql}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
