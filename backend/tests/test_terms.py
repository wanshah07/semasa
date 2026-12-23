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
