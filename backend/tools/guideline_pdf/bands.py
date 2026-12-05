# ruff: noqa: E501, B905
"""A designed table with no rules (KKM food labelling book): rows are the alternating shaded BANDS, columns are the white gutters
between the words. Each band is one row; a cell is all the words of that band inside one column, in reading order.
usage: bands.py PDF PAGE [PAGE...]  -> prints JSON {page: {"head": [...], "rows": [[...]], "cols": [...], "before": str, "after": str}}"""
import json
import re
import sys

import pymupdf

MARK = re.compile(r"^\((?:[ivx]+|[a-z])\)$")


def lines_of(words):
    """words -> one string, by visual line, left to right."""
    return " ".join(lines_text(words).split(chr(10)))


def read(page):
    words = [w[:5] for w in page.get_text("words")]
    fills = []
    for d in page.get_drawings():
        if not d.get("fill") or d["fill"] == (1.0, 1.0, 1.0):
            continue
        rects = [it[1] for it in d.get("items", []) if it[0] == "re"] or ([d["rect"]] if d.get("rect") is not None else [])
        for r in rects:                              # one drawing can hold every shaded band of the page
            if r.width > 20 and r.height > 8:
                fills.append((round(r.y0, 1), round(r.y1, 1), round(r.x0, 1), round(r.x1, 1), tuple(round(c, 2) for c in d["fill"])))
    fills = sorted(set(fills))
    return words, fills


def table(page):
    words, fills = read(page)
    if not fills:
        return None
    x0 = min(f[2] for f in fills)
    x1 = max(f[3] for f in fills)
    head = fills[0]                                  # the first shaded box is the heading row
    shaded = fills[1:]
    top = head[1]
    last_y = max([w[3] for w in words if x0 - 2 <= w[0] <= x1 + 2 and not is_folio(w, page)] + [f[1] for f in fills])
    edges = [top]
    for f in shaded:
        edges += [f[0], f[1]]
    edges.append(last_y + 1)
    edges = sorted(set(e for e in edges if e >= top))
    bands = [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 6]
    body = [w for w in words if top - 0.5 <= (w[1] + w[3]) / 2 <= last_y + 1 and x0 - 2 <= (w[0] + w[2]) / 2 <= x1 + 2]
    # columns: the shaded boxes are drawn cell by cell, so their edges ARE the column edges
    xs = sorted(set([f[2] for f in fills] + [f[3] for f in fills]))
    cols = [xs[0] - 3] + [x for x in xs[1:-1] if all(abs(x - y) > 4 for y in (xs[0], xs[-1]))] + [xs[-1] + 3]
    merged = [cols[0]]
    for x in cols[1:]:
        if x - merged[-1] > 4:
            merged.append(x)
    cols = merged
    def mid(w):
        # "(i)" hangs to the LEFT of the column its sentence is in: it belongs with the sentence, not with the column before
        if MARK.match(w[4]) and any(0 < c - w[2] < 14 or w[0] < c <= w[2] + 14 for c in cols[1:-1]):
            return w[2] + 16
        return (w[0] + w[2]) / 2

    def cells(ws):
        return [lines_of([w for w in ws if a <= mid(w) < b]) for a, b in zip(cols, cols[1:])]
    hw = [w for w in words if head[0] - 0.5 <= (w[1] + w[3]) / 2 <= head[1] + 0.5]
    rows = []
    for a, b in bands:
        ws = [w for w in body if a <= (w[1] + w[3]) / 2 < b]
        if ws:
            row = cells(ws)
            first = next((c for c in row if c), "")
            if first.startswith(("*", "Sumber", "Nota")):
                row = [lines_text(ws).replace(chr(10), " ")]          # a footnote under the table is prose, not a row of cells
            rows.append(row)
    before = lines_text([w for w in words if (w[1] + w[3]) / 2 < head[0] - 0.5 and not is_folio(w, page)])
    after = lines_text([w for w in words if (w[1] + w[3]) / 2 > last_y + 1 and not is_folio(w, page)])
    return {"head": cells(hw), "rows": rows, "cols": [round(c) for c in cols], "before": before, "after": after}


def is_folio(w, page):
    return w[4].isdigit() and (w[1] > page.rect.height * 0.86)


def lines_text(words):
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    out, cur, cy = [], [], None
    for w in words:
        y = (w[1] + w[3]) / 2
        if cur and abs(y - cy) > 3.5:
            out.append(" ".join(x[4] for x in sorted(cur, key=lambda x: x[0])))
            cur = []
        if not cur:
            cy = y
        cur.append(w)
    if cur:
        out.append(" ".join(x[4] for x in sorted(cur, key=lambda x: x[0])))
    return "\n".join(out)


if __name__ == "__main__":
    doc = pymupdf.open(sys.argv[1])
    out = {}
    for n in sys.argv[2:]:
        out[n] = table(doc[int(n) - 1])
    print(json.dumps(out, ensure_ascii=False, indent=1))
