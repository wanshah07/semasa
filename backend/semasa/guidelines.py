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
SENTENCE_END = re.compile(r"[.!?][)\]”\"']*\s*$")
PAGE_MARK = re.compile(r"^\[hlm \d+\]$")
KEEP_AT_CUT = 0.6          # a cut steps back to a sentence end only when this much of the limit is still kept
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
    chapters: tuple[tuple[str, str, str, int, int], ...] = ()    # paged: (id, clause, title, first printed page, last)
    own_number: bool = False             # drop a line that is only the page's own number (a designed page prints it anywhere)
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


def _mpphm(tid: str, label: str, name: str, start: str, end: str) -> tuple[str, ...]:
    return (tid, f"MPPHM 2020 (Pindaan), {label}: {name}", "", start, end, label)


# JAKIM's halal certification manual as AMENDED by Pekeliling Pensijilan Halal Malaysia Bil. 1/2026 (Wan, 22 Dec 2026: "Add manual
# only"). In force 1 April 2026: the 2020 edition alone is out of date (labels may be in English, training, sample laboratories).
# It is published as a scan; the page texts are built by tools/guideline_pdf/build_mpphm.py. Left out: the definitions, the officers'
# and the panel's own rules, and the address list.
register(Doc(
    id="mpphm-2020-pindaan-2026", name="JAKIM, Manual Prosedur Pensijilan Halal Malaysia (Domestik) 2020 (Pindaan), berkuat kuasa "
    "1 April 2026", short="MPPHM 2020 (Pindaan)", source="JAKIM · MPPHM 2020 (Pindaan 2026)", domain="halal_my", lang="ms",
    body=(1, 112), page_re=(r"^HLM (\d+)$",), drop=(r"^HLM \d+$", r"^BAHAGIAN [IVX]+$", r"^(FI|KEPERLUAN PENSIJILAN|PROSEDUR PERMOHONAN|PENGAUDITAN|PEMANTAUAN|"
          r"SIJIL PENGESAHAN HALAL MALAYSIA|LOGO HALAL MALAYSIA|PEGAWAI PEMERIKSA)$"), cite_word="Klausa",
    topics=(
        _mpphm("pemakaian", "1", "Tajuk ringkas dan pemakaian", r"^1\. TAJUK RINGKAS", r"^2\. SINGKATAN"),
        _mpphm("skim", "4–5", "Skim pensijilan dan syarat permohonan", r"^4\. SKIM PENSIJILAN", r"^6\. TIDAK LAYAK"),
        _mpphm("tidak-layak", "6", "Siapa dan apa yang tidak layak memohon", r"^6\. TIDAK LAYAK", r"^7\. PEMPROSESAN"),
        _mpphm("fi-produk", "7–8", "Fi pemprosesan, produk dan perkhidmatan", r"^7\. PEMPROSESAN", r"^9\. PENSIJILAN PREMIS"),
        _mpphm("fi-premis", "9–11", "Fi premis makanan, penambahan menu dan poster logo", r"^9\. PENSIJILAN PREMIS",
               r"^12\. PENSIJILAN RUMAH"),
        _mpphm("fi-lain", "12–16", "Fi rumah sembelihan, cetakan semula sijil, nota konsainan dan pembayaran",
               r"^12\. PENSIJILAN RUMAH", r"^17\. KEPERLUAN UMUM"),
        _mpphm("bahan", "17(1)", "Bahan mentah", r"^\(1\) Bahan Mentah$", r"^\(2\) Produk, Menu dan Perkhidmatan$"),
        _mpphm("produk", "17(2)", "Produk, menu dan perkhidmatan", r"^\(2\) Produk, Menu dan Perkhidmatan$", r"^\(3\) Pemprosesan$"),
        _mpphm("proses", "17(3)", "Pemprosesan", r"^\(3\) Pemprosesan$", r"^\(4\) Penyimpanan$"),
        _mpphm("simpan", "17(4)", "Penyimpanan", r"^\(4\) Penyimpanan$", r"^\(5\) Peralatan dan Perkakasan$"),
        _mpphm("alat", "17(5)", "Peralatan dan perkakasan", r"^\(5\) Peralatan dan Perkakasan$", r"^\(6\) Pembungkusan, Pelabelan"),
        _mpphm("label", "17(6)", "Pembungkusan, pelabelan dan pengiklanan", r"^\(6\) Pembungkusan, Pelabelan",
               r"^\(7\) Pengangkutan dan Pengedaran$"),
        _mpphm("angkut", "17(7)", "Pengangkutan dan pengedaran", r"^\(7\) Pengangkutan dan Pengedaran$", r"^\(8\) Premis$"),
        _mpphm("premis", "17(8)", "Premis", r"^\(8\) Premis$", r"^\(9\) Pekerja$"),
        _mpphm("pekerja", "17(9)", "Pekerja", r"^\(9\) Pekerja$", r"^\(10\) Sanitasi$"),
        _mpphm("sanitasi", "17(10)–(11)", "Sanitasi, kemudahan dan kebajikan pekerja", r"^\(10\) Sanitasi$", r"^\(12\) Latihan$"),
        _mpphm("latihan", "17(12)", "Latihan halal", r"^\(12\) Latihan$", r"^\(13\) Sistem Pengurusan Halal"),
        _mpphm("rekod", "17(13)–(14)", "MHMS, dokumentasi dan rekod", r"^\(13\) Sistem Pengurusan Halal", r"^\(15\) Alat dan Unsur"),
        _mpphm("patuh", "17(15)–(17)", "Unsur penyembahan, pematuhan undang-undang dan pengilangan kontrak",
               r"^\(15\) Alat dan Unsur", r"^18\. KEPERLUAN KHUSUS"),
        _mpphm("skim-makanan", "18(1)", "Skim produk makanan dan minuman", r"^\(1\) Skim Produk Makanan", r"^\(2\) Skim Produk Kosmetik$"),
        _mpphm("skim-kosmetik", "18(2)", "Skim produk kosmetik", r"^\(2\) Skim Produk Kosmetik$", r"^\(3\) Skim Produk Farmaseutikal$"),
        _mpphm("skim-farmaseutikal", "18(3)", "Skim produk farmaseutikal", r"^\(3\) Skim Produk Farmaseutikal$",
               r"^\(4\) Skim Premis Makanan$"),
        _mpphm("skim-premis", "18(4)(a)–(i)", "Skim premis makanan, keperluan bagi semua premis", r"^\(4\) Skim Premis Makanan$",
               r"^\(j\) Premis makanan hendaklah memenuhi"),
        _mpphm("skim-premis-hotel", "18(4)(j)(i)–(ii)", "Hotel, restoran, kafe, kantin dan kedai bakeri", r"^\(i\) Hotel \(Dapur",
               r"^\(iii\) Premis Makanan Berangkai$"),
        _mpphm("skim-premis-katering", "18(4)(j)(iii)–(iv)", "Premis makanan berangkai, katering dan dapur pusat konvensyen",
               r"^\(iii\) Premis Makanan Berangkai$", r"^\(v\) Premis Bergerak$"),
        _mpphm("skim-premis-kiosk", "18(4)(j)(v)–(vii)", "Premis bergerak, kafeteria di medan selera dan kiosk",
               r"^\(v\) Premis Bergerak$", r"^\(5\) Skim Produk Barang Gunaan$"),
        _mpphm("skim-gunaan", "18(5)", "Skim produk barang gunaan", r"^\(5\) Skim Produk Barang Gunaan$",
               r"^\(6\) Skim Perkhidmatan Logistik$"),
        _mpphm("skim-logistik", "18(6)(a)–(i)", "Skim perkhidmatan logistik, keperluan umum", r"^\(6\) Skim Perkhidmatan Logistik$",
               r"^\(j\) Permohonan bagi kategori PENGANGKUTAN"),
        _mpphm("skim-logistik-kategori", "18(6)(j)–(l)", "Logistik: pengangkutan, penggudangan dan peruncitan",
               r"^\(j\) Permohonan bagi kategori PENGANGKUTAN", r"^\(7\) Skim Rumah Sembelihan$"),
        _mpphm("skim-sembelih", "18(7)(a)–(f)", "Skim rumah sembelihan, keperluan umum", r"^\(7\) Skim Rumah Sembelihan$",
               r"^\(g\) Keperluan khusus tambahan"),
        _mpphm("sembelih-penyembelih", "18(7)(g)(i)–(iii)", "Rumah sembelihan: premis, haiwan dan penyembelih",
               r"^\(g\) Keperluan khusus tambahan", r"^\(iv\) Pemeriksa Halal$"),
        _mpphm("sembelih-pemeriksa", "18(7)(g)(iv)–(v)", "Rumah sembelihan: pemeriksa halal dan alat sembelihan",
               r"^\(iv\) Pemeriksa Halal$", r"^\(vi\) Pengendalian$"),
        _mpphm("sembelih-kendali", "18(7)(g)(vi)", "Rumah sembelihan: pengendalian", r"^\(vi\) Pengendalian$",
               r"^\(vii\) Pelalian"),
        _mpphm("sembelih-pelalian", "18(7)(g)(vii)–(viii)", "Rumah sembelihan: pelalian (stunning) dan rekod sembelihan",
               r"^\(vii\) Pelalian", r"^\(8\) Skim Pengilangan Kontrak"),
        _mpphm("skim-oem", "18(8)", "Skim pengilangan kontrak/ OEM", r"^\(8\) Skim Pengilangan Kontrak", r"^\(9\) Skim Produk Peranti"),
        _mpphm("skim-peranti", "18(9)", "Skim produk peranti perubatan", r"^\(9\) Skim Produk Peranti", r"^19\. SISTEM KAWALAN"),
        _mpphm("ihcs", "19", "Sistem Kawalan Halal Dalaman (IHCS) untuk syarikat kecil dan mikro", r"^19\. SISTEM KAWALAN",
               r"^20\. SISTEM JAMINAN"),
        _mpphm("has", "20", "Sistem Jaminan Halal (HAS) untuk syarikat besar dan sederhana", r"^20\. SISTEM JAMINAN", r"^21\. BAHARU"),
        _mpphm("baharu", "21(1)–(8)", "Permohonan baharu: akaun MYeHALAL, borang dan dokumen", r"^21\. BAHARU",
               r"^\(9\) Syarikat dan/ atau pemohon hendaklah tidak dibenarkan"),
        _mpphm("baharu-bayar", "21(9)–(19)", "Permohonan baharu: semakan, bayaran fi dan penambahan",
               r"^\(9\) Syarikat dan/ atau pemohon hendaklah tidak dibenarkan", r"^22\. PEMBAHARUAN"),
        _mpphm("pembaharuan", "22", "Pembaharuan sijil", r"^22\. PEMBAHARUAN", r"^23\. PENAMBAHAN"),
        _mpphm("penambahan", "23", "Penambahan produk, menu atau premis", r"^23\. PENAMBAHAN", r"^24\. PENGGABUNGAN"),
        _mpphm("penggabungan", "24", "Penggabungan sijil", r"^24\. PENGGABUNGAN", r"^25\. PEMAKLUMAN"),
        _mpphm("audit", "25–27", "Pemakluman, skop dan pengauditan kecukupan", r"^25\. PEMAKLUMAN", r"^28\. PENGAUDITAN LAPANGAN"),
        _mpphm("audit-lapangan", "28", "Pengauditan lapangan", r"^28\. PENGAUDITAN LAPANGAN", r"^29\. PENGAUDITAN SUSULAN"),
        _mpphm("audit-susulan", "29–30", "Pengauditan susulan dan ketidakakuran", r"^29\. PENGAUDITAN SUSULAN",
               r"^31\. JENIS PEMANTAUAN"),
        _mpphm("pantau", "31", "Pemantauan selepas sijil", r"^31\. JENIS PEMANTAUAN", r"^32\. KATEGORI KETIDAKAKURAN"),
        _mpphm("ncr-kecil", "32(1)", "Ketidakakuran KECIL", r"^32\. KATEGORI KETIDAKAKURAN", r"^\(2\) Ketidakakuran BESAR$"),
        _mpphm("ncr-besar", "32(2)", "Ketidakakuran BESAR", r"^\(2\) Ketidakakuran BESAR$", r"^\(3\) Ketidakakuran SERIUS$"),
        _mpphm("ncr-serius", "32(3)", "Ketidakakuran SERIUS", r"^\(3\) Ketidakakuran SERIUS$", r"^33\. TINDAKAN"),
        _mpphm("tindakan", "33", "Tindakan ke atas pemegang sijil", r"^33\. TINDAKAN", r"^34\. PENGELUARAN SIJIL"),
        _mpphm("sijil", "34–35", "Pengeluaran sijil dan tempoh sah laku", r"^34\. PENGELUARAN SIJIL", r"^36\. SYARAT PENGGUNAAN"),
        _mpphm("sijil-guna", "36", "Syarat penggunaan sijil", r"^36\. SYARAT PENGGUNAAN", r"^37\. PINDAAN MAKLUMAT"),
        _mpphm("sijil-pinda", "37–39", "Pindaan maklumat, sijil hilang atau rosak dan pembatalan", r"^37\. PINDAAN MAKLUMAT",
               r"^40\. BENTUK DAN CIRI"),
        _mpphm("logo", "40–41", "Logo Halal Malaysia: bentuk, warna dan syarat penggunaan", r"^40\. BENTUK DAN CIRI", r"^42\. PELANTIKAN"),
        _mpphm("sampel", "52–55", "Pensampelan dan makmal analisis", r"^52\. JENIS SAMPEL", r"^TANGGUNGJAWAB PEMEGANG SIJIL$"),
        _mpphm("isphm", "57", "Inisiatif Segera Pensijilan Halal Malaysia (ISPHM)", r"^57\. INISIATIF SEGERA", r"^58\. SERTU"),
        _mpphm("sertu", "58", "Sertu", r"^58\. SERTU", r"^59\. TAULIAH"),
        _mpphm("tauliah", "59", "Tauliah penyembelih", r"^59\. TAULIAH", r"^60\. PENGEMASKINIAN"),
        _mpphm("kemas-kini", "60–61", "Pengemaskinian maklumat MYeHALAL dan nota konsainan", r"^60\. PENGEMASKINIAN",
               r"^62\. KUASA MEMBUAT"),
        _mpphm("aduan", "66–68", "Aduan, bantahan dan rayuan", r"^66\. ADUAN", r"^69\. PENGECUALIAN"),
        _mpphm("nama", "Lampiran A(1)", "Nama dan jenama yang tidak boleh digunakan", r"^LAMPIRAN A -",
               r"^\(2\) Pihak berkuasa berwibawa boleh membenarkan penggunaan nama"),
        _mpphm("nama-iringan", "Lampiran A(2)–(3)", "Nama yang dibenarkan dengan perkataan iringan",
               r"^\(2\) Pihak berkuasa berwibawa boleh membenarkan penggunaan nama", r"^LAMPIRAN B -"),
        _mpphm("ramuan", "Lampiran F", "Ringkasan bahan mentah atau ramuan", r"^LAMPIRAN F -", r"^LAMPIRAN G -"),
    )))

