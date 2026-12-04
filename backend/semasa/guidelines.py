# ruff: noqa: E501
"""Official Malaysian guidelines as banks of post sources (Wan, 4 Dec 2026: "make sure content DRGD start to have", then "cari lagi
guideline mcm drgd untuk kategori lain dekat Malaysia dan buat sama").

Nothing is retyped. Each topic is a stretch of the document's own text, cut between two of its own headings and kept line for line
with a "[hlm N]" marker where each page begins (N is the page the document PRINTS), so the writer can say which clause and which
page a fact is on and a reader can check it. A row is a `semasa_watch` row in the `folder` section (the same bank as Wan's OneDrive
angles: autofill draws it, no age limit, used once) with the address `<scheme>://<document id>#<topic>`; `raw.guideline` makes the
post a Grid-look carousel with a FLOW CHART slide and a NUMBERED slide (SLIDES_RULES, `missing`, `assign`).

A document is either CURATED (the DRGD: each topic names its two headings and carries Wan's angle as a question) or AUTO (its own
numbered headings are found, kept only when they run in order so a numbered list inside a table is never taken for a heading, and
each section down to `cut` levels becomes a topic titled with the document's own words). Only documents whose pages print a
number are mined: a slide deck whose numbers do not match its pages is left out, because a wrong page is worse than none.

`python -m semasa.guidelines --list` names the documents; `--doc <id>=<pdf>` (repeatable) prints what was found and `--sql out.sql`
writes the idempotent SQL. A new revision is one more run: a heading that has moved is reported as NOT FOUND, never published
against a wrong page. Pure functions below, no network.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_CHARS = 3700           # what an idea can carry (autofill keeps 4,000 characters of a source)
MIN_AUTO = 300             # the same for a section of an AUTO document that no neighbour could be joined to
MIN_CHARS = 600            # a stretch shorter than this is a pointer or a heading, not a post (DRGD 6.3.1 was 238)
MAX_DEPTH = 4


@dataclass
class Doc:
    id: str                              # the address: "drgd-3e12r-2026"
    name: str                            # how a post cites it
    short: str                           # in a title: "DRGD"
    source: str                          # the issuer in the feed: "NPRA · DRGD"
    domain: str                          # the rota domain a post is written in
    lang: str
    body: tuple[int, int]                # the PDF pages that are mined (1-based, inclusive)
    page_re: tuple[str, ...]             # applied to a page's text, MULTILINE; group 1 is the printed page number
    drop: tuple[str, ...] = ()           # running headers and footers: whole lines that are removed
    topics: tuple[tuple[str, ...], ...] = ()      # curated: (id, title, why, first heading, last heading[, clause label])
    heading: str = r"^(?P<num>\d+(?:\.\d+)*)(?P<dot>\.?)\s+(?P<title>[^\W\d_].*)$"   # auto: a numbered heading line
    cut: int = 2                         # auto: sections are cut at headings this many numbers deep
    skip: tuple[str, ...] = ()           # auto: clause numbers left out
    anchor: str = ""                     # curated: topics are looked for after the first line matching this (a heading that also names
                                         # a definition earlier in the text)
    bounds: str = ""                     # auto: a line matching this ends the section before it ("SECTION 6: ...", "ANNEX 1")
    scheme: str = "guide"
    cite_word: str = "Seksyen"
    label: str = ""                      # how the page is named in a citation: "hlm 21" (or "Annex I Part 8, hlm 3")

    @property
    def url(self) -> str:
        return f"{self.scheme}://{self.id}#" + "{topic}"


DOCS: dict[str, Doc] = {}


def register(doc: Doc) -> Doc:
    DOCS[doc.id] = doc
    return doc


# ---- the documents --------------------------------------------------------------------------------------------------------------
DRGD_EDITION = "Drug Registration Guidance Document (DRGD) Third Edition, 12th Revision July 2026"
DRGD = register(Doc(
    id="third-12th-2026", name=f"NPRA, {DRGD_EDITION}", short="DRGD", source="NPRA · DRGD", domain="farmaseutikal", lang="en",
    body=(19, 82), page_re=(r"Page (\d+) of \d+",),
    drop=(r"^\s*Drug Registration Guidance Document \(DRGD\)", r"^\s*Bahagian Regulatori Farmasi Negara", r"^\s*Page \d+ of \d+\s*$"),
    scheme="drgd",
    topics=(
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
    )))


def _cosmetic_annex(part: str, title: str, short: str, pages: int, domain: str = "kosmetik", bounds: str = "") -> Doc:
    """One part of Annex I of NPRA's Guidelines for Control of Cosmetic Products in Malaysia (Second Edition, August 2022). Each
    part is its own document with its own page numbers: the page is "Annex I, Part N – August 2022 \\n <page>"."""
    return register(Doc(
        id=f"cos-annex-i-part-{part}", name=f"NPRA, Guidelines for Control of Cosmetic Products in Malaysia, Second Edition, Annex I, "
        f"Part {part}: {title} (August 2022)", short=f"Kosmetik Annex I Part {part}", source=f"NPRA · Kosmetik Annex I Part {part}",
        domain=domain, lang="en", body=(1, pages), page_re=(rf"Annex I,\s*Part {part}\s*[–-]\s*August 2022\s*\n\s*(\d+)",),
        drop=(r"^\s*Guidelines for Control of Cosmetic Products in Malaysia", rf"^\s*Annex I,\s*Part {part}\s*[–-]\s*August 2022\s*$",
              r"^\s*\d{1,3}\s*$", rf"^\s*Annex I,\s*Part {part}\s*$"),
        cut=1, cite_word="Seksyen",
        # the parts print their top-level headings in capitals; a numbered step of a list or a line of a diagram ("3. Is the
        # product intended ...") is not one, and without this it was taken for a section
        heading=r"^(?P<num>\d+)(?P<dot>\.)\s+(?P<title>[A-Z][A-Z0-9 /&,()'’:-]{3,})$",
        bounds=bounds))


register(Doc(
    id="cosmetic-2nd-2022", name="NPRA, Guidelines for Control of Cosmetic Products in Malaysia, Second Edition (1 August 2022)",
    short="Garis Panduan Kosmetik NPRA", source="NPRA · Garis Panduan Kosmetik", domain="kosmetik", lang="en",
    body=(13, 28), page_re=(r"National Pharmaceutical Regulatory Agency \(NPRA\)\s*\n\s*(\d+)\s*\n",),
    drop=(r"^\s*Guidelines for Control of Cosmetic Products in Malaysia", r"^\s*National Pharmaceutical Regulatory Agency",
          r"^\s*\d{1,3}\s*$"),
    cut=2, bounds=r"^SECTION \d+\s*:"))
register(Doc(
    id="mda-gd-0070-2e-2025", name="MDA, MDA/GD/0070 Guide for Medical Device Establishment: Conformity Assessment by Way of "
    "Verification and Submission of Medical Device Registration in MeDC@St, Second Edition (October 2025)",
    short="MDA GD/0070 pendaftaran peranti perubatan", source="MDA · GD/0070 Pendaftaran Peranti Perubatan", domain="farmaseutikal", lang="en",
    body=(4, 33), page_re=(r"MDA/GD/0070\s*\n\s*(\d+)\s*\n",), drop=(r"^\s*MDA/GD/0070\s*$", r"^\s*\d{1,3}\s*$"), cut=2))
def _mhms(tid: str, label: str, name: str, start: str, end: str) -> tuple[str, ...]:
    return (tid, f"MHMS 2020, {label}: {name}", "", start, end, label)


register(Doc(
    id="mhms-2020", name="JAKIM, Sistem Pengurusan Halal Malaysia (Malaysian Halal Management System, MHMS) 2020",
    short="MHMS 2020", source="JAKIM · MHMS 2020", domain="halal_my", lang="ms", body=(5, 53),
    page_re=(r"Sistem Pengurusan Halal Malaysia 2020\s*\n\s*(\d+)\s*\n",),
    drop=(r"^\s*Sistem Pengurusan Halal Malaysia 2020", r"^\s*\d{1,3}\s*$"), anchor=r"^5\.\s+KEPERLUAN UMUM SISTEM JAMINAN HALAL",
    topics=(
        _mhms("has-manual", "5(1)", "Manual HAS", r"^\(1\)\s+Manual HAS", r"^\(2\)\s+Polisi Halal"),
        _mhms("has-polisi", "5(2)", "Polisi Halal", r"^\(2\)\s+Polisi Halal", r"^\(3\)\s+Eksekutif Halal"),
        _mhms("has-eksekutif", "5(3)", "Eksekutif Halal", r"^\(3\)\s+Eksekutif Halal", r"^\(4\)\s+Jawatankuasa Halal Dalaman"),
        _mhms("has-jkhd", "5(4)", "Jawatankuasa Halal Dalaman (JKHD)", r"^\(4\)\s+Jawatankuasa Halal Dalaman",
              r"^\(5\)\s+Audit Halal Dalaman"),
        _mhms("has-audit", "5(5)", "Audit Halal Dalaman", r"^\(5\)\s+Audit Halal Dalaman", r"^\(6\)\s+Kawalan Risiko Halal"),
        _mhms("has-risiko", "5(6)", "Kawalan Risiko Halal", r"^\(6\)\s+Kawalan Risiko Halal", r"^\(7\)\s+Kawalan Bahan Mentah"),
        _mhms("has-bahan", "5(7)", "Kawalan Bahan Mentah", r"^\(7\)\s+Kawalan Bahan Mentah", r"^\(8\)\s+Latihan Halal"),
        _mhms("has-latihan", "5(8)", "Latihan Halal", r"^\(8\)\s+Latihan Halal", r"^\(9\)\s+Kebolehkesanan"),
        _mhms("has-kesan", "5(9)", "Kebolehkesanan (Traceability)", r"^\(9\)\s+Kebolehkesanan", r"^\(10\)\s+Semakan HAS"),
        _mhms("has-semakan", "5(10)", "Semakan HAS dan Analisis Makmal", r"^\(10\)\s+Semakan HAS", r"^\(12\)\s+Sertu"),
        _mhms("has-sertu", "5(12)", "Sertu dan Dokumentasi dan Rekod", r"^\(12\)\s+Sertu",
              r"^6\.\s+KEPERLUAN UMUM SISTEM KAWALAN HALAL DALAMAN"),
        _mhms("skim-produk", "7(1)", "Skim Produk Makanan & Minuman, Kosmetik, Farmaseutikal, Barang Gunaan dan Peranti Perubatan",
              r"^\(1\)\s+PRODUK MAKANAN & MINUMAN", r"^\(2\)\s+PREMIS MAKANAN"),
        _mhms("skim-premis", "7(2)", "Skim Premis Makanan", r"^\(2\)\s+PREMIS MAKANAN", r"^\(3\)\s+RUMAH SEMBELIHAN"),
        _mhms("skim-sembelih", "7(3)", "Skim Rumah Sembelihan", r"^\(3\)\s+RUMAH SEMBELIHAN", r"^\(4\)\s+LOGISTIK"),
        _mhms("skim-logistik", "7(4)", "Skim Logistik", r"^\(4\)\s+LOGISTIK", r"^\(5\)\s+SKIM PENGILANGAN KONTRAK"),
        _mhms("skim-oem", "7(5)", "Skim Pengilangan Kontrak/ OEM", r"^\(5\)\s+SKIM PENGILANGAN KONTRAK", r"^8\.\s+PENILAIAN DAN PENARAFAN"),
        _mhms("penilaian", "8", "Penilaian dan Penarafan Sistem Jaminan Halal", r"^8\.\s+PENILAIAN DAN PENARAFAN", r"^9\.\s+PELBAGAI"),
    )))

for _part, _title, _pages in (("6", "Guideline for Safety Assessment of Cosmetic Products", 13),
                              ("7", "Cosmetic Labelling Requirements", 4), ("8", "Guideline for Cosmetic Claims", 10),
                              ("10", "Guideline for Cosmetic Advertisement", 5),
                              ("11", "Guideline for Cosmetic Good Manufacturing Practice (GMP)", 19),
                              ("13", "Guideline for Product Information File (PIF)", 6),
                              ("16", "Guidance for Industry: Reporting and Recall of Cosmetic Product", 6)):
    # Part 8's decision diagram comes out of the PDF as its questions in the wrong order: the topic stops before it
    _cosmetic_annex(_part, _title, f"Part {_part}", _pages, bounds=r"^Product$" if _part == "8" else "")

FLAG = "guideline"


def is_source(name: Any) -> bool:
    """True for the issuer label of a mined document ("NPRA · DRGD"): a post cites that issuer by name, like a regulator's notice."""
    return str(name or "") in {d.source for d in DOCS.values()}


