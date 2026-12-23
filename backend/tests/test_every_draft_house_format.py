"""Wan, 22 Dec 2026: "Make sure all draft use the format"."""

import pytest

from semasa import canva_render as cr
from semasa import ideas, my_designs, rerender


def deck(*bodies, **kw):
    return [{"title": "Boleh jual ke?", "points": []}, *[{"title": f"Tajuk {i}", "lead": b, "points": []}
                                                         for i, b in enumerate(bodies, 1)], {"title": "Tutup", "points": []}]


def plan(slides, **kw):
    return cr.plan(slides, look="teal", eyebrow="KOSMETIK", citation="NPRA", sumber=False, inserted=1, appended=1, strict=False)


LONG = " ".join(["Produk kosmetik kena notifikasi dulu sebelum dijual di Malaysia."] * 8)


@pytest.mark.parametrize("look", ["journal", "classic", "metro", "threads", "", None])
@pytest.mark.parametrize("fmt", ["carousel", "poster", "card"])
def test_a_regulab_idea_is_always_drawn_in_the_house_format(look, fmt):
    idea = {"stream": "regulab", "brief": {"look": look, "format": fmt}}
    assert ideas.look_of(idea) == "teal"
    assert my_designs.for_idea(None, idea) == ("teal", None)


def test_another_version_of_a_draft_keeps_the_look_it_was_asked_in():
    assert ideas.look_of({"stream": "regulab", "brief": {"look": "neon", "from_post": "p1"}}) == "neon"


def test_linkedin_keeps_the_look_it_names():
    assert ideas.look_of({"stream": "linkedin", "brief": {"look": "journal", "format": "carousel"}}) == "journal"


def test_the_house_writer_gets_one_set_of_page_rules():
    rules = ideas.house_slides_rules(ideas.SLIDES_RULES["regulab"])
    assert '3 to 4 "points"' not in rules and "at most 8 words" not in rules
    for kept in ("SLIDES WANTED", "The last slide is the takeaway", "AYAT AL-QURAN", "never on the cover"):
        assert kept in rules


def test_a_long_paragraph_runs_on_to_a_second_page_and_loses_nothing():
    p = plan(deck(LONG, "Pendek je."))
    cr.fit(p, None)
    n = len(p.pages) - 1
    assert n > 2 and " ".join(p.text[f"p{i}_body"] for i in range(1, n)) == LONG and p.text[f"p{n}_body"] == "Pendek je."
    assert [p.text[f"p{i}_num"] for i in range(1, n + 1)] == [f"{i:02d}" for i in range(1, n + 1)]
    assert p.text["p1_title"] == p.text["p2_title"] and cr.over_long(p) == {}
    # cover, comic, the pages, follow card
    assert [p.text[f"{k}_pager"] for k in p.pages] == [f"{i:02d} / {n + 3:02d}" for i in (1, *range(3, n + 3))]


def test_a_set_past_the_template_is_left_for_another_try():
    with pytest.raises(cr.Skip):
        cr.fit(plan(deck(*[LONG] * 4)), None)


def test_a_table_that_is_not_three_by_three_becomes_a_page():
    s = deck("Ayat.")
    s.insert(2, {"title": "Beza status", "points": ["Perkara | Tahun 2025 | Tahun 2026", "Hydroquinone | Boleh | Tidak"]})
    s[2]["points"] += ["Tretinoin | Tidak | Tidak", "Niacinamide | Boleh | Boleh"]
    p = plan(s)
    assert "heat" not in p.pages and "Hydroquinone: tahun 2025 Boleh, tahun 2026 Tidak." in p.text["p2_body"]


def test_the_shortener_is_told_why_its_answer_was_refused():
    asked = []

    class LLM:
        configured = True

        def chat_json(self, system, user, **kw):
            import json
            asked.append(json.loads(user)["fields"]["cover_title"])
            assert kw["max_tokens"] >= 6000
            return {"fields": {"cover_title": "Perubahan besar untuk semua pengeluar kosmetik tahun ni" if len(asked) == 1
                               else "Had baharu untuk semua pengeluar kosmetik mula 2027"}}

    long = "Had baharu yang mesti dipatuhi oleh semua pengeluar dan pengimport kosmetik mula 2027"
    p = plan([{"title": long, "points": []}, *deck("Ayat.")[1:]])
    cr.fit(p, LLM())
    assert p.text["cover_title"] == "Had baharu untuk semua pengeluar kosmetik mula 2027"
    assert "refused" not in asked[0] and asked[1]["refused"]["why"] == "these figures must stay: 2027"


def test_a_draft_that_missed_the_format_is_tried_again_a_few_times(monkeypatch):
    rows = [{"post": {"id": "p1", "hook": "h"}, "media": {"id": "m1", "meta": {"canva_fallback": "too long", "canva_tries": 1}}},
            {"post": {"id": "p2", "hook": "h"}, "media": {"id": "m2", "meta": {"canva_fallback": "too long", "canva_tries": 4}}},
            {"post": {"id": "p3", "hook": "h"}, "media": {"id": "m3", "meta": {"look": "journal"}}}]
    seen = []
    monkeypatch.setattr(rerender, "canva_candidates", lambda store, only=None: rows)
    monkeypatch.setattr(cr, "ready", lambda store: True)
    monkeypatch.setattr(rerender, "redraw_canva", lambda store, m, s, llm: seen.append(m) or "done")
    assert rerender.retry_missed(None, settings=object(), llm=object()) == {"done": 1, "failed": 0}
    assert [(m["id"], m["meta"]["canva_tries"]) for m in seen] == [("m1", 2)]