for _part, _title, _pages in (("6", "Guideline for Safety Assessment of Cosmetic Products", 13),
                              ("7", "Cosmetic Labelling Requirements", 4), ("8", "Guideline for Cosmetic Claims", 10),
                              ("10", "Guideline for Cosmetic Advertisement", 5),
                              ("11", "Guideline for Cosmetic Good Manufacturing Practice (GMP)", 19),
                              ("13", "Guideline for Product Information File (PIF)", 6),
                              ("16", "Guidance for Industry: Reporting and Recall of Cosmetic Product", 6)):
    # Part 8's decision diagram comes out of the PDF as its questions in the wrong order: the topic stops before it
    _cosmetic_annex(_part, _title, f"Part {_part}", _pages, bounds=r"^Product$" if _part == "8" else "")

# ---- KKM (FSQD), Garis Panduan Pelabelan Makanan 2023: six guidelines in one book, a designed layout (paged) --------------------
_FSQ = "KKM (Program Keselamatan dan Kualiti Makanan), Garis Panduan Pelabelan Makanan di bawah Akta Makanan 1983 dan Peraturan-Peraturan di bawahnya (2023)"
register(Doc(
    id="fsq-pelabelan-2023", name=_FSQ, short="Pelabelan makanan KKM 2023", source="KKM · Garis Panduan Pelabelan Makanan 2023",
    domain="makanan", lang="ms", body=(9, 190), page_re=(), own_number=True, cite_word="Perkara",
    drop=(r"^\s*GARIS PANDUAN PELABELAN MAKANAN DI BAWAH AKTA MAKANAN 1983", r"^\s*DIBAWAHNYA\s*\d*\s*$", r"^\s*Kandungan\s*$"),
    chapters=(
        ("am-1", "Pelabelan Am 1–2", "Pengenalan dan bahasa pada label", 9, 9),
        ("am-3", "Pelabelan Am 3", "Nama sebutan sebenar, perihalan makanan dan nama produk", 10, 13),
        ("am-4", "Pelabelan Am 4", "Pelabelan peratusan ramuan (QUID)", 14, 32),
        ("am-5", "Pelabelan Am 5–6", "Pernyataan tambahan di bawah nama sebutan sebenar dan senarai ramuan", 33, 35),
        ("am-7", "Pelabelan Am 7", "Pelabelan makanan yang menyebabkan hipersensitiviti", 36, 41),
        ("am-8", "Pelabelan Am 8", "Pernyataan aditif", 42, 48),
        ("am-9", "Pelabelan Am 9–10", "Berat bersih minimum; pengilang, pengimport dan negara asal", 49, 55),
        ("am-11", "Pelabelan Am 11–14", "Penandaan tarikh, ilustrasi bergambar, cadangan penghidangan dan penggunaan logo", 56, 60),
        ("am-15", "Pelabelan Am 15", "Perkara dan akuan yang dilarang pada label", 61, 66),
        ("am-16", "Pelabelan Am 16–17", "Pernyataan kultur probiotik; pematuhan dan penalti", 67, 68),
        ("pemakanan-1", "Pelabelan Pemakanan dan Akuan Pemakanan 1", "Pengenalan pelabelan pemakanan", 71, 74),
        ("pemakanan-2", "Pelabelan Pemakanan dan Akuan Pemakanan 2", "Pelabelan pemakanan", 75, 89),
        ("akuan-3", "Pelabelan Pemakanan dan Akuan Pemakanan 3", "Akuan pemakanan", 90, 103),
        ("akuan-4", "Pelabelan Pemakanan dan Akuan Pemakanan 4", "Nilai maksimum vitamin dan mineral yang ditambah dalam makanan", 104, 104),
        ("pemakanan-5", "Pelabelan Pemakanan dan Akuan Pemakanan 5", "Kriteria pematuhan bagi tahap analisis", 105, 107),
        ("lampiran-2", "Pelabelan Pemakanan dan Akuan Pemakanan, Lampiran 2 dan 4", "Bantuan pengiraan dan faktor penukaran nitrogen kepada protein", 108, 109),
        ("lampiran-5", "Pelabelan Pemakanan dan Akuan Pemakanan, Lampiran 5 dan 6", "Syarat akuan kandungan nutrien: rendah dalam, bebas dari, sumber bagi, tinggi dalam", 110, 112),
        ("lampiran-7", "Pelabelan Pemakanan dan Akuan Pemakanan, Lampiran 7", "Nilai minimum bagi akuan sumber bagi atau tinggi dalam", 113, 113),
        ("lampiran-8", "Pelabelan Pemakanan dan Akuan Pemakanan, Lampiran 8", "Akuan fungsi nutrien", 114, 116),
        ("lampiran-9", "Pelabelan Pemakanan dan Akuan Pemakanan, Lampiran 9", "Akuan fungsi lain", 117, 128),
        ("iklan-1", "Pengiklanan Makanan 1–4", "Pengenalan, definisi dan maklumat yang dibenarkan pada iklan makanan", 133, 136),
        ("iklan-5", "Pengiklanan Makanan 5", "Perkara yang dilarang pada iklan makanan", 137, 145),
        ("iklan-6", "Pengiklanan Makanan 6", "Ketidakpatuhan", 146, 147),
        ("iradiasi", "Pelabelan Makanan Yang Diiradiasi", "Kehendak pelabelan makanan yang diiradiasi", 151, 154),
        ("biotek", "Pelabelan Makanan Bioteknologi Moden", "Kehendak pelabelan makanan dan ramuan daripada bioteknologi moden", 157, 164),
        ("semak-label", "Permohonan Semak Label", "Prosedur semakan label dan khidmat nasihat pelabelan", 167, 190),
    )))


