"""25 Dec 2026, "Fix halal filter": 11 of the 201 halal answers read from the FAQ bank came through one_per_story, because every
one names MyHalal, SPHM and Sijil and the name-weighted rule (made for the news) read them as one story. A question is judged by its
title and its address, and it lends its names to nobody else's comparison."""
from __future__ import annotations

from semasa import autofill

A = "Pemohon SPHM mesti isi maklumat dalam MyHalal. Sijil dan dokumen kilang dimuat naik ke MyHalal sebelum audit JAKIM dibuat."


def faq(i, title, summary=A):
    return {"id": f"faq:{i}", "url": f"faq://{i}", "title": title, "summary": summary, "section": "faq", "domain": "halal_my"}


ROWS = [faq(1, "Berapa lama rekod latihan pekerja perlu disimpan di kilang?"),
        faq(2, "Siapa yang boleh dilantik sebagai Eksekutif Halal?"),
        faq(3, "Adakah pembungkusan terpakai diterima semasa audit pemantauan?")]


def test_halal_answers_that_share_names_are_separate_questions():
    used = autofill.story_profile("Bolehkah dapur sewa memohon SPHM?", A)
    assert autofill.same_story_profile(autofill.story_profile(ROWS[0]["title"], A), used), "the names match: the fault"
    assert autofill.one_per_story(ROWS, set(), [used]) == ROWS


def test_the_same_question_in_other_words_is_still_one():
    again = faq(9, "Rekod latihan pekerja kilang perlu disimpan berapa lama?")
    assert autofill.one_per_story([*ROWS, again]) == ROWS
    assert autofill.one_per_story([again], {autofill.story_key(ROWS[0]["title"])}) == []


def test_a_question_in_the_pool_does_not_drop_a_social_post():
    post = {"id": "t1", "url": "https://www.threads.com/@a/post/1", "title": "Peniaga keliru bila audit kilang ditangguhkan",
            "summary": "Pemohon SPHM kata dokumen dalam MyHalal sudah lengkap tetapi audit JAKIM belum dijalankan.",
            "section": "threads", "domain": "halal_my"}
    assert autofill.one_per_story([*ROWS, post]) == [*ROWS, post]
    twin = {**post, "id": "t2", "url": "https://www.threads.com/@b/post/2", "title": "Audit lambat, siapa perlu dihubungi?"}
    assert autofill.one_per_story([*ROWS, post, twin]) == [*ROWS, post], "two posts on one event are still one story"


def test_an_idea_made_from_a_question_leaves_no_names_behind():
    assert autofill.is_question_idea({"brief": {"faq_id": "q1"}, "source_url": None})
    assert autofill.is_question_idea({"brief": None, "source_url": "onedrive://x#3"})
    assert not autofill.is_question_idea({"brief": {"auto": True}, "source_url": "https://www.npra.gov.my/a"})


def test_an_faq_answer_and_the_halal_manual_take_turns():
    manual = [{"id": f"g{i}", "url": f"guide://mpphm#{i}", "title": f"MPPHM {i}", "section": "folder", "domain": "halal_my",
               "raw": {"guideline": True, "doc": "mpphm", "pages": [i]}} for i in range(1, 5)]
    got = [x["section"] for x in autofill.rank_candidates([*manual, *ROWS])]
    assert got[:5] == ["folder", "faq", "folder", "folder", "faq"]