def by_scheme(url: str) -> bool:
    return str(url or "").startswith(("drgd://", "guide://"))


# ---- reading a document ---------------------------------------------------------------------------------------------------------
def printed_page(doc: Doc, index: int, text: str) -> int:
    """The page the document prints for this PDF page: the first of its patterns that matches; the page's place in the file when
    none does (so a missing number never moves a page, it only stops being the printed one)."""
    for pat in doc.page_re:
        m = re.search(pat, text, re.M)
        if m:
            return int(m.group(1))
    return index


def clean_lines(doc: Doc, pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """(printed page, line) for the body pages, running headers and footers and blank lines taken off."""
    drops = [re.compile(p) for p in doc.drop]
    out: list[tuple[int, str]] = []
    for index, text in pages:
        if not doc.body[0] <= index <= doc.body[1]:
            continue
        page = printed_page(doc, index, text)
        for raw in text.splitlines():
            line = re.sub(r"[ \t]+", " ", raw).strip()
            if line and not any(d.match(line) for d in drops):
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


def excerpt(lines: list[tuple[int, str]], start: int, end: int, limit: int = MAX_CHARS) -> dict[str, Any]:
    """The document's own lines from index `start` up to (not including) `end`, a "[hlm N]" marker where each page begins, cut at
    a line when it runs past `limit`."""
    out: list[str] = []
    size, page, truncated, last = 0, None, False, lines[start][0]
    for p, line in lines[start:end]:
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
    return {"text": "\n".join(out), "first_page": lines[start][0], "last_page": last, "truncated": truncated}


def excerpt_between(lines: list[tuple[int, str]], start: str, end: str, limit: int = MAX_CHARS,
                    after: int = 0) -> dict[str, Any] | None:
    """A curated topic: from the line matching `start` up to the one matching `end`. None when either heading is not in the text
    (a revision that renumbers is found here, not published as a wrong page)."""
    a = find(lines, start, after)
    if a is None:
        return None
    b = find(lines, end, a + 1)
    if b is None:
        return None
    got = excerpt(lines, a, b, limit)
    got["clause"] = clause_of(lines[a][1])
    return got


def headings(doc: Doc, lines: list[tuple[int, str]]) -> list[tuple[int, tuple[int, ...], str]]:
    """(line index, the heading's number as a tuple, its title) for the numbered headings that RUN IN ORDER. A number is taken only
    when it follows the one before: the next in its own section, or the first of the next section (4 then 4.1, 4.2, then 5). A
    numbered line inside a table or a list ("7. Natural Products") fails that and is not a heading."""
    rx = re.compile(doc.heading)
    found: list[tuple[int, tuple[int, ...], str]] = []
    cur: tuple[int, ...] = (0,)
    for i, (_, line) in enumerate(lines):
        m = rx.match(line)
        if not m:
            continue
        num = tuple(int(x) for x in m.group("num").split("."))
        if len(num) > MAX_DEPTH or any(x > 99 for x in num):
            continue
        if "dot" in m.groupdict() and len(num) == 1 and m.group("dot") != ".":
            continue                           # "7 Conformity assessment" in a table row: a top-level heading is "7."
        if "√" in m.group("title") or m.group("title").count("  ") > 2:
            continue
        ok = False
        if len(num) == 1:
            ok = num[0] == cur[0] + 1 if cur != (0,) else num[0] == 1
            ok = ok or (cur == (0,) and num[0] <= 2)
        else:
            parent = num[:-1]
            same = cur[:len(parent)] == parent and len(cur) >= len(parent)
            ok = (same and num > cur) or (num[-1] == 1 and parent == cur[:len(parent)]) \
                or (num[-1] == 1 and cur[0] + 1 == num[0] and len(num) == 2)
        if ok and len(m.group("title").strip()) >= 3:
            found.append((i, num, m.group("title").strip()))
            cur = num
    return found


def auto_topics(doc: Doc, lines: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """Every section of an AUTO document down to `doc.cut` levels, as topics titled with the document's own words. A section too
    short to be a post is joined to the ones after it in the same top-level section until the group is long enough (never past
    MAX_CHARS, never across a top-level section), so a guideline of one-paragraph clauses still gives posts."""
    hs = headings(doc, lines)
    cuts = [h for h in hs if len(h[1]) <= doc.cut and ".".join(map(str, h[1])) not in doc.skip]
    stops = [i for i, (_, line) in enumerate(lines) if doc.bounds and re.match(doc.bounds, line)]
    spans = []
    for n, (i, num, title) in enumerate(cuts):
        end = cuts[n + 1][0] if n + 1 < len(cuts) else len(lines)
        end = min([end] + [x for x in stops if x > i])           # a section never runs into the next "SECTION n" or an annex
        spans.append({"i": i, "end": end, "num": num, "title": title, "size": sum(len(x[1]) + 1 for x in lines[i:end])})
    groups: list[list[dict[str, Any]]] = []
    for sp in spans:
        cur = groups[-1] if groups else None
        total = sum(x["size"] for x in cur) if cur else 0
        if cur and total < MIN_CHARS and total + sp["size"] <= MAX_CHARS and cur[0]["num"][0] == sp["num"][0]:
            cur.append(sp)
        else:
            groups.append([sp])
    out: list[dict[str, Any]] = []
    for grp in groups:
        if sum(x["size"] for x in grp) < MIN_AUTO:
            continue
        first, last = grp[0], grp[-1]
        label = ".".join(map(str, first["num"]))
        if last is not first:
            label += "–" + ".".join(map(str, last["num"]))
        got = excerpt(lines, first["i"], last["end"])
        titles = "; ".join(x["title"] for x in grp[:3]) + (" …" if len(grp) > 3 else "")
        got.update({"clause": label, "id": label.replace(".", "-").replace("–", "_"),
                    "title": f"{doc.short} {label}: {titles}"[:220], "why": None})
        out.append(got)
    return out


def cite(doc: Doc, clause: str, first: int, last: int) -> str:
    where = f"hlm {first}" if first == last else f"hlm {first} hingga {last}"
    return f"{doc.name}, {doc.cite_word} {clause}, {where}" if clause else f"{doc.name}, {where}"


def rows(doc: Doc, pages: list[tuple[int, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    """The feed rows for every topic of `doc` that was found and long enough, and the ids of the topics that were not."""
    lines = clean_lines(doc, pages)
    found: list[dict[str, Any]] = []
    missing: list[str] = []
    topics: list[dict[str, Any]] = []
    if doc.topics:
        base = find(lines, doc.anchor) if doc.anchor else 0
        for tid, title, why, start, end, *label in doc.topics:
            got = excerpt_between(lines, start, end, after=base) if base is not None else None
            if got is None:
                missing.append(tid)
                continue
            topics.append({**got, "id": tid, "title": title, "why": why, **({"clause": label[0]} if label else {})})
    else:
        topics = auto_topics(doc, lines)
    for t in topics:
        if len(t["text"]) < (MIN_CHARS if doc.topics else MIN_AUTO):
            continue                           # a clause of a line or two is not a post; the others are still there
        raw = {FLAG: True, "doc": doc.id, "name": doc.name, "topic": t["id"], "clause": t["clause"],
               "pages": [t["first_page"], t["last_page"]], "truncated": t["truncated"],
               "cite": cite(doc, t["clause"], t["first_page"], t["last_page"])}
        if doc.scheme == "drgd":
            raw["drgd"] = True
        found.append({"section": "folder", "source": doc.source, "kind": "Garis panduan", "country": "MY", "lang": doc.lang,
                      "summary_source": "source", "published_at": None, "title": t["title"],
                      "url": doc.url.format(topic=t["id"]), "summary": t["text"], "why": t["why"], "domain": doc.domain,
                      "relevant": True, "raw": raw})
    return found, missing


# ---- the carousel a guideline post is drawn as: a FLOW CHART slide and a NUMBERED slide (Wan, 4 Dec 2026) -------------------------
# Both are Studio card templates that already exist (web/src/lib/cards/studio.js): e_flow draws the steps as numbered boxes joined
# by arrows ("ERA · Flow"), g_rows draws numbered panels ("Grid · Numbered"). Each takes "Heading | detail" points and draws every
# one, four at most. Rendered in the Grid look (verified 4 Dec 2026, a template named on a slide wins over the look's own rule).
FLOW, NUMBERED = "e_flow", "g_rows"
STRUCTURE = (FLOW, NUMBERED)
MAX_STEPS = 4

_RULES = """

GUIDELINE CAROUSEL (Wan, 4 Dec 2026: "have slide with flow chart, have slide with numbering"). This post comes from an official
guideline, the SOURCE below. Keep to the slide count above, and TWO middle slides have a fixed form:
- ONE FLOW CHART slide: "template": "e_flow", a "title" of at most 8 words and 3 or 4 "points", each "Step | what happens {ref}",
  in the order the document gives them. It is drawn as numbered boxes joined by arrows. When the SOURCE is not a procedure, draw
  what follows what (a condition, then what it leads to), never a step the document does not give.
- ONE NUMBERED slide: "template": "g_rows", a "title" of at most 8 words and 3 or 4 "points", each "Item | detail {ref}", drawn as
  panels numbered 1, 2, 3. Use it for the requirements, the figures or the time limits the SOURCE gives.
- Never more than 4 points on either of them (so these two slides take the place of the "3 to 4 points" slides above, with the "|"
  between the heading and the detail), and no other slide takes a "template".
- Every other slide states its facts with the clause and the page in its lead or its points. The clause is the section number as
  the document prints it (for example "5.2(b)"), the page is the [hlm N] marker at the top of the page that holds it; give only
  what the SOURCE shows. The "citation" names "{name}" with the clauses and pages used."""


def slides_rules(stream: str, name: str = f"NPRA, {DRGD_EDITION}") -> str:
    """The slide rules for the writer, with the clause and the page in the stream's own language and the document named."""
    ref = "(Clause <no>, p. <no>)" if stream == "linkedin" else "(Klausa <no>, hlm <no>)"
    return _RULES.replace("{ref}", ref).replace("{name}", name)


ASK = ("\n\nYOUR LAST ANSWER DID NOT HAVE THE TWO FIXED SLIDES. Missing: {what}. Answer again in the same JSON, with every other "
       "field as before: one middle slide with \"template\": \"e_flow\" (3 or 4 \"Step | what happens\" points, in the "
       "document's order) and one middle slide with \"template\": \"g_rows\" (3 or 4 \"Item | detail\" points).")


def missing(slides: Any) -> list[str]:
    """Which of the two fixed slides a drawn set lacks: "flow chart" and/or "numbered slide". A cover or a closing slide never
    counts (the first and last are not middle slides), nor a slide with no points to draw."""
    rows_ = [s for s in (slides if isinstance(slides, list) else []) if isinstance(s, dict)]
    middle = rows_[1:-1] if len(rows_) > 2 else []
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


# ---- SQL and the command line ---------------------------------------------------------------------------------------------------
def _q(value: Any) -> str:
    """A SQL literal in dollar quotes, so the document's own quotes and apostrophes need no escaping."""
    text = str(value)
    tag = "d"
    while f"${tag}$" in text:
        tag += "x"
    return f"${tag}${text}${tag}$"


COLUMNS = ("section", "source", "kind", "country", "lang", "summary_source", "title", "url", "summary", "why", "domain", "relevant")


def sql(found: list[dict[str, Any]], what: str) -> str:
    """Idempotent: run it again for a new revision and the rows are updated in place by their address. `dismissed` is never
    touched, so a topic Wan dismissed stays dismissed."""
    head = ("-- Semasa · official guidelines as banks of post sources (Wan, 4 Dec 2026). Generated by\n"
            "-- `python -m semasa.guidelines --doc <id>=<pdf> --sql <file>`.\n"
            f"-- The text is {what}, cut between its own headings,\n"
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


# The canonical file is JSON (rules/guidelines_bank.json): the text of 100+ rows is too large to paste into a SQL editor and the
# .github/workflows/guidelines-load.yml run loads it with the service key. A row is upserted by its address, only the columns it
# carries, so `dismissed` and `created_at` of a row Wan already worked with are never touched.
LOAD_CHUNK = 10


def write_json(found: list[dict[str, Any]], path: str) -> None:
    Path(path).write_text(json.dumps({"_about": "Official guidelines cut into post sources by `python -m semasa.guidelines`; "
                                      "loaded by `--load` / .github/workflows/guidelines-load.yml", "rows": found},
                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load(store: Any, path: str) -> int:
    """Upsert every row of the JSON file into semasa_watch by `url`. Returns how many were sent."""
    rows_ = json.loads(Path(path).read_text(encoding="utf-8"))["rows"]
    for i in range(0, len(rows_), LOAD_CHUNK):
        store.table("semasa_watch").upsert(rows_[i:i + LOAD_CHUNK], on_conflict="url").execute()
    return len(rows_)


def read_pdf(path: str, last: int = 400) -> list[tuple[int, str]]:
    from pypdf import PdfReader
    return [(i + 1, pg.extract_text() or "") for i, pg in enumerate(PdfReader(path).pages[:last])]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cut official guidelines into post sources")
    ap.add_argument("--list", action="store_true", help="name the documents")
    ap.add_argument("--doc", action="append", default=[], metavar="ID=PDF")
    ap.add_argument("--sql", help="write the idempotent SQL here")
    ap.add_argument("--json", help="write the rows as JSON here (rules/guidelines_bank.json)")
    ap.add_argument("--load", metavar="JSON", help="upsert the rows of this JSON file into the database (needs the service key)")
    ap.add_argument("--text", action="store_true", help="print each row's text")
    args = ap.parse_args(argv)
    if args.load:
        from . import db
        from .config import SupabaseSettings
        n = load(db.client(SupabaseSettings.load()), args.load)
        print(f"loaded {n} rows")
        return 0
    if args.list:
        for d in DOCS.values():
            print(f"{d.id:28} {d.domain:14} {d.source}")
        return 0
    allrows: list[dict[str, Any]] = []
    bad = 0
    for spec in args.doc:
        did, _, path = spec.partition("=")
        doc = DOCS[did]
        found, missing = rows(doc, read_pdf(path))
        print(f"== {doc.id}: {len(found)} topics")
        for r in found:
            raw = r["raw"]
            print(f"  {raw['clause']:8} {raw['pages'][0]:>3}-{raw['pages'][1]:<3} {len(r['summary']):5} {'(cut) ' if raw['truncated'] else '      '}"
                  f"{r['title'][:80]}")
            if args.text:
                print(r["summary"], "\n")
        if missing:
            print("  NOT FOUND:", ", ".join(missing), file=sys.stderr)
            bad = 1
        allrows += found
    if args.json:
        write_json(allrows, args.json)
        print(f"wrote {args.json} ({len(allrows)} rows)")
    if args.sql:
        Path(args.sql).write_text(sql(allrows, "the documents named in each row's citation"), encoding="utf-8")
        print(f"wrote {args.sql} ({len(allrows)} rows)")
    return bad


if __name__ == "__main__":
    sys.exit(main())