# ---- the DRGD's appendices: each has its own page numbers ("Page 3 of 66") and is read from cover to cover (paged) ---------------
def _drgd_appendix(no: str, title: str, first_pdf: int, pages: int, short: str = "") -> Doc:
    return register(Doc(
        id=f"drgd-app-{no.lower()}", name=f"NPRA, {DRGD_EDITION}, Appendix {no}: {title}", short=short or f"DRGD Appendix {no}",
        source=f"NPRA · DRGD Appendix {no}", domain="farmaseutikal", lang="en", body=(first_pdf, first_pdf + pages - 1),
        page_re=(r"Page (\d+) of \d+",), cite_word="Appendix",
        drop=(r"^\s*Drug Registration Guidance Document \(DRGD\)", rf"^\s*Appendix {no}\s*:", r"^\s*Page \d+ of \d+\s*$",
              r"^\s*Bahagian Regulatori Farmasi Negara"),
        chapters=(("a", "", title, 1, pages),)))


# (appendix, title, first page in the complete PDF, pages). EVERY appendix is here since 5 Dec 2026 (Wan: "masukkan yang
# ditinggalkan"). The ones left out before were mostly tables (9 fees, 15 and 16 data requirements, 18 substances, 20 specific
# labelling, 22 educational materials, and 3, 4, 8, 10, 11, 13, 23, 25 to 27, 33): a plain text read flattens a table, and a
# figure could be read against the wrong row. They are read with their TABLES KEPT AS ROWS now ("cell | cell | cell", a cell
# that spans rows repeated on each): see TABLE PAGES below.
DRGD_APPENDICES = (
    ("1", "Food - Drug Interphase (FDI) Products", 83, 9), ("2", "Medical Device - Drug - Cosmetic Interphase (MDDCI) and Combination Products", 92, 23),
    ("5", "Guideline on Registration of Generics", 145, 8), ("6", "Guideline on Registration of Health Supplements", 153, 66),
    ("7", "Guideline on Registration of Natural Products", 219, 67), ("7A", "Homeopathic Products", 286, 14),
    ("7B", "Guideline on Natural Products with Modern Claim", 300, 25), ("7C", "Guideline on Natural Products with Therapeutic Claim", 325, 14),
    ("12", "Priority Review", 370, 2), ("14", "Evaluation Routes", 388, 4), ("17", "Product Names Not Permitted to be Registered", 419, 3),
    ("19", "General Labelling Requirements", 438, 6), ("19A", "Prohibited Visual/ Graphics/ Statements on Label", 444, 3),
    ("21", "Special Conditions for Registration of a Particular Product or Group of Products", 699, 4), ("24", "Appeal", 732, 3),
    ("28", "Licensing", 759, 2), ("29", "Certificate", 761, 4), ("30", "Change of Manufacturing Sites (COS)", 765, 9),
    ("31", "Change of Product Registration Holder (COH)", 774, 7), ("32", "Explanatory Notes for Repackers", 781, 8),
    ("34", "Guideline for Product Quality Reporting and Recall Procedures", 796, 17),
    ("3", "Guideline on Registration of New Drug Products", 115, 6), ("4", "Guideline on Registration of Biologics", 121, 24),
    ("8", "Supplementary Documentation (Particulars of Product Owner and Manufacturer)", 339, 2), ("9", "Fees", 341, 6),
    ("10", "Data Exclusivity", 347, 4), ("11", "Regulatory Control of Active Pharmaceutical Ingredients (APIs)", 351, 19),
    ("13", "Designation and Registration of Orphan Medicines", 372, 16),
    ("15", "Requirements For Full Evaluation and Abridged Evaluation", 392, 17), ("16", "Bioequivalence (BE) Requirements", 409, 10),
    ("18", "List of Permitted, Prohibited and Restricted Substances", 422, 16), ("20", "Specific Labelling Requirements", 447, 252),
    ("22", "Educational Materials", 703, 19), ("23", "Patient Dispensing Pack for Pharmaceutical Products", 722, 10),
    ("25", "Guideline for the Submission of Protocol of Analysis (POA)", 735, 7),
    ("26", "Guideline for the Submission of Analytical Method Validation (AMV) Documents", 742, 4), ("27", "Inspection", 746, 13),
    ("33", "Guideline on Safety Data Requirements for Complementary Medicine Products", 789, 7),
)
for _no, _title, _first, _pages in DRGD_APPENDICES:
    _drgd_appendix(_no, _title, _first, _pages)

