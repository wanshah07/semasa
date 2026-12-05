# ruff: noqa: E501, B905
"""For each page: the numbers the OCR of the page image reads that the PDF's text layer does not hold (and the reverse).
usage: ocr_audit.py PDF FIRST LAST OUT.json"""
import collections
import json
import re
import sys

import pymupdf
from rapidocr_onnxruntime import RapidOCR

NUM = re.compile(r"\d+(?:[.,]\d+)*")
path, first, last, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
ocr = RapidOCR()
doc = pymupdf.open(path)
res = {}
for n in range(first, last + 1):
    pg = doc[n - 1]
    layer = pg.get_text()
    png = f"{out}.{n}.png"
    pg.get_pixmap(dpi=170).save(png)
    got, _ = ocr(png)
    text = "\n".join(t for _, t, _ in (got or []))
    a = collections.Counter(x.rstrip(".,") for x in NUM.findall(layer))
    b = collections.Counter(x.rstrip(".,") for x in NUM.findall(text))
    res[n] = {"ocr_only": sorted((b - a).elements()), "layer_only": sorted((a - b).elements()), "ocr": text, "layer_chars": len(layer)}
    print(n, "ocr_only", res[n]["ocr_only"][:12], "| layer_only", res[n]["layer_only"][:12], flush=True)
    import os
    os.remove(png)
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False)
