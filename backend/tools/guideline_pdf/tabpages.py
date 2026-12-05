# ruff: noqa: E501, B905
"""Read pages of a PDF with their TABLES kept as rows ("cell | cell | cell"), text outside tables in reading order.
usage: tabpages.py PDF FIRST LAST OUT.json   (1-based PDF pages, inclusive). OUT is a list of page texts for the WHOLE pdf length
(empty outside the range) so the page index stays the PDF page index."""
import json
import sys

import pdfplumber


def clean(c):
    return " ".join((c or "").split())


def merge_cols(rows):
    """Merged header cells leave ghost columns: join neighbours that never both hold a value in one row."""
    n = max(len(r) for r in rows)
    rows = [list(r) + [""] * (n - len(r)) for r in rows]
    cols = [[r[i] for r in rows] for i in range(n)]
    out = [cols[0]]
    for c in cols[1:]:
        last = out[-1]
        if all(not (a and b) for a, b in zip(last, c)):
            out[-1] = [a or b for a, b in zip(last, c)]
        else:
            out.append(c)
    return [[col[i] for col in out] for i in range(len(rows))]


EMPTY = "–"
SAME = "(as above)"
REPEAT_MAX = 90


def grid(t):
    """The table's text, row by row. A cell that spans several ROWS is repeated on each of them (its value belongs to every one:
    "Processing fee 1,000.00" beside two analysis-fee rows); a cell spanned from the LEFT is left blank (merge_cols joins it)."""
    text = t.extract()
    cells = [r.cells for r in t.rows]
    out = []
    for ri, row in enumerate(cells):
        line = []
        rb = t.rows[ri].bbox
        for ci, cell in enumerate(row):
            if cell is not None:
                line.append(clean(text[ri][ci]))
                continue
            val = ""
            for rj in range(ri - 1, -1, -1):
                up = cells[rj][ci] if ci < len(cells[rj]) else None
                if up is not None:
                    if up[3] >= rb[3] - 1.5:
                        val = clean(text[rj][ci])
                        if len(val) > REPEAT_MAX:
                            val = SAME          # a paragraph is not written out again on every row it spans
                    break
            line.append(val)
        out.append(line)
    return out


def ruled(pg):
    """The page without its filled BOXES (cell shading, highlighted text): only thin rules draw a table. A highlight inside a
    cell was read as a row of its own (DRGD Appendix 13, page 11: one cell became twenty rows)."""
    return pg.filter(lambda o: not (o.get("object_type") == "rect" and o.get("width", 0) > 3 and o.get("height", 0) > 3))


def page_text(pg):
    pg = ruled(pg)
    tables = pg.find_tables()
    tables = [t for t in tables if not any(o is not t and o.bbox[0] <= t.bbox[0] + 1 and o.bbox[1] <= t.bbox[1] + 1
                                           and o.bbox[2] >= t.bbox[2] - 1 and o.bbox[3] >= t.bbox[3] - 1
                                           and (o.bbox != t.bbox) for o in tables)]
    tables.sort(key=lambda t: t.bbox[1])
    parts, y = [], 0
    W, H = pg.width, pg.height
    for t in tables:
        x0, top, x1, bot = t.bbox
        top, bot = max(top, y), min(bot, H)
        if top > y + 1:
            txt = pg.within_bbox((0, y, W, top)).extract_text() or ""
            parts.append(txt)
        rows = grid(t)
        rows = [r for r in rows if any(r)]
        if rows:
            rows = merge_cols(rows)
            parts.append("\n".join(" | ".join(c if c else EMPTY for c in r) for r in rows))
        y = max(y, bot)
    if y < H - 1:
        parts.append(pg.within_bbox((0, y, W, H)).extract_text() or "")
    return "\n".join(p for p in parts if p.strip()), len(tables)


if __name__ == "__main__":
    path, first, last, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    with pdfplumber.open(path) as pdf:
        pages = [""] * len(pdf.pages)
        nt = 0
        for i in range(first - 1, last):
            pages[i], n = page_text(pdf.pages[i])
            nt += n
    json.dump(pages, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{out}: pages {first}-{last}, {nt} tables, {sum(len(p) for p in pages)} chars, longest page {max(len(p) for p in pages)}")
