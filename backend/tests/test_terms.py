"""Technical terms in English (Wan, 23 Dec 2026: "ujian tampal > patch test")."""

import json
import re
from pathlib import Path

import pytest

from semasa import compliance, terms


@pytest.mark.parametrize(
    "malay,english",
    [
        ("Kajian ujian tampal 21,397 pesakit", "Kajian patch test 21,397 pesakit"),
        ("Radikal bebas rosakkan sel.", "Free radical rosakkan sel."),
        ("UJIAN TAMPAL KULIT", "PATCH TEST"),
        ("dermatitis sentuhan alergi dan dermatitis sentuhan", "allergic contact dermatitis dan contact dermatitis"),
        ("Buat patch test (ujian tampal) dulu", "Buat patch test dulu"),
        ("Enzim α-amilase", "Enzyme α-amylase"),
        ("Plumbum dan kadmium", "Lead dan cadmium"),
        ("monosakarida dan disakarida", "monosaccharide dan disaccharide"),
        ("Bahan pengawet dalam krim", "Preservative dalam krim"),
    ],
)
def test_a_term_is_written_in_english_and_the_sentence_stays_malay(malay, english):
    assert terms.english(malay) == english


@pytest.mark.parametrize(
    "same",
    [
        'Ikut garis panduan "Senarai Bahan Pengawet Dibenarkan".',
        "#radikalbebas #pengawet",
        "Sumber: Senarai pengawet NPRA",
        "https://x.my/ujian-tampal",
        "Notifikasi kosmetik dan sijil halal",
        "Jerawat, kulit dan vitamin",
        "minyak wangi",
        "",
    ],
)
def test_a_quoted_title_a_tag_the_source_line_and_official_words_are_left(same):
    assert terms.english(same) == same


def test_a_slides_words_change_and_its_style_does_not():
    got = terms.slides(
        [
            {
                "title": "Apa itu *ujian tampal*?",
                "points": ["Pengawet | 0.5%"],
                "layout": "table",
                "foot": "Definisi: ujian tampal = x",
            }
        ]
    )
    assert got == [
        {
            "title": "Apa itu *patch test*?",
            "points": ["Preservative | 0.5%"],
            "layout": "table",
            "foot": "Definisi: patch test = x",
        }
    ]


def test_an_english_caption_is_not_touched():
    assert terms.captions({"en": {"linkedin": "enzim"}}, "en") == {"en": {"linkedin": "enzim"}}


def test_the_scan_names_exactly_the_terms_of_the_list():
    rules = json.loads((Path(__file__).resolve().parents[2] / "rules" / "compliance.json").read_text(encoding="utf-8"))
    rx = next(r for r in rules["soft"] if "patch test, not ujian tampal" in r["label"])["re"]
    assert set(re.sub(r"^\\b\(|\)\\b$", "", rx).split("|")) == set(terms.table())
    assert "ujian tampal" in compliance.ORIGINAL_TERMS


def test_no_english_form_is_itself_on_the_list():
    assert not [v for v in terms.table().values() if terms.left(v)]


def test_the_caption_under_a_picture_and_the_glossary_note_are_english_too():
    from semasa import illustrated

    kept = {"k": {"url": "u", "label": "Logam berat lebih"}, "c": {"url": "u", "label": ""}, "x": None}
    assert terms.art(kept) == {"k": {"url": "u", "label": "Heavy metal lebih"}, "c": {"url": "u", "label": ""}, "x": None}
    assert terms.art(None) == {} and terms.left(terms.labels(kept)) == ["logam berat"]
    assert illustrated.safe_label("EFSA menilai enzim", "regulab", "bm") == "EFSA menilai enzyme"
    raw = json.loads((Path(__file__).resolve().parents[2] / "rules" / "glossary.json").read_text(encoding="utf-8"))
    entries = raw["terms"]
    assert entries and [e["id"] for e in entries if terms.english(e["bm"]) != e["bm"]] == []


@pytest.mark.parametrize("face", ["DISPLAY", "BODY", "BODY_BOLD", "CONTENT"])
def test_no_letter_is_left_blank_on_the_artwork(face):
    """23 Dec 2026: the title face has no alpha, so a cover read "EFSA semak enzyme -amilase"."""
    from semasa import comic, slides

    font = slides._font(getattr(slides, face), 60)
    blank = bytes(font.getmask("\uffff"))
    said = "α-amylase 5 μg β-carotene γ H₂O"
    rows = [r.text for ln in slides.wrap(said, font, 4000) for r in ln.runs]
    assert " ".join(rows) == comic._rows(said, font, 4000)[0]
    assert [c for c in "".join(rows) if bytes(font.getmask(c)) == blank] == []
    assert rows[0] == ("alpha-amylase" if face == "DISPLAY" else "α-amylase"), "Lora has no Greek, Open Sans does"