# ---- the short parts of the cosmetic Annex I (one to three pages each): read whole, by page -------------------------------------
for _pid, _plabel, _ptitle, _ppages in (("1", "1", "Illustrative List of Cosmetic Products by Categories", 2),
                                        ("9i", "9(i)", "Guideline for Sunscreen Product", 2),
                                        ("9ii", "9(ii)", "Guideline for Hand Sanitizer Product", 2),
                                        ("9iii", "9(iii)", "Guideline for Antibacterial Hygiene Wash Product", 2),
                                        ("15", "15", "Guide Manual for Adverse Event Reporting", 3)):
    register(Doc(
        id=f"cos-annex-i-part-{_pid}", name="NPRA, Guidelines for Control of Cosmetic Products in Malaysia, Second Edition, Annex I, "
        f"Part {_plabel}: {_ptitle} (August 2022)", short=f"Kosmetik Annex I Part {_plabel}",
        source=f"NPRA · Kosmetik Annex I Part {_plabel}", domain="kosmetik", lang="en", body=(1, _ppages), page_re=(), own_number=True,
        drop=(r"^\s*Guidelines for Control of Cosmetic Products in Malaysia", r"^\s*Annex I,\s*[Pp]art\s*\S+\s*[–-]?\s*August 2022.*$",
              r"^\s*Annex I,\s*[Pp]art\s*\S+\s*$"),
        chapters=(("a", "", _ptitle, 1, _ppages),)))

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
            if line and not any(d.match(line) for d in drops) and not (doc.own_number and line == str(page)):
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
    kept: list[int] = []                       # the page of each entry of `out`, so the last page is the last one KEPT
    size, page, truncated = 0, None, False
    for p, line in lines[start:end]:
        marker = f"[hlm {p}]" if p != page else ""
        if size + len(line) + len(marker) + 2 > limit and out:
            truncated = True
            break
        if marker:
            out.append(marker)
            kept.append(p)
            size += len(marker) + 1
            page = p
        out.append(line)
        size += len(line) + 1
        kept.append(p)
    if truncated:
        # A cut lands on a LINE of the PDF, which is usually the middle of a sentence ("...shall be submitted to the" and nothing
        # after it reads as a fact that is not there). Step back to the last line that ends a sentence, when that keeps most of it.
        for n in range(len(out) - 1, 0, -1):
            if SENTENCE_END.search(out[n]) and not PAGE_MARK.match(out[n]):
                if sum(len(x) + 1 for x in out[:n + 1]) >= limit * KEEP_AT_CUT:
                    out, kept = out[:n + 1], kept[:n + 1]
                break
    return {"text": "\n".join(out), "first_page": lines[start][0], "last_page": kept[-1] if kept else lines[start][0],
            "truncated": truncated}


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


