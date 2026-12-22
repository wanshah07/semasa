# Reading a guideline PDF for `rules/guidelines_bank.json`

`semasa.guidelines` cuts a document into post sources from PAGE TEXTS. For most documents `pypdf` is enough and the PDF is
handed to it directly. Three kinds of page need the tools here (Wan, 5 Dec 2026: "masukkan yang ditinggalkan"). They are run
by hand, on a machine that has the PDFs; they are not part of the worker and their libraries are not in `requirements.txt`:

    pip install pdfplumber pymupdf rapidocr-onnxruntime

| Tool | What it does |
|---|---|
| `tabpages.py PDF FIRST LAST OUT.json` | Page texts with RULED TABLES kept as rows (`cell | cell | cell`). A cell that spans rows is repeated on each row (a long one is written `(as above)`), shading and highlight boxes are ignored (a highlight inside a cell was read as a row), text is read by position. Used for every DRGD appendix. |
| `bands.py PDF PAGE...` | A DESIGNED table with no rules (the KKM food labelling book): rows are the shaded bands, columns are the edges of the shaded cells. |
| `build_food.py TABDIR PDF OUT.json` | Assembles the food book: every page by position, the nutrition appendices band by band, page 111 written from the page image. |
| `ocr_audit.py PDF FIRST LAST OUT.json` | For each page, the numbers OCR reads on the page IMAGE that the text layer does not hold. |
| `build_mpphm.py OLD.pdf OCR.txt OUT.json` | JAKIM's halal manual as AMENDED (Pekeliling 1/2026, in force 1 April 2026), which exists only as a scan: the 2020 edition's clean text laid on the amended pages, each changed clause and each table typed from the page image, then every page compared with the OCR word by word (needs `pdftotext`; the OCR is `tesseract -l msa` of the circular's pages, each after a line `=====PG <printed page>`). |

What the audit of the food book found (192 pages, 5 Dec 2026):
- **Page 111 (sodium, Lampiran 5): four figures are printed on the page and are NOT in the PDF's text layer** (0.06g, 0.04g,
  and 0.005g twice; the layer reads "atau bagi setiap 100ml"). They are written in `build_food.py` from the page image, read by eye and
  by OCR, which agree.
- **`pypdf` returned MIRRORED text on pages 173, 175, 177, 186 and 189** ("g5.0 ihibelem kadit : anneS" for "Senna : tidak
  melebihi 0.5g"). The position reader gets them right. It mirrors three diagram pages instead (42, 161, 162), which keep the
  `pypdf` text.
- Every other difference is a number inside a PICTURE of a sample label, not body text.
- Lampiran 3 (page 108, conversion factors) and Lampiran 10 (page 129) are left out: their cells cannot be told apart.

To regenerate: build the page JSONs, then `python -m semasa.guidelines --doc <id>=<pages.json> ... --json ../rules/guidelines_bank.json`.
