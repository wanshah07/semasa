# ruff: noqa: E501, B905
"""The page texts of the KKM food labelling book (2023, BM) for guidelines.py: every body page read by position (pdfplumber),
the designed tables of the nutrition appendices read band by band (bands.py), page 111 written from the page image."""
import json
import sys

import pymupdf

sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
import bands  # noqa: E402

S, PDF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
pages = [""] * 192
for first in (9, 55, 101, 146):
    part = json.load(open(f"{S}/foodall_{first}.json", encoding="utf-8"))
    for i, t in enumerate(part):
        if t:
            pages[i] = t
doc = pymupdf.open(PDF)
BAND_PAGES = [106, 107] + list(range(113, 129))
last_name = ""
for n in BAND_PAGES:
    t = bands.table(doc[n - 1])
    assert t and t["rows"], n
    out = [t["before"]] if t["before"] else []
    out.append(" | ".join(c for c in t["head"]))
    for k, row in enumerate(t["rows"]):
        if len(row) == 1:
            out.append(row[0])
            continue
        if not row[0].strip():
            # no name of its own: the first band of a page continues the component of the page before, and a later one is a
            # second row of the component above it (page 122: dekstrin rintang, 2.5 g for one claim and 4 g for the others)
            assert last_name, (n, k, row)
            row = [f"(sambungan) {last_name}" if k == 0 else last_name] + row[1:]
        else:
            last_name = row[0]
        out.append(" | ".join(c if c else "–" for c in row))
    if t["after"]:
        out.append(t["after"])
    pages[n - 1] = "\n".join(out)
    if n in (107, 113):
        last_name = ""
# page 108: Lampiran 2 only. Lampiran 3 (conversion factors) is set in cells that no reader here keeps apart.
p108 = pages[107]
cut = p108.index("LAMPIRAN 3")
pages[107] = p108[:cut].rstrip()
# page 111: FOUR FIGURES ARE NOT IN THE PDF'S TEXT LAYER (0.06g, 0.04g, 0.005g twice; the layer reads "atau bagi setiap 100ml").
# Written from the page image, read by eye and by OCR (rapidocr, 200 dpi), which agree.
pages[110] = "\n".join([
    "LAMPIRAN 5: SYARAT-SYARAT BAGI AKUAN KANDUNGAN NUTRIEN “RENDAH DALAM” ATAU “BEBAS DARI”",
    "KOMPONEN | AKUAN | TIDAK LEBIH DARIPADA",
    "Natrium | Rendah | 0.12g bagi setiap 100g (pepejal) atau 0.06g bagi setiap 100ml (cecair)",
    "Natrium | Sangat rendah | 0.04g bagi setiap 100g (pepejal) atau 0.02g bagi setiap 100ml (cecair)",
    "Natrium | Bebas | 0.005g bagi setiap 100g (pepejal) atau 0.005g bagi setiap 100ml (cecair)",
    "Gluten | Dikurangkan | 0.01 g bagi setiap 100 g (pepejal atau cecair)",
    "Gluten | Bebas | 0.002 g bagi setiap 100 g (pepejal atau cecair)",
    "Akuan “dikurangkan gluten” hanya dibenarkan dalam makanan yang mengandungi satu atau lebih ramuan daripada gandum, rai, "
    "barli, oat atau jenis baka kacukannya, yang telah diproses khas untuk mengurangkan kandungan gluten",
])
json.dump(pages, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
print("wrote", OUT, sum(1 for p in pages if p), "pages")