# ---- TABLE PAGES (5 Dec 2026) ---------------------------------------------------------------------------------------------------
# A page text handed to `read_pdf` as JSON may hold a table as ROWS, one per line, cells joined by " | " (made outside this
# module by a table-aware reader; the tools are described in CLAUDE.md, 5 Dec 2026). A table that runs over several pages prints
# its heading row once: a topic that begins in the middle of one would hand the writer figures with no column names, so the
# heading row is carried to the top of that topic, marked as carried.
CELL = " | "
HEAD_MAX = 280             # a carried heading row is cut to this (the topic still fits what an idea can carry)
CARRIED = {"ms": "[jadual bersambung dari halaman sebelumnya; baris kepalanya:]",
           "en": "[table continued from the previous page; its heading row:]"}


def table_head(lines: list[tuple[int, str]], at: int, lang: str = "en") -> list[str]:
    """The lines to put in front of a topic that begins at line `at`: the heading row(s) of the table it begins inside, or
    nothing. It begins inside a table when its first line and the line before it (on an earlier page) are both table rows. The
    heading is the first row of that run of rows, with the rows under it that share its first cell (a two-level heading, whose
    first cell is repeated). A page that prints the heading again needs none."""
    if at <= 0 or CELL not in lines[at][1] or CELL not in lines[at - 1][1] or lines[at - 1][0] == lines[at][0]:
        return []
    if lines[at][1].count(CELL) != lines[at - 1][1].count(CELL):
        return []                              # another table begins at the top of the page: its columns are not the ones above
    if lines[at][1].count(CELL) < 2:
        return []                              # two columns are a list ("Appendix 9 | Fees"): its first row is a row, not a heading
    b = at - 1
    while b > 0 and CELL in lines[b - 1][1]:
        b -= 1
    head = [lines[b][1]]
    first = head[0].split(CELL)[0]
    for _, row in lines[b + 1:b + 3]:
        if CELL in row and row.split(CELL)[0] == first and first.strip():
            head.append(row)
        else:
            break
    if lines[at][1] == head[0]:
        return []
    text = [h if len(h) <= HEAD_MAX else h[:HEAD_MAX - 1].rstrip() + "…" for h in head]
    return [CARRIED.get(lang, CARRIED["en"]), *text]


