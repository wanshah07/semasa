"""JAKIM's amended halal manual (MPPHM Domestik 2020 PINDAAN, in force 1 April 2026) as clean page texts.

JAKIM published the amended manual only as a SCAN, inside Pekeliling Pensijilan Halal Malaysia Bil. 1/2026
(https://www.halal.gov.my/pdf/pekeliling/PPSHMBIL1-2026.pdf, printed page = PDF page - 6). OCR of it is good enough to compare but
not to quote ("RM12" was read as "142"). The first edition (https://www.halal.gov.my/pdf/panduan/MPPHMDomestik2020.pdf) has a real
text layer, so the text here is the first edition's, moved to the amended manual's pages, with every changed clause re-typed from
the page image (EDITS). `audit` then compares each built page with the OCR word by word, so a change nobody typed in is seen.

    python tools/guideline_pdf/build_mpphm.py old.pdf ocr.txt out.json

`ocr.txt` holds every page's OCR after a line "=====PG <printed page>". Writes [[printed page, "text"], ...] for
`python -m semasa.guidelines --doc mpphm-2020-pindaan-2026=out.json`.

The TABLES come out of the PDF with their cells mixed (a fee beside another row's size), so those pages are typed as rows,
`cell | cell`, each compared with the page image.
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict

HEAD = re.compile(r"Manual!? Prosedur Pensijilan Hala[l!] Malaysia \(Domestik\)\s*\|?\s*(2020.*)?$")
OLD_FIRST = 4                          # the PDF pages before printed page 1 of the first edition

# printed page -> [(the first edition's words, the amended manual's words)], each typed from the page image, 22 Dec 2026
EDITS: dict[int, list[tuple[str, str]]] = {
    1: [("(DOMESTIK) 2020\nBAHAGIAN I", "(DOMESTIK) 2020 PINDAAN\nBAHAGIAN I"),
        ("(5) Manual Prosedur ini hendaklah mula", "(5) Manual Prosedur ini hendaklah dibaca bersama dengan Standard ISO/IEC,\n"
         "OIC/SMIIC atau mana-mana standard lain yang diperakui oleh Pihak\nBerkuasa Berwibawa sekiranya terdapat "
         "permintaan pasaran "
         "eksport yang\nmemerlukan standard tambahan selain dari Malaysian Standard;\n(6) Manual Prosedur ini hendaklah mula"),
        ("(6) Semua pihak yang terlibat", "(7) Semua pihak yang terlibat")],
    21: [("(h) Kontrak atau perjanjian bertulis atau persetujuan bersama hendaklah\ndiperolehi sekiranya penyimpanan "
          "diuruskan oleh "
          "pihak ketiga.\nKeutamaan hendaklah diberikan kepada penyedia perkhidmatan\npenggudangan yang memiliki SPHM;",
          "(h) Kontrak bagi kawalan halal hendaklah diwujudkan sekiranya\npenyimpanan diuruskan oleh pihak ketiga. "
          "Keutamaan hendaklah\n"
          "diberikan kepada penyelia perkhidmatan penggudangan yang\nmemiliki SPHM;")],
    22: [("iIustrasi", "ilustrasi")],                # a capital i in the text layer, not a change
    23: [("(i) Pelabelan produk yang diproses dan dibungkus dalam negara\nhendaklah menggunakan Bahasa Melayu dan "
          "boleh termasuk\n"
          "terjemahannya dalam mana-mana bahasa lain; dan",
          "(i) Pelabelan produk yang diproses dan dibungkus bagi pasaran\nMalaysia hendaklah menggunakan Bahasa Melayu "
          "dan/ atau Bahasa\n"
          "Inggeris tertakluk kepada peraturan dan perundangan pihak berkuasa\nyang berkaitan. Produk bagi pasaran "
          "luar negara hendaklah "
          "tertakluk\nkepada keperluan pelabelan produk di negara yang berkaitan; dan")],
    24: [("(d) Kontrak atau perjanjian bertulis atau persetujuan bersama hendaklah\ndiperolehi sekiranya pengangkutan "
          "dan pengedaran "
          "diuruskan oleh\npihak ketiga. Keutamaan hendaklah diberikan kepada penyedia\nperkhidmatan pengangkutan yang "
          "memiliki SPHM;",
          "(d) Kontrak bagi kawalan halal hendaklah diwujudkan sekiranya\npengangkutan dan pengedaran diuruskan oleh "
          "pihak ketiga.\n"
          "Keutamaan hendaklah diberikan kepada penyedia perkhidmatan\npengangkutan yang memiliki SPHM;")],
    28: [("Pensijilan Halal Malaysia, dan\ndikendalikan oleh organisasi atau individu yang berdaftar di bawah\nHPB JAKIM;",
          "Pensijilan Halal Malaysia;"),
         ("tujuan pelaksanaan latihan; dan", "tujuan pelaksanaan latihan;"),
         ("pengauditan atau pemantauan Pensijilan Halal Malaysia.",
          "pengauditan atau pemantauan Pensijilan Halal Malaysia; dan\n(i) Latihan kesedaran halal melalui pihak "
          "ketiga hendaklah "
          "dikendalikan\noleh organisasi yang berdaftar di bawah HPB JAKIM atau Pihak\nBerkuasa Berwibawa. Latihan "
          "kesedaran halal oleh "
          "Eksekutif Halal\ndan/ atau Penyelia Halal hendaklah terhad kepada latihan secara\ndalaman (in-house "
          "training) bagi kakitangan "
          "syarikat sahaja.")],
    30: [("tujuan pengauditan Pensijilan\nHalal Malaysia.",
          "tujuan pengauditan Pensijilan\nHalal Malaysia; dan\n(e) Pemegang SPHM hendaklah menyimpan dan memastikan semua\nrekod "
          "berkaitan aduan pensijilan tersedia apabila diminta oleh pihak\nberkuasa berwibawa; dan\n(f) Pemegang SPHM "
          "hendaklah mengambil "
          "tindakan yang sesuai dan\nmendokumenkan tindakan yang diambil terhadap semua aduan\nmengenai sebarang "
          "kekurangan yang boleh "
          "menjejaskan pematuhan\nkepada keperluan pensijilan berkaitan produk dan perkhidmatan.")],
    37: [("i. Minimum dua (2) orang pekerja Muslim\nberjawatan tetap hendaklah dilantik bagi setiap\ndapur atau "
          "penyediaan makanan dan "
          "minuman\nsepanjang tempoh operasi atau syif;",
          "i. Minimum dua (2) orang pekerja Muslim\nwarganegara dan berjawatan tetap hendaklah\ndilantik bagi setiap dapur atau "
          "penyediaan\nmakanan dan minuman sepanjang tempoh\noperasi atau syif;")],
    40: [("(b) Keperluan MS 2200-2:2013 Islamic Consumer Goods-Part 2: Usage\nof Animal Bone, Skin and Hair-General "
          "Guidelines, MS "
          "2565:2014\nHalal Packaging-General Guidelines, MS 2594:2015 Halal Chemicals\nFor Use In Potable Water "
          "Treatment-General "
          "Guidelines (yang mana\nberkaitan) serta lain-lain perundangan dan peraturan terkini yang\ndikuatkuasakan "
          "oleh pihak berkuasa "
          "berkaitan hendaklah dipatuhi;\ndan",
          "(b) Keperluan MS2738:2023 Halal Consumable Goods: General\nRequirements serta lain-lain perundangan dan "
          "peraturan terkini "
          "yang\ndikuatkuasakan oleh pihak berkuasa yang berkaitan hendaklah\ndipatuhi; dan")],
    76: [("(ii) Ketidakakuran berkaitan memproses haiwan yang tidak\nsempurna sembelihan atau tidak mati dengan "
          "sempurna\nsebagai "
          "produk yang dipersijilkan halal;",
          "(ii) Ketidakakuran berkaitan perpindahan atau penutupan\nsepenuhnya operasi premis tanpa makluman kepada "
          "pihak\nberkuasa "
          "berwibawa;")],
    82: [("alamat seperti yang dinyatakan pada sijil.",
          "alamat seperti yang dinyatakan pada sijil.\n(6) Pemegang SPHM hendaklah membuat salinan lengkap SPHM "
          "mengikut\nformat yang "
          "ditetapkan dalam Manual Prosedur ini untuk rujukan pihak\nberkaitan jika diperlukan.")],
    95: [("(1) Sampel bagi tujuan pengauditan Pensijilan Halal Malaysia hendaklah\ndihantar untuk analisis ke makmal-makmal yang "
          "berikut:\n(a) Malaysia Halal Analysis Centre (MyHAC);\n(b) Jabatan Kimia Malaysia; atau\n(c) Makmal-makmal "
          "Panel Halal yang "
          "dilantik.\n(2) Sampel bagi tujuan pemantauan Pensijilan Halal Malaysia hendaklah\ndihantar ke Jabatan Kimia "
          "Malaysia untuk "
          "analisis.",
          "(1) Sampel bagi tujuan Pensijilan Halal Malaysia termasuklah sampel\npemantauan dan penguatkuasaan "
          "hendaklah dihantar bagi "
          "tujuan analisis ke\nmakmal-makmal yang berikut:\n(a) Malaysia Halal Analysis Centre (MyHAC); atau\n(b) "
          "Jabatan Kimia Malaysia.\n"
          "(2) Lain-lain sampel bagi tujuan selain dari pemantauan dan penguatkuasaan\nPensijilan Halal Malaysia yang "
          "dilaksanakan secara "
          "kendiri oleh pihak\nsyarikat dan/ atau pemohon boleh dihantar ke makmal yang diakreditasi di\nbawah ISO/IEC 17025 dan "
          "tertakluk kepada skop yang diakreditasi.")],
    96: [("(1) Setiap syarikat dan/ atau pemohon yang berjaya dalam permohonan SPHM\nhendaklah bersetuju "
          "menandatangani dan mematuhi "
          "Perjanjian Pensijilan\nHalal Malaysia; dan\n(2) Semua bahan mentah", "Semua bahan mentah")],
    98: [("(a) Fast track tanpa audit lapangan;\nKelulusan segera", "(a) Audit segera:\nProses segera"),
         ("berwibawa menerima bayaran fi.\n(b) Fast track tanpa NCR; dan\nKelulusan segera",
          "berwibawa menerima bayaran fi;\n(b) Audit segera tanpa NCR:\nProses segera"),
         ("lapangan tanpa sebarang NCR.\n(c) Fast track NCR telah ditutup.\nKelulusan segera",
          "lapangan tanpa sebarang NCR; dan\n(c) Audit segera NCR telah ditutup:\nProses segera")],
}


FEE = "KATEGORI INDUSTRI | CIRI-CIRI | FI (RM)/ TAHUN"
SLAUGHTER = "JENIS INDUSTRI | JENIS HAIWAN | JUMLAH PENGELUARAN HARIAN | FI (RM)/ TAHUN"

# printed page -> [(first line, last line, the rows typed from the page image)]; the lines from first to last are replaced
TABLES: dict[int, list[tuple[str, str, str]]] = {
    12: [("BAHAGIAN III", "FI", "")],                 # printed at the top of page 13
    13: [("7. PEMPROSESAN", "7. PEMPROSESAN", "BAHAGIAN III\nFI\n7. PEMPROSESAN"),
         ("PERMOHONAN KATEGORI FI (RM)/", "(8) Dapur Berpusat",
          "Permohonan produk dan perkhidmatan: (1) Makanan dan Minuman; (2) Kosmetik; (3) Farmaseutikal; (4) Barang Gunaan; (5) "
          "Logistik; (6) Pengilangan Kontrak/ OEM; (7) Peranti Perubatan; (8) Dapur Berpusat\n" + FEE + "\n"
          "Mikro | Nilai perolehan tahunan kurang daripada RM300,000.00 | 100\n"
          "Kecil | Nilai perolehan tahunan daripada RM300,000.00 hingga RM14,999,999.99 | 400\n"
          "Sederhana | Nilai perolehan tahunan daripada RM15 Juta hingga RM50 Juta | 700\n"
          "Besar | Nilai perolehan tahunan melebihi RM50 Juta | 1,000")],
    14: [("PENGILANGAN PRODUK SECARA KONTRAK", "(5) Peranti Perubatan",
          "PENGILANGAN PRODUK SECARA KONTRAK (SYARIKAT LUAR NEGARA)\nPermohonan produk: (1) Makanan dan Minuman; (2) "
          "Kosmetik; (3) "
          "Farmaseutikal; (4) Barang Gunaan; (5) Peranti Perubatan\nKATEGORI PEMOHON | FI (RM)/ "
          "PERMOHONAN\nNegara-negara ASEAN | "
          "2,500\nLain-lain Negara | 10,000"),
         ("FI (RM) SETIAP PREMIS/", "(7) Kiosk",
          "PERMOHONAN PREMIS MAKANAN | FI (RM) SETIAP PREMIS/ TAHUN\n(1) Restoran atau kafe; (2) Kantin; (3) Kedai "
          "bakeri; (4) Premis "
          "makanan berangkai; (5) Premis bergerak; (6) Kafeteria di medan selera; (7) Kiosk | 100"),
         ("FI (RM) SETIAP DAPUR ATAU", "3 Bintang dan ke bawah 200",
          "KATEGORI | FI (RM) SETIAP DAPUR ATAU RESTORAN/ TAHUN\n4 Bintang dan ke atas | 500\n3 Bintang dan ke bawah | 200"),
         ("SKIM PREMIS MAKANAN", "INDUSTRI TAHUN", "")],   # printed at the top of page 15
    15: [("Nilai perolehan tahunan kurang daripada", "Besar Nilai perolehan tahunan melebihi RM5 Juta 700",
          "SKIM PREMIS MAKANAN (KATERING/ KHIDMAT PENYAJIAN MAKANAN/ DAPUR PUSAT KONVENSYEN)\nJENIS INDUSTRI | "
          "CIRI-CIRI | FI (RM)/ "
          "TAHUN\nKecil | Nilai perolehan tahunan kurang daripada RM500,000.00 | 100\nSederhana | Nilai perolehan "
          "tahunan daripada "
          "RM500,000.00 hingga RM5 Juta | 400\nBesar | Nilai perolehan tahunan melebihi RM5 Juta | 700"),
         ("SKIM RUMAH SEMBELIHAN", "rusa",
          "SKIM RUMAH SEMBELIHAN\n" + SLAUGHTER + "\nKecil | Ayam atau poltri lain atau arnab | 1 – 2,999 ekor | 100\n"
          "Kecil | Kambing, biri-biri atau rusa | 1 – 499 ekor | 100")],
    16: [("Lembu, kerbau atau", "unta",
          "Kecil | Lembu, kerbau atau unta | 1 – 49 ekor | 100\n"
          "Sederhana | Ayam atau poltri lain atau arnab | 3,000 – 10,000 ekor | 400\n"
          "Sederhana | Kambing, biri-biri atau rusa | 500 – 700 ekor | 400\n"
          "Sederhana | Lembu, kerbau atau unta | 50 – 100 ekor | 400\n"
          "Besar | Ayam atau poltri lain atau arnab | Melebihi 10,000 ekor | 700\n"
          "Besar | Kambing, biri-biri atau rusa | Melebihi 700 ekor | 700\n"
          "Besar | Lembu, kerbau atau unta | Melebihi 100 ekor | 700")],
    84: [("ciri yang berikut:", "ciri yang berikut:",
          "ciri yang berikut:\nPerkataan ‘MALAYSIA’ dalam bulatan; Bintang berbucu lapan di tengah; Perkataan Arab "
          "‘halal’ di tengah "
          "bintang; 2\nbintang kecil berbucu 5 bagi memisahkan tulisan Rumi dan Arab; Tulisan ‘HALAL’ di tengah; "
          "Tulisan ‘Malaysia’ "
          "dalam\nbahasa Arab; Rujukan Malaysian Standard (MS); Nombor pendaftaran syarikat (akaun MYeHALAL).")],
    105: [("B M", "Streaky",
           "B: Bologna/ Boloney/ Bratwurst\nG: Gyoza/ Jiaozi\nK: Koktel/ Cocktail\nL: Luncheon\nM: Madeira Red/ Mortadella\n"
           "P: Polony\nR: Ramen/ Rye\nS: Shogayaki, Sider/ Cider, Sorghum, Streaky"),
          # the first example is the amended manual's own: the first edition printed "Ramen | Carbonara Ramen"
          ("DILARANG DIBENARKAN", "Mortadella Beef Mortadella",
           "DILARANG | DIBENARKAN\nCarbonara | Beef Carbonara\nLuncheon meat | Chicken Luncheon Meat\nCocktail | Beef Sausage "
           "Cocktail\nPolony | Chicken Chilli Polony\nShogayaki | Beef Shogayaki\nGyoza | Chicken Gyoza\nMortadella | "
           "Beef Mortadella")],
    111: [("SIJIL HALAL", "bagi ramuan yang sama.",
           "BIL. | RAMUAN | NAMA PENGELUAR | SIJIL HALAL & TARIKH LUPUT | STATUS RAMUAN\n"
           "1. | Pure Sesame Oil | Syarikat ABC | JAKIM 22/6/2018 | RAMUAN SEDIA ADA (nyatakan nombor permohonan yang "
           "masih sah sijil "
           "yang menggunakan ramuan yang sama) *Jika ramuan yang sama digunakan dalam permohonan terdahulu atau "
           "mana-mana permohonan "
           "sedia ada yang telah dapat sijil halal.\n"
           "2. | Glucose Syrup | Syarikat DEF | JAHEAT 22/6/2018 | RAMUAN BAHARU *Jika ramuan ini tidak digunakan "
           "dalam permohonan "
           "terdahulu atau mana-mana permohonan sedia ada yang masih sah sijil halal.\n"
           "3. | Asam Jawa | Syarikat GHI | JAIS 22/6/2018 | TUKAR PENGELUAR *Jika pengeluar terdahulu ditukar dengan "
           "pengeluar baharu.\n"
           "5. | Gula Putih Bertapis | Syarikat JKL | JAIP 22/6/2018 | TAMBAH PENGELUAR *Jika pengeluar baharu "
           "ditambah bagi ramuan "
           "yang sama.")],
}

NAMES = """\
A: Absinthe, Aguardiente, Akvavit/ aquavit, Ale, Amontillado, Amaretto, Angostura, Anisette, Aperitif, Aperol, Applejack,
Appletini, Armagnac, Arrack, Awamori
B: Baa/ B'a, Baijiu, Bak Kut Teh, Bakon/ Bacon, Bahar, Barenfang/ Barenjager, Bellini, Benedictine, Bilibili, Bir/ Beer (Root
Beer), Bitters, Bloody Mary, Boukha, Boulervardier, Borovička, Brandi/ Brandy, Branntwein, Brennivín, Brem, Burbon/ Bourbon,
Burgundy, Burukutu
C: Cabernet Sauvignon, Cachaca, Calvados, Campari, Cauim, Cava DO, Cedratine, Chacolí, Chambord, Champagne, Char Siew/ Char Siu/
Chasu/ Cha Sio/ Chashao, Chartreuse, Chee Cheong Fun, Chica, Chimichurri, Chipolata, Chorizo, Choujiu, Claret, Cognac,
Cointreau, Coney Dog, Creme de menthe, Cynar
D: Daiquiri, Dunkel/ Dunkles, Dutch Gin
E: Erguotou, Eau-de-vie
F: Feni, Fino, Framboise, Frangelico
G: Galliano, Gaoliang, Genever, Gimlet, Gin, Ginebra, Ginjinha, Glayva, Gouqi jiu, Grand Marnier, Grappa, Guaro
H: Ham, Helles/ Hell, Himbeergeist, Horilka, Hot Dog, Huangjiu
J: Jägermeister, Jenever, Jiuqu
K: Kahlua, Kaoliang, Kinomol, Kirsch/ Kirchwasser, Korn
L: Lady in Red, Lager, Lakka/ Lakkalikööri, Lambrusco, Lihing, Likuor/ Liquor, Lillet, Loh Bak, Lyoner
M: Mai Tai, Makgeolli/ Makkoli, Malaga, Malvasia/ Malvazia, Maraschino, Margarita, Martini, Marc, Mastika, Mead, Merlot, Merisa/
Merissa, Meschkinnes, Metaxa, Mezcal, Mirin, Mojito, Moonshine, Muscadet/ Muscatel
N: Nasih, Negroni
O: Okolehao, Old Pal, Oloroso, Orujo, Ouzo
P: Palinka, Pastis, Patxaran, Peket, Pina Colada, Pinga, Pinot Noir, Pinyin, Pito, Pisco, Pommeau, Prosecco, Pulque
R: Raki/ Rakia, Rakomelo, Retsina, Ron Miel, Rou Gu Cha/ Ro Ku Cha, Rum
S: Sake, Sambuca, Samppanja, Sangria, Sassolino, Sazerac, Schnapps/ Schnaps, Scotch, Seco Herrerano, Shandi/ syandy, Shaojiu,
Shochu, Siew Bao, Singani, šljivovica, Soju, Sonti, Sotol, Spirit, Spritz Veneziano, Stout, Syeri/ Sherry, Southern Comfort
T: Tentura/ Tintura, Tequila, Tesguino, Thwon, Todi/ Toddy, Tokaji, Tongba, Törkölypálinka, Triple Sec, Tsikoudia/ Tsipouro,
Tsipouro, Tuak, Txakoli
U: Umeshu
V: Vermouth, Vin doux naturel, Vinho verde, Vinsanto, Vodka
W: Whiskey, Wine
X: Xifengji, Xa Xiu
Z: Zivania/ zivana"""


def norm(word: str) -> str:
    return re.sub(r"[^0-9a-z]", "", word.lower())


def words(text: str) -> list[str]:
    return [w for w in map(norm, text.split()) if len(w) > 2]


def read_ocr(path: str) -> dict[int, str]:
    out: dict[int, str] = {}
    for blk in re.split(r"=====PG ", open(path, encoding="utf-8").read())[1:]:
        head, text = blk.split("\n", 1)
        out[int(head)] = "\n".join(ln for ln in text.split("\n") if not HEAD.search(ln.strip()))
    return out


def lay_out(pdf: str, ocr: dict[int, str]) -> dict[int, str]:
    """The first edition's lines, each on the printed page of the amended manual where most of its words are."""
    old = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout.split("\f")
    lines: list[str] = []
    a: list[tuple[str, int]] = []
    for text in old[OLD_FIRST:]:
        for ln in text.split("\n"):
            s = " ".join(ln.split())
            if not s or re.fullmatch(r"\d{1,3}", s) or (HEAD.search(s) and len(s) < 110):
                continue
            lines.append(s)
            a += [(w, len(lines) - 1) for w in words(s)]
    b = [(w, p) for p, text in sorted(ocr.items()) if p >= 1 for w in words(text)]
    votes: dict[int, Counter[int]] = defaultdict(Counter)
    for i, j, n in difflib.SequenceMatcher(None, [x[0] for x in a], [x[0] for x in b], autojunk=False).get_matching_blocks():
        for k in range(n):
            votes[a[i + k][1]][b[j + k][1]] += 1
    pages: dict[int, list[str]] = defaultdict(list)
    cur = 1
    for i, s in enumerate(lines):
        if votes[i]:
            p = votes[i].most_common(1)[0][0]
            if cur <= p <= cur + 1:        # never back, and never two pages on a chance match
                cur = p
        pages[cur].append(s)
    return {p: "\n".join(v) for p, v in pages.items()}


