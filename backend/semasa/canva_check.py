"""One test render through Canva, before Canva draws a real post (Wan, 16 Dec 2026: "Canva connected").

    python -m semasa.canva_check [teal|green|black]

Fills Wan's Brand Template of that look with SAMPLE (his own ASEAN cosmetic-ingredient set, the deck the template was built
from), has Canva export the pages and checks each one came back as a 1080 x 1080 picture. It proves the whole Connect route
(sign-in and its rotation, asset upload, autofill, export) and leaves one design in Wan's Canva for him to look at. It posts
nothing and writes nothing to a post; it runs whether or not settings.canva_render is on. The run summary names the design
and the pages, never a token (the repository is public, and so is every run summary)."""

from __future__ import annotations

import io
import os
import sys

from PIL import Image

from . import canva_render as cr
from .db import client
from .log import get_logger

log = get_logger(__name__)

SAMPLE = [
    {"title": "3 perubahan bahan kosmetik.", "lead": "Mengguna pakai keputusan Mesyuarat ASEAN Cosmetic Committee ke-42.",
     "points": []},
    {"title": "Bila setiap perubahan berkuat kuasa", "note": "Tarikh ini ialah had akhir untuk produk di pasaran.",
     "points": ["19 Jan 2026 | Miconazole: tidak lagi dibenarkan", "17 Nov 2027 | Genistein & daidzein: had akhir",
                "17 Nov 2028 | 4-MBC: had akhir produk"]},
    {"title": "Miconazole", "lead": "Kini dalam Annex II (bahan larangan). Tidak lagi dibenarkan di pasaran.", "points": []},
    {"title": "Genistein & daidzein", "lead": "Had baharu dalam Annex III sehingga 17 November 2027.", "points": []},
    {"title": "4-MBC", "lead": "Dipindah ke Annex II. Di pasaran sehingga 17 November 2028.", "points": []},
    {"title": "Boleh dijual atau tidak?", "lead": "Produk bernotifikasi yang mengandungi bahan ini.",
     "note": "Stok sedia ada masih boleh di pasaran | Tidak dibenarkan di pasaran",
     "points": ["Perkara | 2026 | 2027 | 2028", "Miconazole | Tidak dibenarkan | Tidak dibenarkan | Tidak dibenarkan",
                "Genistein | Boleh di pasaran | Tidak dibenarkan | Tidak dibenarkan",
                "4-MBC | Boleh di pasaran | Boleh di pasaran | Tidak dibenarkan"]},
    {"title": "Apa perlu buat sekarang?", "lead": "Semak senarai INCI setiap produk", "note": "Tiada satu pun? Tiada perubahan.",
     "points": ["Ada miconazole? | Keluarkan dari pasaran.", "Ada genistein? | Patuhi had baharu Annex III.",
                "Ada 4-MBC? | Rancang formula tanpa 4-MBC."]},
    {"title": "Tarikh ini had akhir di pasaran.", "points": []},
]
CITE = "NPRA Pekeliling Bil 1/2026, bertarikh 19 Januari 2026."


def run(look: str, store=None, http=None) -> dict:
    p = cr.plan(SAMPLE, look=look, eyebrow="Ujian Canva · Semasa", citation=CITE)
    canva = cr.Canva(store if store is not None else client(), **({"http": http} if http is not None else {}))
    pics = cr.render(canva, p, ground=None, sticker=None, comic_art=None, title=f"Semasa · ujian Canva ({look})")
    sizes = [Image.open(io.BytesIO(x)).size for x in pics]
    if len(pics) != len(p.pages) or any(sz != (1080, 1080) for sz in sizes):
        raise cr.CanvaError(f"pages came back wrong: {len(pics)} of {len(p.pages)}, sizes {sizes}")
    return {"look": look, "pages": p.pages, "kb": [len(x) // 1024 for x in pics]}


def main() -> int:
    look = (sys.argv[1] if len(sys.argv) > 1 else "teal").strip() or "teal"
    try:
        got = run(look)
        line = f"Canva OK ({look}): {len(got['pages'])} pages exported, {', '.join(got['pages'])}; KB {got['kb']}"
        code = 0
    except Exception as exc:  # noqa: BLE001 - the run's whole job is to say what failed
        line, code = f"Canva FAILED ({look}): {str(exc)[:300]}", 1
    log.info(line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"### Ujian Canva / Canva test\n\n{line}\n\n"
                    f"The design is in Wan's Canva as \"Semasa · ujian Canva ({look})\".\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