EMPTY_CELL = "–"
SAME_CELL = "(as above)"         # how the table reader writes a long cell that spans several rows
BEGUN = {"ms": '[baris di bawah bersambung dari halaman sebelumnya, di mana ia bermula: "{row}"]',
         "en": '[the row below continues from the previous page, where it began: "{row}"]'}
BEGUN_MAX = 200
HEAD_LOOK = 120            # how far back a repeated heading is looked for (a page of a table is far shorter)


def row_begun(lines: list[tuple[int, str]], at: int, part: list[tuple[int, str]], lang: str = "en") -> tuple[list[tuple[int, str]], int]:
    """A table ROW that runs over a page break comes back as two rows, the second with nothing in its first cell (DRGD Appendix
    20: the substance is named on one page, its warning ends on the next). A topic that begins with such a row would hand the
    writer a warning with no substance. The row's beginning on the page before is quoted above it, marked. Returns the lines
    and how many characters were added."""
    if at <= 0 or not part or CELL not in lines[at - 1][1] or lines[at - 1][0] == part[0][0]:
        return part, 0
    for k, (page, row) in enumerate(part[:2]):                    # the first row, or the one under a heading the page repeats
        if page != part[0][0] or CELL not in row:
            break
        if row.split(CELL)[0].strip() != EMPTY_CELL:
            if k or not any(x[1] == row for x in lines[max(0, at - HEAD_LOOK):at]):
                break                          # a row with a name of its own comes first: nothing begins on the page before
            continue                           # the heading the page repeats (the same line stands on the page before)
        heading = part[0][1] if k else ""
        b = at - 1
        # back to the row that NAMES it: past the rows with no first cell, the heading each page repeats, and a row whose own
        # name is only "(as above)"
        while b > 0 and CELL in lines[b][1] and (lines[b][1].split(CELL)[0].strip() == EMPTY_CELL or lines[b][1] == heading
                                                 or SAME_CELL in lines[b][1].split(CELL)):
            b -= 1
        if CELL not in lines[b][1] or lines[b][1] == heading:
            return part, 0
        began = lines[b][1]
        began = began if len(began) <= BEGUN_MAX else began[:BEGUN_MAX - 1].rstrip() + "…"
        note = BEGUN.get(lang, BEGUN["en"]).format(row=began)
        return part[:k] + [(page, note)] + part[k:], len(note) + 1
    return part, 0