def apply_edits(pages: dict[int, str]) -> None:
    for p, changes in EDITS.items():
        for was, now in changes:
            if pages[p].count(was) != 1:
                raise SystemExit(f"page {p}: found {pages[p].count(was)} times, not once: {was[:70]!r}")
            pages[p] = pages[p].replace(was, now)


def apply_tables(pages: dict[int, str]) -> None:
    for p, changes in TABLES.items():
        for first, last, rows in changes:
            lines = pages[p].split("\n")
            a = lines.index(first)
            if first == "Lembu, kerbau atau":                      # page 16: the table runs to the LAST such row
                b = len(lines) - 1 - lines[::-1].index(last)
            else:
                b = lines.index(last, a)
            pages[p] = "\n".join(lines[:a] + ([rows] if rows else []) + lines[b + 1:])
    pages[104] = by_letter(pages[104])


def by_letter(text: str) -> str:
    """Lampiran A (1): the five printed columns are read across by the text layer, which mixes the names that take two lines. The
    list is set out letter by letter; the names are the same 197 in both editions."""
    head, _, rest = text.partition("\nbawah.\n")
    note = rest[rest.index("Nota:"):]
    return f"{head}\nbawah.\n{NAMES}\n{note}"


def audit(pages: dict[int, str], ocr: dict[int, str]) -> list[str]:
    """Every run of words that is on one side only, page by page. OCR noise is in it; so is any change nobody typed in."""
    out = []
    for p in sorted(pages):
        x, y = words(pages[p]), words(ocr.get(p, ""))
        for tag, i, j, k, m in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
            if tag != "equal" and difflib.SequenceMatcher(None, "".join(x[i:j]), "".join(y[k:m])).ratio() < 0.8:
                out.append(f"hlm {p}: built [{' '.join(x[i:j])}] scan [{' '.join(y[k:m])}]")
    return out


def main() -> int:
    pdf, ocr_path, out = sys.argv[1:4]
    ocr = read_ocr(ocr_path)
    pages = lay_out(pdf, ocr)
    apply_edits(pages)
    apply_tables(pages)
    print("\n".join(audit(pages, ocr)))
    texts = [[p, f"HLM {p}\n{pages[p]}"] for p in sorted(pages)]
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(texts, fh, ensure_ascii=False, indent=0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
