"""ws.regulab's own FAQ is never credited to a regulator (25 Dec 2026)."""
import re

import pytest

from semasa import faq_credit as fc
from semasa.ideas import FAQ_SOURCE

NAMES = r"NPRA|JAKIM|KKM|JAINJ|Kementerian Kesihatan"
OWN_IDEA = {"source_name": FAQ_SOURCE, "source_url": None, "source_summary": "Jawapan.", "brief": {"instrument_missing": True}}


@pytest.mark.parametrize("line, lang", [
    ("Menurut NPRA dalam soalan lazimnya, tempoh sah token ialah satu tahun.", "bm"),
    ("Post ni berpandukan soalan lazim NPRA.", "bm"),
    ("Dalam thread ni: 3 langkah yang FAQ NPRA sendiri sebut", "bm"),
    ("Sumber: NPRA (Soalan lazim)", "bm"),
    ("Rujukan: maklumat ni dari NPRA, dalam soalan lazim rasmi dia pasal pertukaran PIC.", "bm"),
    ("Kod ni rujukan rasmi JAKIM dalam soalan lazim pensijilan halal.", "bm"),
    ("Fakta ni daripada soalan lazim (FAQ) Kementerian Kesihatan Malaysia pasal Certificate of Free Sale.", "bm"),
    ("Sumber: JAINJ (Johor), jawapan Soalan Lazim (FAQ)", "bm"),
    ("Sumber: KKM, soalan lazim (FAQ)", "bm"),
    ("According to NPRA's FAQ, the token lasts one year.", "en"),
])
def test_every_way_a_caption_credited_a_regulator_is_turned_into_our_own(line, lang):
    out = fc.words(line, lang)
    assert "ws.regulab" in out and not re.search(NAMES, out), out
    assert fc.words(out, lang) == out                                         # a second pass changes nothing


def test_the_regulator_a_reader_deals_with_is_left_alone():
    for line in ("Hantar tiket baharu kepada helpdesk NPRA.", "JAKIM mungkin minta dokumen lain. Simpan salinan.",
                 "Korang kena maklumkan JAKIM/JAIN dulu.\n\n#NPRA #JAKIM"):
        assert fc.words(line) == line


def test_the_citation_keeps_a_named_instrument_and_loses_a_bare_regulator():
    assert fc.citation("NPRA, Soalan lazim (FAQ)") == fc.citation("JAKIM") == fc.citation("") == fc.OWN
    assert fc.citation("Soalan lazim (FAQ); Gulf Standardization Organization (GSO), GSO 1943:2024") \
        == "Gulf Standardization Organization (GSO), GSO 1943:2024"
    manual = "Manual Prosedur Pensijilan Halal Malaysia (Domestik) 2020 (Pindaan), 22(5)"
    assert fc.citation(manual) == manual


def test_linkedin_never_gets_the_ws_regulab_name():
    assert "regulab" not in fc.citation("NPRA", "linkedin") + fc.words("According to NPRA's FAQ, yes.", "en", "linkedin")


def test_only_an_own_answer_without_an_instrument_is_ours():
    assert fc.is_own(OWN_IDEA) and fc.is_own({**OWN_IDEA, "brief": None})
    assert not fc.is_own({**OWN_IDEA, "brief": {"instrument_missing": False}})
    assert not fc.is_own({**OWN_IDEA, "source_summary": "Jawapan.\n\nSumber: MPPHM 2020 Klausa 4"})
    assert not fc.is_own({**OWN_IDEA, "source_name": "NPRA", "source_url": "https://www.npra.gov.my/x"})


def test_slides_and_a_comic_script_are_covered_too():
    slides = [{"title": "T", "lead": "Menurut NPRA dalam soalan lazimnya, ya.", "points": ["FAQ NPRA sebut ini"], "n": 1}]
    out = fc.everywhere(slides)
    assert "NPRA" not in str(out) and out[0]["n"] == 1 and out[0]["title"] == "T"


def test_a_rewrite_of_an_own_faq_post_gets_the_credit():
    from semasa import ideas
    from tests.test_ideas import _store
    store = _store()
    store.tables[ideas.db.IDEAS] = [{"id": "i1", **OWN_IDEA}]
    assert ideas.own_faq_post(store, {"idea_id": "i1"}) and not ideas.own_faq_post(store, {"idea_id": None})


def test_a_new_post_from_an_own_faq_never_credits_the_regulator(monkeypatch):
    from semasa import ideas
    from tests.test_ideas import FakeLLM, _store
    store = _store()
    cap = "Token kini sah setahun.\n\nMenurut NPRA dalam soalan lazimnya, tempoh lama dah tak ada."
    llm = FakeLLM({"fit": True, "hook": "Token dah berubah", "hook_shape": 21, "domain": "kosmetik",
                   "citation": "NPRA, Soalan lazim (FAQ)", "text": {"bm": {"instagram": cap, "facebook": cap, "threads": cap}},
                   "visual_prompt": "token di meja", "alt": "token"})
    idea = {"id": "i1", "stream": "regulab", "source_title": "T", "created_by": "u", "make_media": "none", **OWN_IDEA}
    store.tables["semasa_ideas"].append({**idea, "status": "working"})
    ideas.process_idea(store, llm, idea, ideas.load_settings(store))
    post = store.tables["semasa_posts"][0]
    assert post["citation"] == fc.OWN and post["status"] == "draft"
    said = post["text"]["bm"]["facebook"]
    assert "Menurut soalan lazim (FAQ) ws.regulab" in said and "NPRA" not in said
    assert not [f for f in post["flags"] if f["hard"] and re.search("brand|url|website", f["msg"], re.I)]