def paged_topics(doc: Doc, lines: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """A PAGED document (a designed guideline whose headings and numbers are scattered over the page, or an appendix read from
    cover to cover): each chapter is a run of printed pages, cut into topics of WHOLE pages that fit MAX_CHARS. The page is the
    one thing such a document gives reliably, so the page is what a topic is built on; a page longer than the limit is cut at a
    line and says so. A last piece too short to be a post joins the one before it when it fits."""
    out: list[dict[str, Any]] = []
    for cid, clause, title, first, last in doc.chapters:
        pages: dict[int, list[int]] = {}
        for i, (p, _) in enumerate(lines):
            if first <= p <= last:
                pages.setdefault(p, []).append(i)
        groups: list[list[int]] = []
        size = 0
        for p in sorted(pages):
            n = sum(len(lines[i][1]) + 1 for i in pages[p]) + 12
            if groups and size + n <= MAX_CHARS:
                groups[-1].append(p)
                size += n
            else:
                groups.append([p])
                size = n
        for grp in groups:
            idx = [i for p in grp for i in pages[p]]
            part = [lines[i] for i in idx]
            head = table_head(lines, idx[0], lang=doc.lang)
            part, extra = row_begun(lines, idx[0], part, lang=doc.lang)
            got = excerpt([(grp[0], h) for h in head] + part, 0, len(head) + len(part),
                          MAX_CHARS + sum(len(h) + 1 for h in head) + extra)
            if len(got["text"]) < MIN_AUTO:
                continue
            where = f"hlm {grp[0]}" if grp[0] == grp[-1] else f"hlm {grp[0]}–{grp[-1]}"
            got.update({"clause": clause, "id": f"{cid}-p{grp[0]}", "title": f"{doc.short}: {title} ({where})"[:220], "why": None})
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
    elif doc.chapters:
        topics = paged_topics(doc, lines)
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
# Drawn in the LINE MAP look ("metro") since 5 Dec 2026 (Wan: "elakkan guna grid, info era, photo image untuk auto slide"). Until
# then the set was Grid with two cards named by hand, e_flow ("ERA · Flow") and g_rows ("Grid · Numbered"): exactly the families
# to avoid. The Line map draws "Heading | detail" points as NUMBERED STATIONS JOINED BY ONE LINE (studio.js skList, the rail),
# which is a flow chart and a numbered list in one card, so both fixed slides are its points card, l_points. The flow slide is
# the first one named, the numbered slide the second. A post written before this keeps the cards it was written with.
LOOK = "metro"
POINTS = "l_points"
FLOW, NUMBERED = POINTS, POINTS
STRUCTURE = (POINTS,)
FORMS = ("flow chart", "numbered slide")
MAX_STEPS = 3

_RULES = """

GUIDELINE CAROUSEL (Wan, 4 Dec 2026: "have slide with flow chart, have slide with numbering"). This post comes from an official
guideline, the SOURCE below. Keep to the slide count above, and TWO middle slides have a fixed form. Both carry
"template": "l_points" and are drawn as stations numbered 1, 2, 3 joined by one line:
- The FLOW CHART slide, the earlier of the two: a "title" of at most 8 words and EXACTLY 3 "points", each
  "Step | what happens {ref}", in the order the document gives them. When the SOURCE is not a procedure, draw what follows what
  (a condition, then what it leads to), never a step the document does not give.
- The NUMBERED slide, the later of the two: a "title" of at most 8 words and EXACTLY 3 "points", each "Item | detail {ref}". Use
  it for the requirements, the figures or the time limits the SOURCE gives.
- Never more than 3 points on either of them, each detail at most 12 words (a fourth point does not fit the card beside its
  picture: a longer procedure is told in its three main steps, the rest goes on the next slide as ordinary points), with the "|"
  between the heading and the detail; and no other slide takes a "template".
- Every other slide states its facts with the clause and the page in its lead or its points. The clause is the section number as
  the document prints it (for example "5.2(b)"), the page is the [hlm N] marker at the top of the page that holds it; give only
  what the SOURCE shows. The "citation" names "{name}" with the clauses and pages used."""


def slides_rules(stream: str, name: str = f"NPRA, {DRGD_EDITION}") -> str:
    """The slide rules for the writer, with the clause and the page in the stream's own language and the document named."""
    ref = "(Clause <no>, p. <no>)" if stream == "linkedin" else "(Klausa <no>, hlm <no>)"
    return _RULES.replace("{ref}", ref).replace("{name}", name)


ASK = ("\n\nYOUR LAST ANSWER DID NOT HAVE THE TWO FIXED SLIDES. Missing: {what}. Answer again in the same JSON, with every other "
       "field as before: TWO middle slides with \"template\": \"l_points\", the first with exactly 3 \"Step | what happens\" "
       "points in the document's order, the second with exactly 3 \"Item | detail\" points.")


def _fixed(slides: Any) -> list[dict[str, Any]]:
    """The middle slides that carry the fixed form and have points to draw. The cards a post was written with before 5 Dec 2026
    (e_flow, g_rows) still count: that post is not asked for its slides again."""
    rows_ = [s for s in (slides if isinstance(slides, list) else []) if isinstance(s, dict)]
    middle = rows_[1:-1] if len(rows_) > 2 else []
    return [s for s in middle if s.get("template") in (POINTS, "e_flow", "g_rows") and s.get("points")]


def missing(slides: Any) -> list[str]:
    """Which of the two fixed slides a drawn set lacks: "flow chart" and/or "numbered slide" (the first fixed slide is the flow
    chart, the second the numbered one). A cover or a closing slide never counts, nor a slide with no points to draw."""
    return list(FORMS[len(_fixed(slides)[:2]):])


def assign(slides: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """The last resort when the writer still left one out after being asked: name the form on a middle slide that already has the
    points for it (2 or 3 of them, no verse, no template of its own). Never writes a word. Returns (slides, still missing)."""
    out = [dict(s) for s in slides]
    for i in range(1, len(out) - 1):
        if not missing(out):
            break
        s = out[i]
        if not s.get("template") and not s.get("ayat") and 2 <= len(s.get("points") or []) <= MAX_STEPS:
            out[i] = {**s, "template": POINTS}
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


def load(store: Any, path: str) -> tuple[int, int, int]:
    """Upsert every row of the JSON file into semasa_watch by `url`, then retire the rows of the SAME documents that the file no
    longer holds. Returns (sent, deleted, dismissed)."""
    rows_ = json.loads(Path(path).read_text(encoding="utf-8"))["rows"]
    for i in range(0, len(rows_), LOAD_CHUNK):
        store.table("semasa_watch").upsert(rows_[i:i + LOAD_CHUNK], on_conflict="url").execute()
    deleted, dismissed = retire(store, rows_)
    return len(rows_), deleted, dismissed


PAGE = 500


def retire(store: Any, rows_: list[dict[str, Any]]) -> tuple[int, int]:
    """A document read again can be cut at other pages (5 Dec 2026: the DRGD appendices read with their tables kept, 28 topics
    began on another page). The row of the old cut would stay in the feed beside the new one, the same pages twice, the old text
    with its flattened tables. A guideline row of a document THIS FILE holds, at an address the file does not, is deleted when
    no idea was ever made from it, and dismissed when one was (the idea still points at it). Nothing else is touched: not a row
    of a document the file does not hold, not Wan's own angles."""
    keep = {r["url"] for r in rows_}
    docs = {(r.get("raw") or {}).get("doc") for r in rows_}
    stale: list[str] = []
    start = 0
    while True:
        got = (store.table("semasa_watch").select("url,raw,dismissed").eq("section", "folder").order("url")
               .range(start, start + PAGE - 1).execute().data or [])
        for r in got:
            raw = r.get("raw") if isinstance(r.get("raw"), dict) else {}
            if raw.get(FLAG) and raw.get("doc") in docs and r.get("url") not in keep and not r.get("dismissed"):
                stale.append(r["url"])
        if len(got) < PAGE:
            break
        start += PAGE
    deleted = dismissed = 0
    for i in range(0, len(stale), 50):
        chunk = stale[i:i + 50]
        used = {x.get("source_url") for x in (store.table("semasa_ideas").select("source_url").in_("source_url", chunk)
                                              .execute().data or [])}
        gone = [u for u in chunk if u not in used]
        if gone:
            store.table("semasa_watch").delete().in_("url", gone).execute()
            deleted += len(gone)
        kept = [u for u in chunk if u in used]
        if kept:
            store.table("semasa_watch").update({"dismissed": True}).in_("url", kept).execute()
            dismissed += len(kept)
    return deleted, dismissed


_READ: dict[str, list[tuple[int, str]]] = {}


def read_pdf(path: str, last: int = 900) -> list[tuple[int, str]]:
    """(page number in the file, its text) for a PDF, read once per run. A `.json` path is a list of page texts extracted earlier
    (a 50 MB designed PDF takes minutes to read), either ["text", ...] or [[n, "text"], ...]."""
    if path not in _READ:
        if path.endswith(".json"):
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            _READ[path] = [(int(x[0]), str(x[1])) if isinstance(x, list) else (i + 1, str(x)) for i, x in enumerate(data)]
        else:
            from pypdf import PdfReader
            _READ[path] = [(i + 1, pg.extract_text() or "") for i, pg in enumerate(PdfReader(path).pages[:last])]
    return _READ[path]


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
        n, deleted, dismissed = load(db.client(SupabaseSettings.load()), args.load)
        print(f"loaded {n} rows; retired {deleted + dismissed} rows of an earlier cut ({deleted} deleted, {dismissed} dismissed "
              "because an idea was made from them)")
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
