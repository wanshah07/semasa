# ruff: noqa: E501
"""Official guidelines (the DRGD first, then cosmetics, medical devices and halal) as banks of post sources, and the carousel a guideline post is drawn as (Wan, 4 Dec 2026: "make sure content DRGD start to
have, have slide with flow chart, have slide with numbering"). The text is cut from the document's own pages, never retyped; the
post carries a flow chart slide and a numbered slide; where the clause or page is not printed the writer leaves it out."""
from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakestore import FakeStore  # noqa: E402

from semasa import autofill, carousel, guidelines, ideas, watch  # noqa: E402
from semasa.config import LLMSettings  # noqa: E402
from semasa.llm import LLM  # noqa: E402

pytestmark = pytest.mark.storyline

HEAD = "Drug Registration Guidance Document (DRGD) Third Edition, 12th Revision July 2026 \nBahagian Regulatori Farmasi Negara (NPRA) \n Page {n} of 82 \n"


def _page(n, body):
    return (n, HEAD.format(n=n) + body)


PAGES = [
    _page(7, "TABLE OF CONTENTS\n5.1 Who Shall Apply for Product Registration .... 21\n5.2 Responsibilities of the Applicant .... 22"),
    _page(21, "4.3 Any person who wishes to manufacture.\n5. APPLICATION PROCEDURES\n5.1 Who Shall Apply for Product Registration\n"
              "a) The applicant must be a locally incorporated company.\n" + "b) A name must not reflect a disease.\n" * 20),
    _page(22, "c) The product owner shall authorize the PRH in writing.\n5.2 Responsibilities of the Applicant\n"
              "b) Failure to make payment within thirty (30) days from the date of approved screening shall result in rejection.\n"
              + "c) Another duty of the PRH.\n" * 20),
    _page(23, "5.3 How to Apply\na) Only web-based online submissions via the QUEST system shall be accepted.\n"
              + "b) Register for a QUEST membership.\n" * 20 + "SECTION B: PRODUCT REGISTRATION PROCESS\n"),
]


DRGD = guidelines.DRGD


def test_a_topic_is_the_documents_own_lines_between_two_of_its_headings_with_a_page_marker_where_each_page_begins():
    lines = guidelines.clean_lines(DRGD, PAGES)
    got = guidelines.excerpt_between(lines, r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities")
    assert got["clause"] == "5.1" and (got["first_page"], got["last_page"]) == (21, 22) and got["truncated"] is False
    text = got["text"]
    assert text.startswith("[hlm 21]\n5.1 Who Shall Apply for Product Registration\na) The applicant must be a locally incorporated")
    assert "\n[hlm 22]\nc) The product owner shall authorize" in text, "the marker sits where the page changes"
    assert "Drug Registration Guidance Document (DRGD)" not in text and "Page 21 of 82" not in text, "no running header or footer"
    assert "5.2 Responsibilities" not in text and "TABLE OF CONTENTS" not in text, "the contents page is not the body"


def test_the_printed_page_number_is_the_one_used_and_a_page_that_prints_none_keeps_its_place():
    pages = [(30, "5.1 Who Shall Apply\nline\n"), _page(31, "5.2 Responsibilities of the Applicant\nline")]
    assert sorted({p for p, _ in guidelines.clean_lines(DRGD, pages)}) == [30, 31]
    shifted = [(30, HEAD.format(n=29) + "5.1 Who Shall Apply\nx")]
    assert guidelines.clean_lines(DRGD, shifted)[0][0] == 29


def test_a_long_topic_is_cut_at_a_line_and_says_so_and_a_missing_heading_is_never_guessed():
    lines = guidelines.clean_lines(DRGD, PAGES)
    cut = guidelines.excerpt_between(lines, r"^5\.1\s+Who Shall Apply", r"^SECTION B", limit=400)
    assert cut["truncated"] is True and len(cut["text"]) <= 400 and cut["text"].endswith(("disease.", "PRH in writing."))
    assert guidelines.excerpt_between(lines, r"^9\.9\s+Nothing", r"^SECTION B") is None
    assert guidelines.excerpt_between(lines, r"^5\.1\s+Who Shall Apply", r"^12\.\s+Nothing") is None


def test_a_row_is_a_folder_row_with_the_address_the_citation_and_the_guideline_flag(monkeypatch):
    monkeypatch.setattr(DRGD, "topics", (("prh", "Siapa boleh memohon?", "kerana", r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities"),
                                         ("hilang", "Tiada", "x", r"^77\.", r"^78\."),
                                         ("nipis", "Pendek", "x", r"^5\.3\s+How to Apply", r"^SECTION B")))
    monkeypatch.setattr(guidelines, "MIN_CHARS", 200)
    found, missing = guidelines.rows(DRGD, PAGES)
    assert missing == ["hilang"], "a topic whose heading is not there is reported, and a long enough one is kept"
    row = found[0] if found[0]["raw"]["topic"] == "prh" else found[1]
    assert row["section"] == "folder" and row["url"] == "drgd://third-12th-2026#prh" and row["domain"] == "farmaseutikal"
    assert row["source"] == "NPRA · DRGD" and row["relevant"] is True and row["raw"]["guideline"] is True and row["raw"]["drgd"] is True
    assert row["raw"]["cite"].endswith("Seksyen 5.1, hlm 21 hingga 22") and row["raw"]["pages"] == [21, 22]
    assert row["raw"]["name"] == f"NPRA, {guidelines.DRGD_EDITION}"
    monkeypatch.setattr(guidelines, "MIN_CHARS", 100000)
    assert guidelines.rows(DRGD, PAGES)[0] == [], "a stretch shorter than MIN_CHARS is a pointer, not a post"


def test_the_sql_is_idempotent_quotes_nothing_by_hand_and_never_touches_dismissed(monkeypatch):
    monkeypatch.setattr(DRGD, "topics", (("prh", "Siapa boleh memohon?", "kerana", r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities"),))
    found, _ = guidelines.rows(DRGD, PAGES)
    found[0]["summary"] += "\nThe Authority's \"decision\" costs $5 and ends $d$ here."
    out = guidelines.sql(found, "a test")
    assert "on conflict (url) do update" in out and "dismissed" not in out
    assert out.count("insert into") == 1
    assert "$dx$" in out, "a text that holds the usual dollar tag gets another one, so nothing needs escaping"
    assert "The Authority's \"decision\" costs $5 and ends $d$ here." in out, "the document's own characters are written as they are"


def test_a_drgd_source_is_the_stored_excerpt_and_its_issuer_is_named_in_the_post():
    idea = {"source_url": "drgd://third-12th-2026#prh", "source_summary": "[hlm 21]\n5.1 Who Shall Apply", "source_title": "T"}
    src = ideas.stored_source(idea)
    assert src["ok"] is True and src["url"] is None and "[hlm 21]" in src["text"]
    assert "official guideline" in src["label"] and "[hlm N]" in src["label"]
    assert watch.is_issuer("NPRA · DRGD") is True and watch.is_issuer("OneDrive · Halal") is False
    other = ideas.stored_source({"source_url": "guide://cosmetic-2nd-2022#2-3", "source_summary": "[hlm 3]\n2.3 Submission", "source_title": "T",
                                 "source_name": "NPRA · Garis Panduan Kosmetik"})
    assert other["ok"] is True and "NPRA · Garis Panduan Kosmetik" in other["label"]
    assert all(watch.is_issuer(d.source) for d in guidelines.DOCS.values()), "every mined document's issuer is cited by name"


def _slides(*templates):
    return [{"title": f"S{i}", "points": ["Satu | a", "Dua | b", "Tiga | c"], **({"template": t} if t else {})}
            for i, t in enumerate(templates)]


def test_missing_names_the_forms_a_set_lacks_and_only_middle_slides_count():
    assert guidelines.missing(_slides("", "l_points", "l_points", "")) == []
    assert guidelines.missing(_slides("", "e_flow", "g_rows", "")) == [], "a post written with the Grid and ERA cards before 5 Dec 2026 is not asked again"
    assert guidelines.missing(_slides("", "l_points", "", "")) == ["numbered slide"]
    assert guidelines.missing(_slides("", "", "", "")) == ["flow chart", "numbered slide"]
    assert guidelines.missing(_slides("l_points", "", "", "l_points")) == ["flow chart", "numbered slide"], "a cover or a closing slide never counts"
    assert guidelines.missing([]) == ["flow chart", "numbered slide"] and guidelines.missing(None) == ["flow chart", "numbered slide"]
    bare = [{"title": "a"}, {"title": "b", "template": "l_points", "points": []}, {"title": "c"}]
    assert guidelines.missing(bare) == ["flow chart", "numbered slide"], "a slide with nothing to draw is not a chart"


def test_assign_names_the_form_on_a_slide_that_has_the_points_and_adds_no_word():
    before = _slides("", "", "", "")
    after, still = guidelines.assign(before)
    assert still == [] and [s.get("template") for s in after] == [None, "l_points", "l_points", None]
    three = guidelines.assign(_slides("", "", "", "", ""))[0]
    assert [s.get("template") for s in three] == [None, "l_points", "l_points", None, None], "two slides take the form, never a third"
    assert [{k: v for k, v in s.items() if k != "template"} for s in after] == before, "only a template was added"
    verse = [{"title": "c"}, {"title": "v", "ayat": "2:168", "points": ["a", "b"]}, {"title": "m", "points": ["a", "b"]}, {"title": "z"}]
    assert guidelines.assign(verse)[1] == ["numbered slide"], "a verse slide is never a chart, and with one candidate one form is left"
    five = [{"title": "c"}, {"title": "m", "points": list("abcde")}, {"title": "z"}]
    assert guidelines.assign(five)[1] == ["flow chart", "numbered slide"], "more than four points cannot be drawn as a chart"


def test_a_flow_chart_or_numbered_slide_is_never_folded_into_its_neighbour():
    flow = {"title": "Aliran", "template": "l_points", "points": ["a | 1", "b | 2"]}
    plain = {"title": "Biasa", "points": ["x"]}
    assert carousel.join(flow, plain) is None and carousel.join(plain, flow) is None
    assert carousel.join({"title": "A", "points": ["x"]}, plain) is not None


# ---- the writer ----------------------------------------------------------------------------------------------------------------
class Seq(LLM):
    def __init__(self, *answers):
        super().__init__(LLMSettings(provider="openai", api_key="k", base_url="https://x/v1", model="m", timeout=5))
        self.answers, self.seen = list(answers), []

    def chat_json(self, system, user, **kw):
        self.seen.append((system, user))
        return self.answers.pop(0) if self.answers else None


def _answer(slides):
    return {"fit": True, "hook": "Cara daftar produk ubat di NPRA", "hook_shape": None, "domain": "farmaseutikal",
            "citation": "NPRA, DRGD Third Edition, 12th Revision July 2026, Klausa 5.3, hlm 23",
            "text": {"bm": {"instagram": "NPRA terima permohonan melalui QUEST (Klausa 5.3, hlm 23). " * 3}}, "slides": slides}


COVER = {"title": "Cara daftar produk ubat", "points": []}
LAST = {"title": "Ringkasan", "points": ["QUEST sahaja"]}
FLOW = {"title": "Aliran", "template": "l_points", "points": ["Hantar | melalui QUEST (Klausa 5.3, hlm 23)", "Bayar | 30 hari (Klausa 5.2, hlm 22)",
                                                              "Nilai | oleh NPRA (Klausa 10, hlm 49)"]}
NUM = {"title": "Syarat", "template": "l_points", "points": ["PRH | syarikat tempatan (Klausa 5.1, hlm 21)", "Token | USB (Klausa 5.3, hlm 23)"]}
PLAIN = {"title": "Biasa", "points": ["Satu | a", "Dua | b", "Tiga | c"]}


def _run(llm, monkeypatch, brief=None):
    monkeypatch.setattr(ideas, "read_source", lambda url: {"ok": False, "why": "no link", "image": None})
    store = FakeStore(semasa_settings=[{"key": "brand", "value": {}}, {"key": "publishing", "value": {"enabled": False}}],
                      semasa_posts=[], media_generations=[], semasa_ideas=[])
    idea = {"id": "i1", "stream": "regulab", "source_title": "Bagaimana memohon?", "created_by": "u", "make_slides": True,
            "source_url": "drgd://third-12th-2026#quest", "source_name": "NPRA · DRGD", "source_summary": "[hlm 23]\n5.3 How to Apply",
            "brief": {"format": "carousel", "look": "metro", **(brief if brief is not None else {"guideline": True})}}
    store.tables["semasa_ideas"].append({**idea, "status": "working"})
    pid = ideas.process_idea(store, llm, idea, ideas.load_settings(store))
    return store, pid


@pytest.mark.usefixtures("any_look")
def test_a_drgd_idea_is_told_the_two_fixed_slides_and_a_set_that_has_both_is_kept_as_written(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, FLOW, NUM, LAST]))
    store, _ = _run(llm, monkeypatch)
    system, user = llm.seen[0]
    flat = " ".join(system.split())
    assert "e_flow" not in flat and "g_rows" not in flat, "no Grid or ERA card is asked for (Wan, 5 Dec 2026)"
    assert "GUIDELINE CAROUSEL" in flat and '"template": "l_points"' in flat and "joined by one line" in flat and "(Klausa <no>, hlm <no>)" in flat
    assert "[hlm N] marker" in " ".join(user.split()) or "[hlm 23]" in user, "the source reaches the writer with its page markers"
    assert len(llm.seen) == 1
    slides = store.tables["semasa_posts"][0]["slides"]
    assert [s.get("template") for s in slides] == [None, None, "l_points", "l_points", None]
    brief = store.tables["semasa_ideas"][0]["brief"]
    assert brief["guideline"] is True and "guideline_missing" not in brief
    job = store.tables["media_generations"][0]
    assert job["meta"]["look"] == "metro" and [s.get("template") for s in job["meta"]["slides"]].count("l_points") == 2


def test_a_set_without_the_forms_is_asked_once_and_the_better_answer_is_used(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, PLAIN, LAST]), _answer([COVER, PLAIN, FLOW, NUM, LAST]))
    store, _ = _run(llm, monkeypatch)
    assert len(llm.seen) == 2 and "DID NOT HAVE THE TWO FIXED SLIDES" in llm.seen[1][1] and "flow chart and numbered slide" in llm.seen[1][1]
    assert [s.get("template") for s in store.tables["semasa_posts"][0]["slides"]] == [None, None, "l_points", "l_points", None]


def test_when_the_second_answer_still_lacks_them_the_forms_go_on_slides_that_have_the_points_and_nothing_is_lost(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, PLAIN, LAST]), _answer([COVER, PLAIN, PLAIN, LAST]))
    store, _ = _run(llm, monkeypatch)
    slides = store.tables["semasa_posts"][0]["slides"]
    assert [s.get("template") for s in slides] == [None, "l_points", "l_points", None]
    assert "guideline_missing" not in store.tables["semasa_ideas"][0]["brief"]
    thin = _answer([COVER, {"title": "x", "points": ["only one"]}, LAST])
    store, _ = _run(Seq(thin, thin), monkeypatch)
    assert store.tables["semasa_ideas"][0]["brief"]["guideline_missing"] == ["flow chart", "numbered slide"], "what could not be placed is said"


def test_an_ordinary_idea_is_not_given_the_drgd_rules_or_asked_for_the_forms(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, LAST]))
    store, _ = _run(llm, monkeypatch, brief={})
    assert len(llm.seen) == 1 and "GUIDELINE CAROUSEL" not in llm.seen[0][0]
    assert "guideline" not in store.tables["semasa_ideas"][0]["brief"]


# ---- autofill ------------------------------------------------------------------------------------------------------------------
NOW = datetime(2026, 12, 5, 2, 0, tzinfo=UTC)
ROTA = ["farmaseutikal", "kosmetik", "halal_my", "makanan"]
BRAND = {"regulab": {"slots": ["08:00", "13:00", "21:00"], "schedule": {str(d): ROTA for d in range(7)}}, "linkedin": {"slots": ["06:00"]}}


def test_autofill_writes_a_drgd_row_as_a_line_map_carousel_with_the_drgd_flag():
    row = {"id": "w1", "section": "folder", "source": "NPRA · DRGD", "kind": "Garis panduan", "title": "Bagaimana memohon pendaftaran?",
           "url": "drgd://third-12th-2026#quest", "summary": "[hlm 23]\n5.3 How to Apply", "why": "kerana", "domain": "farmaseutikal",
           "relevant": True, "dismissed": False, "created_at": NOW.isoformat(), "published_at": None,
           "raw": {"guideline": True, "name": "NPRA, Garis Panduan Kosmetik", "topic": "quest", "cite": "DRGD, Seksyen 5.3, hlm 23"}}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[row], semasa_ideas=[], semasa_posts=[], semasa_log=[], semasa_settings=[])
    settings = {"brand": BRAND, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 3, "streams": ["regulab"], "min_drafts": 0,
                                             "history": False, "evergreen": False, "news": False, "focus": []}}
    autofill.run(store, settings, NOW)
    made = [m for m in store.tables["semasa_ideas"] if m["source_url"] == "drgd://third-12th-2026#quest"]
    assert len(made) == 1
    m = made[0]
    assert m["brief"]["guideline"] is True and m["brief"]["look"] == "metro" and m["brief"]["format"] == "carousel"
    assert m["brief"]["guideline_name"] == "NPRA, Garis Panduan Kosmetik"
    assert m["make_slides"] is True and m["domain"] == "farmaseutikal" and m["source_name"] == "NPRA · DRGD"
    assert "Rujukan dalam dokumen: DRGD, Seksyen 5.3, hlm 23" in m["source_summary"] and m["brief"]["focus"] == "drgd"


def test_a_drgd_row_on_a_single_card_slot_is_still_a_carousel_because_the_flow_and_numbered_slides_need_slides():
    row = {"id": "w1", "section": "folder", "source": "NPRA · DRGD", "kind": "Garis panduan", "title": "Bagaimana memohon pendaftaran?",
           "url": "drgd://third-12th-2026#quest", "summary": "[hlm 23]\n5.3 How to Apply", "why": "kerana", "domain": "farmaseutikal",
           "relevant": True, "dismissed": False, "created_at": NOW.isoformat(), "published_at": None, "raw": {"drgd": True}}
    brand = {"regulab": {**BRAND["regulab"], "slot_formats": {"08:00": "single", "13:00": "single", "21:00": "single"}},
             "linkedin": BRAND["linkedin"]}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[row], semasa_ideas=[], semasa_posts=[], semasa_log=[], semasa_settings=[])
    autofill.run(store, {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 3, "streams": ["regulab"],
                                                     "min_drafts": 0, "history": False, "evergreen": False, "news": False, "focus": []}}, NOW)
    made = [m for m in store.tables["semasa_ideas"] if m["source_url"] == "drgd://third-12th-2026#quest"]
    assert len(made) == 1 and made[0]["brief"]["format"] == "carousel" and made[0]["make_slides"] is True


def _guide_row(i, domain="farmaseutikal"):
    return {"id": f"g{i}", "section": "folder", "source": "NPRA · DRGD", "kind": "Garis panduan", "title": f"Seksyen {i}",
            "url": f"drgd://third-12th-2026#s{i}", "summary": "[hlm 23]\n5.3 How to Apply", "why": "kerana", "domain": domain,
            "relevant": True, "dismissed": False, "created_at": NOW.isoformat(), "published_at": None,
            "raw": {"guideline": True, "name": "NPRA, DRGD", "cite": f"DRGD, Seksyen {i}, hlm 23"}}


def _news_row(i):
    return {"id": f"n{i}", "section": "regulatory", "source": "NPRA", "title": f"Notis {i}", "url": f"https://npra.gov.my/{i}",
            "summary": "s", "domain": "farmaseutikal", "relevant": True, "dismissed": False, "created_at": NOW.isoformat()}


def test_a_comic_slot_explains_a_guideline_as_a_comic_and_the_other_slots_are_unchanged():
    # Wan, 6 Dec 2026: "tambah 2 slot untuk komik terangkan guideline macam carousel"
    brand = {"regulab": {**BRAND["regulab"], "slots": ["09:00", "13:00"], "slot_formats": {"09:00": "comic", "13:00": "carousel"}},
             "linkedin": BRAND["linkedin"]}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[_news_row(1), _news_row(2), _guide_row(1), _guide_row(2)], semasa_ideas=[],
                      semasa_posts=[], semasa_log=[], semasa_settings=[])
    autofill.run(store, {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 2, "streams": ["regulab"],
                                                     "min_drafts": 0, "history": False, "evergreen": False, "news": False, "focus": []}}, NOW)
    by = {m["brief"]["position"]["slot"]: m for m in store.tables["semasa_ideas"]}
    comic = by["09:00"]
    assert comic["source_url"].startswith("drgd://") and comic["brief"]["guideline"] is True, "the comic slot takes a guideline"
    assert comic["brief"]["format"] == "comic" and "make_slides" not in comic, "a comic, never a carousel, though it is a guideline"
    assert by["13:00"]["brief"]["format"] == "carousel", "the other slot is as before"
    assert ideas.format_of(comic) == "comic"
    assert autofill.slot_format(brand, "regulab", "09:00") == "comic" and autofill.auto_format("comic") == "comic"


def test_a_comic_slot_with_no_guideline_left_is_written_from_the_ordinary_pick_and_never_left_empty():
    brand = {"regulab": {**BRAND["regulab"], "slots": ["09:00"], "slot_formats": {"09:00": "comic"}}, "linkedin": BRAND["linkedin"]}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[_news_row(1)], semasa_ideas=[], semasa_posts=[], semasa_log=[],
                      semasa_settings=[])
    autofill.run(store, {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 2, "streams": ["regulab"],
                                                     "min_drafts": 0, "history": False, "evergreen": False, "news": False, "focus": []}}, NOW)
    made = store.tables["semasa_ideas"]
    assert len(made) == 1 and made[0]["brief"]["format"] == "comic" and "guideline" not in made[0]["brief"]


def test_a_guideline_comic_is_told_to_name_the_clause_and_the_page(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, LAST]))
    store, _ = _run(llm, monkeypatch, brief={"guideline": True, "guideline_name": "NPRA, DRGD", "format": "comic"})
    system, _ = llm.seen[0]
    flat = " ".join(system.split())
    assert "GUIDELINE COMIC" in flat and "Klausa 5.2, hlm 22" in flat and '"NPRA, DRGD"' in flat
    assert "e_flow" not in flat and "l_points" not in flat, "no slide rules: a comic has no slides"
    job = store.tables["media_generations"][0]
    assert job["meta"]["design"] == "comic" and "name the clause and page" in job["meta"]["brief"]


# ---- the engine for documents that are not curated -----------------------------------------------------------------------------
def _auto_doc(**kw):
    base = dict(id="t-auto", name="A Regulator, A Guideline (2026)", short="Garis", source="X · Garis", domain="kosmetik", lang="en",
                body=(1, 9), page_re=(r"A Guideline\s*\n\s*(\d+)\s*\n",), drop=(r"^\s*A Guideline\s*$", r"^\s*\d{1,3}\s*$"), cut=2)
    return guidelines.Doc(**{**base, **kw})


def _p(n, body):
    return (n, f"A Guideline\n{n}\n{body}")


BODY = [
    _p(1, "1. INTRODUCTION\nThis guideline covers X.\n" + "More about the scope of X and what it asks. " * 10 + "\n2.1 Who applies\n" + "The holder applies. " * 12),
    _p(2, "2.2 Duties\n" + "The holder keeps records. " * 40 + "\n2.3 Fees\n" + "Fees are paid in full. " * 8 + "\n2.4 Language\n" + "English or Malay. " * 8 + "\n"
          "No. Category Time\n7 Natural products 100 days\n8 Health supplements 120 days\n3 A row of the table 90 days\n5. A stray numbered line in a list\n"),
    _p(3, "3.1 Recall\n" + "A recall is reported at once. " * 30 + "\nSECTION 4: ANNEX MATERIAL\nA table that must not be read as 3.1.\n"),
]


def test_headings_are_taken_only_when_they_run_in_order_so_a_table_row_or_a_list_item_is_never_a_section():
    doc = _auto_doc()
    lines = guidelines.clean_lines(doc, BODY)
    found = [(".".join(map(str, n)), t) for _, n, t in guidelines.headings(doc, lines)]
    assert [n for n, _ in found] == ["1", "2.1", "2.2", "2.3", "2.4", "3.1"], found
    assert "Natural products 100 days" not in " ".join(t for _, t in found), "a table row with a number is not a heading"
    assert "A row of the table 90 days" not in " ".join(t for _, t in found), "a top-level heading is \"3.\", never a bare \"3\" in a table"


def test_short_sections_are_joined_to_their_neighbours_in_the_same_top_level_section_until_they_are_long_enough(monkeypatch):
    doc = _auto_doc(bounds=r"^SECTION \d+\s*:")
    topics = guidelines.auto_topics(doc, guidelines.clean_lines(doc, BODY))
    labels = [t["clause"] for t in topics]
    assert labels == ["1", "2.1–2.2", "2.3–2.4", "3.1"], labels
    joined = next(t for t in topics if t["clause"].startswith("2.3"))
    assert "2.3 Fees" in joined["text"] and "2.4 Language" in joined["text"]
    assert all(t["clause"].split("–")[0].split(".")[0] == t["clause"].split("–")[-1].split(".")[0] for t in topics), "never across a section"
    assert topics[-1]["title"].startswith("Garis 3.1: Recall") and topics[2]["title"] == "Garis 2.3–2.4: Fees; Language"
    assert "A table that must not be read as 3.1" not in topics[-1]["text"], "a SECTION line ends the section before it"
    page_of = {t["clause"]: (t["first_page"], t["last_page"]) for t in topics}
    assert page_of["1"][0] == 1 and page_of["3.1"][0] == 3 and page_of["2.1–2.2"] == (1, 2)


def test_an_auto_row_carries_its_document_in_the_address_the_name_and_a_cite_with_the_clause_and_pages():
    doc = _auto_doc(bounds=r"^SECTION \d+\s*:")
    found, missing = guidelines.rows(doc, BODY)
    assert missing == [] and found
    r = found[0]
    assert r["url"] == "guide://t-auto#1" and r["source"] == "X · Garis" and r["domain"] == "kosmetik"
    assert r["raw"]["doc"] == "t-auto" and r["raw"]["name"] == doc.name and r["raw"]["guideline"] is True and "drgd" not in r["raw"]
    assert r["raw"]["cite"] == "A Regulator, A Guideline (2026), Seksyen 1, hlm 1"
    assert r["title"] == "Garis 1: INTRODUCTION" and r["why"] is None


def test_a_curated_document_looks_after_its_anchor_so_a_heading_that_is_also_a_definition_is_not_mistaken():
    pages = [(1, "A Guideline\n1\n4. TERMS\n(3) Executive\nA person who is responsible.\n5. GENERAL\n(3) Executive\n" + "The executive does X. " * 40
              + "\n(4) Committee\nA committee.\n")]
    doc = _auto_doc(anchor=r"^5\.\s+GENERAL", topics=(("exec", "MHMS, 5(3): Executive", "", r"^\(3\)\s+Executive", r"^\(4\)\s+Committee", "5(3)"),))
    found, missing = guidelines.rows(doc, pages)
    assert missing == [] and len(found) == 1
    assert "The executive does X" in found[0]["summary"] and "A person who is responsible" not in found[0]["summary"]
    assert found[0]["raw"]["clause"] == "5(3)" and found[0]["raw"]["cite"].endswith("Seksyen 5(3), hlm 1")
    gone = _auto_doc(anchor=r"^9\.\s+NOWHERE", topics=doc.topics)
    assert guidelines.rows(gone, pages)[1] == ["exec"], "an anchor that is not in the text finds nothing, and says so"


def test_every_registered_document_is_well_formed_and_its_page_patterns_read_a_printed_number():
    sources = [d.source for d in guidelines.DOCS.values()]
    assert len(set(sources)) == len(sources) and len(set(guidelines.DOCS)) == len(guidelines.DOCS)
    import re
    for d in guidelines.DOCS.values():
        assert d.domain in ideas.DOMAINS and d.lang in ("en", "ms") and d.body[0] <= d.body[1]
        for pat in (*d.page_re, *d.drop, d.heading, d.bounds or "x", d.anchor or "x", *(t[3] for t in d.topics), *(t[4] for t in d.topics)):
            re.compile(pat)
        assert d.url.format(topic="t").startswith(d.scheme + "://") and (d.scheme == "drgd") == (d.id == "third-12th-2026")
    assert guidelines.printed_page(guidelines.DOCS["mda-gd-0070-2e-2025"], 9, "MDA/GD/0070 \n \n 4 \n \nGUIDE") == 4
    assert guidelines.printed_page(guidelines.DOCS["mhms-2020"], 9, "Sistem Pengurusan Halal Malaysia 2020 \n \n7 \n \n(d)") == 7
    assert guidelines.printed_page(guidelines.DOCS["cos-annex-i-part-7"], 3,
                                   "Guidelines for Control of Cosmetic Products in Malaysia – Second Edition \nAnnex I, Part 7 – August 2022 \n2 \n \nc)") == 2
    assert guidelines.printed_page(guidelines.DOCS["cosmetic-2nd-2022"], 14,
                                   "Guidelines for Control of Cosmetic Products in Malaysia-Second Edition \nNational Pharmaceutical Regulatory Agency (NPRA) \n2 \nSECTION") == 2
    assert guidelines.printed_page(guidelines.DOCS["mhms-2020"], 12, "no number here") == 12


def test_the_annex_parts_take_only_capitalised_numbers_as_headings_and_the_claims_diagram_is_left_out():
    part8 = guidelines.DOCS["cos-annex-i-part-8"]
    pages = [(1, "Guidelines for Control of Cosmetic Products in Malaysia – Second Edition \nAnnex I, Part 8 – August 2022 \n1 \n"
                 "1. INTRODUCTION\n" + "The claim is judged. " * 40 + "\n2. DECISION PROCESS\n" + "Step text. " * 80 + "\nProduct\nProposition\n"
                 "3. Is the product intended\n4. Is the product presented as\n")]
    found, _ = guidelines.rows(part8, pages)
    assert [r["raw"]["clause"] for r in found] == ["1", "2"]
    assert "Is the product presented" not in found[1]["summary"] and "Proposition" not in found[1]["summary"]


# ---- the shipped file and its loader ----------------------------------------------------------------------------------------------
BANK = Path(__file__).resolve().parents[2] / "rules" / "guidelines_bank.json"


def test_the_shipped_bank_is_well_formed_every_row_has_its_pages_its_cite_and_a_known_document():
    import json
    data = json.loads(BANK.read_text(encoding="utf-8"))
    rows = data["rows"]
    urls = [r["url"] for r in rows]
    assert len(rows) >= 100 and len(set(urls)) == len(urls), "an address is used once"
    seen_docs = set()
    for r in rows:
        raw = r["raw"]
        doc = guidelines.DOCS[raw["doc"]]
        seen_docs.add(doc.id)
        assert r["section"] == "folder" and r["source"] == doc.source and r["domain"] == doc.domain and r["relevant"] is True
        assert r["url"].startswith(f"{doc.scheme}://{doc.id}#") and raw["guideline"] is True and raw["name"] == doc.name
        assert raw["cite"].startswith(doc.name) and raw["pages"][0] <= raw["pages"][1]
        text = r["summary"]
        assert text.startswith("[hlm ") and len(text) <= 4000, r["url"]
        kept = f"{text} (Rujukan dalam dokumen: {raw['cite']})"
        assert len(kept) <= autofill.SUMMARY_MAX, "the idea keeps the whole topic AND its reference line: " + r["url"]
        marks = [int(x) for x in __import__("re").findall(r"^\[hlm (\d+)\]$", text, flags=__import__("re").M)]
        assert marks and marks == sorted(marks) and (marks[0], marks[-1]) == (raw["pages"][0], raw["pages"][1]), r["url"]
    assert seen_docs == set(guidelines.DOCS), "every registered document has rows in the file"
    assert sum(1 for r in rows if r["raw"]["doc"] == "third-12th-2026") == 13


def test_load_upserts_by_address_in_chunks_sending_only_the_file_columns(tmp_path):
    rows = [{"url": f"guide://x#{i}", "title": f"T{i}", "section": "folder", "summary": "s", "raw": {"guideline": True, "doc": "x"}}
            for i in range(23)]
    path = tmp_path / "b.json"
    guidelines.write_json(rows, str(path))
    store = FakeStore(semasa_watch=[], semasa_ideas=[])
    seen = []
    real = store.table

    def table(name):
        q = real(name)
        up = q.upsert

        def upsert(payload, on_conflict=None, **kw):
            seen.append((len(payload), on_conflict, set(payload[0])))
            return up(payload, on_conflict=on_conflict, **kw)
        q.upsert = upsert
        return q
    store.table = table
    assert guidelines.load(store, str(path)) == (23, 0, 0)
    assert [n for n, _, _ in seen] == [10, 10, 3] and all(c == "url" for _, c, _ in seen)
    assert all("dismissed" not in cols and "created_at" not in cols for _, _, cols in seen), "a dismissed row stays dismissed"


def test_load_retires_the_rows_of_an_earlier_cut_and_touches_nothing_else(tmp_path):
    # 5 Dec 2026: a document read again was cut at other pages; the old cut's rows would stay beside the new ones
    def row(url, doc="x", **kw):
        return {"url": url, "section": "folder", "title": url, "summary": "s", "dismissed": False,
                "raw": {"guideline": True, "doc": doc}, **kw}
    path = tmp_path / "b.json"
    guidelines.write_json([row("guide://x#a-p1"), row("guide://x#a-p4")], str(path))
    own = {"url": "onedrive://sudut-1", "section": "folder", "title": "Sudut Wan", "raw": {}, "dismissed": False}
    news = {"url": "guide://x#a-p9", "section": "regulatory", "title": "not the bank", "raw": {"guideline": True, "doc": "x"}}
    store = FakeStore(semasa_watch=[row("guide://x#a-p1"), row("guide://x#a-p3"), row("guide://x#a-p6"), row("guide://y#a-p1", doc="y"),
                                    own, news],
                      semasa_ideas=[{"id": "i1", "source_url": "guide://x#a-p6"}])
    assert guidelines.load(store, str(path)) == (2, 1, 1)
    left = {r["url"]: r for r in store.tables["semasa_watch"]}
    assert "guide://x#a-p3" not in left, "an old cut nobody used is deleted"
    assert left["guide://x#a-p6"]["dismissed"] is True, "an old cut an idea was made from is kept, and dismissed"
    assert left["guide://x#a-p1"]["dismissed"] is False and "guide://x#a-p4" in left
    assert left["guide://y#a-p1"]["dismissed"] is False, "a document the file does not hold is not judged"
    assert left["onedrive://sudut-1"]["dismissed"] is False and "guide://x#a-p9" in left, "Wan's own angles and other sections are not touched"
    assert guidelines.load(store, str(path)) == (2, 0, 0), "running it again retires nothing more"


def test_a_table_heading_is_carried_only_into_a_topic_that_begins_inside_a_wide_table():
    head = "No. | Category | Processing fee (RM) | Total (RM)"
    lines = [(3, "2. FEES"), (3, head), (3, "1. | Pharmaceutical | 1,000.00 | 4,000.00"), (4, "2. | Generic | 1,000.00 | 2,200.00"),
             (4, "After the table."), (5, "3. | Natural | 500.00 | 1,200.00")]
    assert guidelines.table_head(lines, 3) == ["[table continued from the previous page; its heading row:]", head]
    assert guidelines.table_head(lines, 3, lang="ms")[0].startswith("[jadual bersambung")
    assert guidelines.table_head(lines, 2) == [], "the same page: nothing is carried"
    assert guidelines.table_head(lines, 5) == [], "the line before is prose: the table begins here"
    again = lines[:3] + [(4, head), (4, "2. | Generic | 1,000.00 | 2,200.00")]
    assert guidelines.table_head(again, 3) == [], "a page that prints the heading again needs none"
    two = [(1, "Appendix 9 | Fees"), (1, "Appendix 22 | Educational Materials"), (2, "Appendix 23 | Patient Dispensing Pack")]
    assert guidelines.table_head(two, 2) == [], "two columns are a list: its first row is a row, not a heading"
    other = [(1, "a | b | c | d"), (1, "1 | 2 | 3 | 4"), (2, "FORMULA | – | –")]
    assert guidelines.table_head(other, 2) == [], "another table begins at the top of the page"
    levels = [(1, "No. | Type | Validity Period | –"), (1, "No. | Type | 1 year (RM) | 2 years (RM)"), (1, "1. | Main | 260 | 290"),
              (2, "2. | Supplementary | 245 | 275")]
    assert guidelines.table_head(levels, 3)[1:] == [levels[0][1], levels[1][1]], "a two-level heading is carried whole"
    long = [(1, "No. | " + "x" * 400 + " | y"), (1, "1. | a | b"), (2, "2. | c | d")]
    assert len(guidelines.table_head(long, 2)[1]) == guidelines.HEAD_MAX


def test_a_row_that_runs_over_a_page_break_is_given_the_row_that_names_it():
    head = "NO. | SPECIFIC LABELLING REQUIREMENTS (SUBSTANCE SPECIFIC)"
    lines = [(80, head), (80, "79. | DOMPERIDONE The following statement shall be included"), (80, "– | INDICATIONS relief of nausea"),
             (81, head), (81, "– | CONTRAINDICATIONS QT-prolonging drugs"), (81, "80. | DONEPEZIL warning")]
    part, extra = guidelines.row_begun(lines, 3, lines[3:])
    assert part[0] == (81, head) and part[2] == lines[4] and part[3] == lines[5]
    assert part[1] == (81, '[the row below continues from the previous page, where it began: "79. | DOMPERIDONE The following '
                           'statement shall be included"]')
    assert extra == len(part[1][1]) + 1
    assert guidelines.row_begun(lines, 1, lines[1:3]) == (lines[1:3], 0), "the row begins on this page"
    own = [(1, "8. | earlier"), (2, "9. | named here"), (2, "– | its second part")]
    assert guidelines.row_begun(own, 1, own[1:]) == (own[1:], 0), "a row named on this page is not given the one before it"
    named = [(1, head), (1, "5. | i. Fluoride | a. hygiene | COSMETIC"), (1, "5. | (as above) | c. seal | DEVICE"),
             (2, head), (2, "– | – | d. desensitizing | DEVICE")]
    assert '"5. | i. Fluoride | a. hygiene | COSMETIC"' in guidelines.row_begun(named, 3, named[3:])[0][1][1], "past the row named only (as above)"
    prose = [(1, "Some prose."), (2, "– | a cell with no name")]
    assert guidelines.row_begun(prose, 1, prose[1:]) == (prose[1:], 0), "no table on the page before: nothing to quote"
    only = [(1, head), (1, "– | x"), (2, head), (2, "– | y")]
    assert guidelines.row_begun(only, 2, only[2:]) == (only[2:], 0), "never the heading as the row that names it"
    far = [(1, head), (1, "9. | " + "z" * 400), (2, "– | tail")]
    assert len(guidelines.row_begun(far, 2, far[2:], lang="ms")[0][0][1]) < 300 and "bersambung" in guidelines.row_begun(far, 2, far[2:], lang="ms")[0][0][1]


def test_the_bank_holds_the_table_figures_with_their_rows_and_no_mirrored_text():
    rows = {r["url"]: r["summary"] for r in __import__("json").loads((Path(__file__).resolve().parents[2] / "rules" / "guidelines_bank.json").read_text(encoding="utf-8"))["rows"]}
    fees = rows["guide://drgd-app-9#a-p1"]
    assert "1. | Main User – New, Replacement, Change of Authorized Person (Certificate + USB Token) | 260 | 290" in fees
    assert "4. | Natural products with traditional claim | 500.00 | 700.00 | 1,200.00" in fees
    low = rows["guide://fsq-pelabelan-2023#lampiran-5-p110"]
    # the four figures the PDF's text layer does not hold (page 111: 0.06g, 0.04g, 0.005g twice), read from the page image
    assert "Natrium | Rendah | 0.12g bagi setiap 100g (pepejal) atau 0.06g bagi setiap 100ml (cecair)" in low
    assert "Natrium | Sangat rendah | 0.04g bagi setiap 100g (pepejal) atau 0.02g bagi setiap 100ml (cecair)" in low
    assert "Natrium | Bebas | 0.005g bagi setiap 100g (pepejal) atau 0.005g bagi setiap 100ml (cecair)" in low
    fn = rows["guide://fsq-pelabelan-2023#lampiran-8-p114"]
    assert "Iodin | Iodin penting bagi pembentukan hormon tiroid. | 22.5 µg bagi setiap 100 g (pepejal) 11.25 µg bagi setiap 100 ml (cecair)" in fn
    food = " ".join(t for u, t in rows.items() if "fsq-pelabelan-2023" in u)
    assert "Senna : tidak melebihi 0.5g bagi" in food and "g5.0" not in food and "ihibelem" not in food, "page 175 was mirrored"
    assert not [w for w in ("sukgnubmem", "nakitnaggnem", "naatakrep", "esortxedylop") if w in food]
    assert "Vitamin C 1,750 miligram" in rows["guide://fsq-pelabelan-2023#akuan-4-p104"]
    assert len(rows) == 684


def test_a_numbered_sentence_after_the_last_heading_of_an_annex_part_is_not_a_section():
    part7 = guidelines.DOCS["cos-annex-i-part-7"]
    head = "Guidelines for Control of Cosmetic Products in Malaysia – Second Edition \nAnnex I, Part 7 – August 2022 \n1 \n"
    pages = [(1, head + "1. OBJECTIVE\n" + "Labelling is required. " * 30 + "\n2. SCOPE AND DEFINITION\n" + "It covers products. " * 30
                  + "\n3. LABELLING\n" + "The label states the name. " * 30 + "\n4. The information on the label shall be in Bahasa Malaysia or English\n"
                  + "More about language. " * 30)]
    found, _ = guidelines.rows(part7, pages)
    assert [r["raw"]["clause"] for r in found] == ["1", "2", "3"]
    assert "More about language" in found[2]["summary"], "the sentence stays inside section 3"


# ---- a section of a guideline is not a news story (5 Dec 2026) -------------------------------------------------------------------
LONG = ("The PRH shall submit through the QUEST system to NPRA as the Authority requires under the CDCR 1984 for the product "
        "registration, with payment and documents as the Drug Control Authority decides. ")


def _grow(i, topic, title):
    return {"id": f"g{i}", "section": "folder", "source": "NPRA · DRGD", "title": title, "url": f"drgd://third-12th-2026#{topic}",
            "summary": f"[hlm {i}]\n" + LONG * 6, "domain": "farmaseutikal", "raw": {"guideline": True}}


def test_two_sections_of_one_guideline_are_two_posts_not_one_story():
    a, b = _grow(1, "prh", "Siapa yang boleh memohon pendaftaran produk ubat di NPRA?"), _grow(2, "quest", "Bagaimana memohon pendaftaran produk ubat?")
    assert autofill.same_story_profile(autofill.story_profile(a["title"], a["summary"]), autofill.story_profile(b["title"], b["summary"])), \
        "by the news rule these two read as one story: that is the trap"
    assert [r["id"] for r in autofill.one_per_story([a, b])] == ["g1", "g2"]


def test_a_used_guideline_section_does_not_spend_the_other_sections_or_the_regulators_news():
    used = {"id": "i1", "source_title": "Siapa yang boleh memohon pendaftaran produk ubat di NPRA?", "source_summary": "[hlm 21]\n" + LONG * 6,
            "source_url": "drgd://third-12th-2026#prh", "created_at": NOW.isoformat(), "brief": {}}
    other = _grow(2, "quest", "Bagaimana memohon pendaftaran produk ubat dan bagaimana bayar yurannya?")
    news = {"id": "n1", "section": "regulatory", "source": "NPRA", "title": "NPRA batalkan pendaftaran produk Xylo Capsule",
            "url": "https://npra.gov.my/x", "summary": "The Drug Control Authority cancelled the product registration; the PRH was told through the "
            "QUEST system as the CDCR 1984 requires.", "domain": "farmaseutikal", "raw": {}}
    store = FakeStore(semasa_ideas=[used], semasa_motions=[])
    profiles, stories = autofill.used_profiles(store, now=NOW), autofill.used_stories(store, now=NOW)
    assert profiles == [] and stories == set(), "a guideline idea is not counted among the stories written lately"
    assert [r["id"] for r in autofill.one_per_story([other, news], stories, profiles)] == ["g2", "n1"]
    plain = FakeStore(semasa_ideas=[{**used, "source_url": "https://npra.gov.my/notice"}], semasa_motions=[])
    assert autofill.used_profiles(plain, now=NOW) and autofill.used_stories(plain, now=NOW), "an ordinary idea still counts"


def test_the_guideline_documents_take_turns_and_alternate_with_wans_own_angles():
    def g(doc, page, n):
        return {"id": f"{doc}{page}", "section": "folder", "url": f"guide://{doc}#p{page}", "title": f"{doc} {page}",
                "created_at": f"2026-12-05T00:00:0{n}+00:00", "raw": {"guideline": True, "doc": doc, "pages": [page, page]}}
    own = [{"id": f"o{i}", "section": "folder", "url": f"onedrive://f#{i}", "title": f"sudut {i}", "raw": {},
            "created_at": f"2026-11-0{i + 1}T00:00:00+00:00"} for i in range(2)]
    notice = {"id": "n", "section": "regulatory", "url": "https://npra.gov.my/n", "title": "Notis", "raw": {}, "created_at": "2026-10-01T00:00:00+00:00"}
    pool = [g("b", 9, 1), g("a", 12, 2), g("a", 3, 3), g("b", 2, 4), g("a", 7, 5), *own, notice]
    got = [x["id"] for x in autofill.rank_candidates(pool)]
    assert got[0] == "n", "a regulator's notice still comes before the whole bank"
    assert got[1:] == ["o1", "a3", "o0", "b2", "a7", "b9", "a12"], got


def test_a_paged_document_is_cut_into_topics_of_whole_pages_and_the_pages_own_number_is_not_text():
    doc = _auto_doc(page_re=(), own_number=True, drop=(), body=(1, 9),
                    chapters=(("bab", "Bab 3", "Akuan", 2, 5), ("lain", "Bab 4", "Lain", 6, 6)))
    pages = [(1, "1\nKandungan\n"), (2, "2\n" + "Baris dua. " * 200), (3, "Tajuk tiga\n3\n" + "Baris tiga. " * 200),
             (4, "4\n" + "Baris empat. " * 30), (5, "5\n14\n" + "Baris lima. " * 30), (6, "6\n" + "Baris enam. " * 60)]
    found, missing = guidelines.rows(doc, pages)
    assert missing == []
    got = [(r["raw"]["topic"], r["raw"]["pages"], r["raw"]["clause"]) for r in found]
    assert got == [("bab-p2", [2, 2], "Bab 3"), ("bab-p3", [3, 5], "Bab 3"), ("lain-p6", [6, 6], "Bab 4")], got
    second = found[1]["summary"]
    assert second.startswith("[hlm 3]\nTajuk tiga\nBaris tiga.") and "\n[hlm 4]\nBaris empat." in second and "\n[hlm 5]\n14\nBaris lima." in second
    assert "\n3\n" not in second and "\n4\n" not in second, "the page's own number is dropped; another number (14) is the document's text"
    assert found[1]["title"] == "Garis: Akuan (hlm 3–5)" and found[1]["raw"]["cite"].endswith("Seksyen Bab 3, hlm 3 hingga 5")
    assert "Kandungan" not in found[0]["summary"], "a page outside every chapter is not mined"


# ---------------------------------------------------------------------- what the audit of 5 Dec 2026 found
def test_a_flow_chart_or_a_numbered_slide_is_never_halved_and_takes_three_points():
    from semasa import carousel
    four = ["Satu | a", "Dua | b", "Tiga | c", "Empat | d"]
    for t in ("e_flow", "g_rows", "l_points"):
        slide = {"title": "Langkah", "template": t, "points": four}
        assert carousel.split_full([slide]) == [slide], "a second card would number steps 3 and 4 as 1 and 2"
    assert len(carousel.split_full([{"title": "Langkah", "points": four}])) == 2, "an ordinary crowded slide is still shared"
    assert guidelines.MAX_STEPS == 3
    rules = " ".join(guidelines.slides_rules("regulab", "DRGD").split())
    assert rules.count("EXACTLY 3") == 2, "both fixed slides are asked for three points: four is where a card was read as full"
    crowded = [{"title": "c"}, {"title": "m", "points": four}, {"title": "z"}]
    assert guidelines.assign(crowded)[1] == ["flow chart", "numbered slide"], "four points are not named a chart"


def test_a_cut_excerpt_ends_on_a_sentence_and_its_last_page_is_the_last_one_kept():
    lines = [(1, "The holder shall keep records."), (1, "Each record is kept for five years."), (2, "A recall is started by the"),
             (2, "holder within the time set."), (3, "never reached")]
    whole = guidelines.excerpt(lines, 0, len(lines), limit=4000)
    assert whole["truncated"] is False and whole["last_page"] == 3 and whole["text"].endswith("never reached")
    cut = guidelines.excerpt(lines, 0, len(lines), limit=118)
    assert cut["truncated"] is True and "started by the" not in cut["text"], cut["text"]
    assert cut["text"].endswith("Each record is kept for five years.") and cut["last_page"] == 1, "page 2 is not cited: nothing of it is kept"
    table = [(1, "Column A   Column B"), (1, "x" * 40), (1, "y" * 40), (2, "z" * 40)]
    raw = guidelines.excerpt(table, 0, len(table), limit=125)
    assert raw["truncated"] is True and raw["text"].endswith("y" * 40), "with no sentence end near the cut, the line cut stands"
    early = [(1, "Short."), (1, "a" * 50), (1, "b" * 50), (1, "c" * 50)]
    assert guidelines.excerpt(early, 0, 4, limit=130)["text"].endswith("b" * 50), "a sentence end that would throw most of it away is not used"


@pytest.mark.usefixtures("any_look")
def test_what_the_idea_was_made_for_stays_on_it_after_the_draft(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, FLOW, NUM, LAST]))
    store, _ = _run(llm, monkeypatch, brief={"guideline": True, "guideline_name": "DRGD", "history_date": "2026-12-07", "faq_id": "f9",
                                             "extra_date": "2026-12-07", "hook_retry": 1})
    brief = store.tables["semasa_ideas"][0]["brief"]
    assert brief["guideline_name"] == "DRGD" and brief["history_date"] == "2026-12-07" and brief["extra_date"] == "2026-12-07" and brief["faq_id"] == "f9"
    assert "hook_retry" not in brief, "a key that steers one write is not carried"
    assert brief["guideline"] is True and brief["look"] == "metro" and brief["format"] == "carousel"


@pytest.mark.parametrize("kind,domain,want", [("nasihat", None, None), ("sirah", None, None), ("nasihat", "halal_my", "halal_my"),
                                               (None, None, "farmaseutikal")])
def test_a_reminder_or_a_history_post_is_not_filed_under_the_domain_the_writer_guessed(monkeypatch, kind, domain, want):
    monkeypatch.setattr(ideas, "read_source", lambda url: {"ok": False, "why": "no link", "image": None})
    store = FakeStore(semasa_settings=[{"key": "brand", "value": {}}, {"key": "publishing", "value": {"enabled": False}}],
                      semasa_posts=[], media_generations=[], semasa_ideas=[])
    idea = {"id": "i1", "stream": "regulab", "source_title": "T", "created_by": "u", "make_media": "none", "source_summary": "x " * 80,
            "brief": {"extra_kind": kind} if kind else {}, **({"domain": domain} if domain else {})}
    store.tables["semasa_ideas"].append({**idea, "status": "working"})
    ideas.process_idea(store, Seq(_answer([])), idea, ideas.load_settings(store))
    assert store.tables["semasa_posts"][0]["domain"] == want


def test_a_comic_carousel_slot_asks_for_a_carousel_with_a_comic_first_and_takes_a_guideline():
    # Wan, 7 Dec 2026: "komik pun boleh jadi permulaan carousel ... start dengan cover page sama macam carousel lain"
    brand = {"regulab": {**BRAND["regulab"], "slots": ["09:00"], "slot_formats": {"09:00": "comic_carousel"}}, "linkedin": BRAND["linkedin"]}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[_news_row(1), _guide_row(1)], semasa_ideas=[], semasa_posts=[],
                      semasa_log=[], semasa_settings=[])
    autofill.run(store, {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 2, "streams": ["regulab"],
                                                     "min_drafts": 0, "history": False, "evergreen": False, "news": False, "focus": []}}, NOW)
    made = store.tables["semasa_ideas"][0]
    assert made["source_url"].startswith("drgd://"), "a guideline first, as a comic slot does"
    assert made["brief"]["format"] == "carousel" and made["brief"]["comic_first"] is True
    assert made["brief"]["slot_format"] == "comic_carousel" and ideas.format_of(made) == "carousel"


@pytest.mark.usefixtures("any_look")
def test_a_comic_first_carousel_makes_its_comic_page_a_separate_job_the_carousel_waits_for(monkeypatch):
    llm = Seq(_answer([COVER, FLOW, NUM, LAST]))
    store, pid = _run(llm, monkeypatch, brief={"guideline": True, "guideline_name": "NPRA, DRGD", "comic_first": True})
    jobs = store.tables["media_generations"]
    comic = next(j for j in jobs if j["meta"].get("design") == "comic")
    slides_job = next(j for j in jobs if j["meta"].get("design") != "comic")
    assert comic["meta"]["carousel_page"] is True, "never attached to the post by itself"
    assert slides_job["meta"]["comic_page_job"] == comic["id"], "the carousel waits for its comic"
    assert "GUIDELINE COMIC" in " ".join(llm.seen[0][0].split()), "the caption carries the clause and the page"
    plain, _ = _run(Seq(_answer([COVER, FLOW, NUM, LAST])), monkeypatch)
    assert all("comic_page_job" not in j["meta"] and j["meta"].get("design") != "comic" for j in plain.tables["media_generations"])


def _doc_row(doc, i):
    return {**_guide_row(i), "id": f"{doc}-{i}", "url": f"guide://{doc}#p{i}", "title": f"{doc} page {i}"}


def test_a_document_with_two_rejected_pages_is_blocked_whole_whatever_he_approved_and_one_rejection_is_not():
    """Wan, 8 Dec 2026: "block whole source for rejected posts". DRGD Appendix 22 was rejected on four different pages under four
    headlines; the KKM labelling guideline is rejected ten times and approved forty-four."""
    ideas_rows, posts = [], []
    for doc, bad, good in (("drgd-app-22", 4, 2), ("fsq-pelabelan-2023", 10, 44), ("drgd-app-34", 1, 0)):
        for n in range(bad + good):
            iid = f"{doc}-i{n}"
            ideas_rows.append({"id": iid, "source_url": f"guide://{doc}#old{n}"})
            posts.append({"idea_id": iid, "status": "rejected" if n < bad else "approved"})
    store = FakeStore(semasa_posts=posts, semasa_ideas=ideas_rows, semasa_settings=[])
    assert autofill.rejected_docs(store) == {"drgd-app-22", "fsq-pelabelan-2023"}, "two rejections block it, 44 approvals or not"
    assert autofill.doc_of("guide://drgd-app-22#a-p17") == "drgd-app-22" and autofill.doc_of("https://npra.gov.my/x") == ""
    store.tables["semasa_settings"].append(
        {"key": "autofill", "value": {"unblock_docs": ["fsq-pelabelan-2023"], "block_docs": ["cos-x"]}})
    assert autofill.rejected_docs(store) == {"drgd-app-22", "cos-x"}, "Wan can lift one and add one"
    assert autofill.rejected_docs(FakeStore(semasa_posts=[], semasa_ideas=[], semasa_settings=[])) == set()


def test_autofill_skips_every_page_of_a_blocked_document_and_writes_from_another():
    slots = ["09:00", "13:00", "19:00"]
    brand = {"regulab": {**BRAND["regulab"], "slots": slots, "slot_formats": {s: "carousel" for s in slots}},
             "linkedin": BRAND["linkedin"]}
    rows = [_doc_row("drgd-app-22", 1), _doc_row("drgd-app-22", 2), _doc_row("cos-annex-i-part-6", 1)]
    cfg = {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 3, "streams": ["regulab"], "min_drafts": 0,
                                        "history": False, "evergreen": False, "news": False, "focus": []}}

    def written(history):
        store = FakeStore(isu_semasa_trends=[], semasa_watch=[dict(r) for r in rows], semasa_log=[], semasa_settings=[],
                          semasa_ideas=[{"id": f"old{n}", "source_url": f"guide://drgd-app-22#old{n}", "status": "drafted"}
                                        for n in range(2)],
                          semasa_posts=history)
        autofill.run(store, cfg, NOW)
        return sorted(m["source_url"] for m in store.tables["semasa_ideas"] if not m["id"].startswith("old"))
    assert len(written([])) == 3, "no rejection: all three pages are written"
    assert len(written([{"idea_id": "old0", "status": "rejected"}])) == 3, "one rejected page does not block the document"
    only = written([{"idea_id": "old0", "status": "rejected"}, {"idea_id": "old1", "status": "rejected"}])
    assert only == ["guide://cos-annex-i-part-6#p1"], only


def test_a_comic_carousel_from_a_guideline_is_a_two_page_case_study_and_a_plain_one_is_one_page():
    brand = {"regulab": {**BRAND["regulab"], "slots": ["09:00", "13:00"], "slot_formats": {"09:00": "comic_carousel", "13:00": "comic_carousel"}},
             "linkedin": BRAND["linkedin"]}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[_guide_row(1), _news_row(1)], semasa_ideas=[], semasa_posts=[],
                      semasa_log=[], semasa_settings=[])
    autofill.run(store, {"brand": brand, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 2, "streams": ["regulab"],
                                                     "min_drafts": 0, "history": False, "evergreen": False, "news": False, "focus": []}}, NOW)
    by = {m["source_url"].split("://")[0]: m for m in store.tables["semasa_ideas"]}
    guide = by["drgd"]
    assert guide["brief"]["comic_pages"] == autofill.COMIC_STORY_PAGES == 2 and guide["brief"]["case_study"] is True
    other = next(m for m in store.tables["semasa_ideas"] if m is not guide)
    assert "comic_pages" not in other["brief"] and "case_study" not in other["brief"]


def test_a_comic_first_idea_with_two_pages_makes_two_linked_comic_jobs_and_a_case_study_brief(monkeypatch):
    llm = Seq(_answer([COVER, FLOW, NUM, LAST]))
    store, pid = _run(llm, monkeypatch, brief={"guideline": True, "guideline_name": "NPRA, DRGD", "comic_first": True,
                                                "comic_pages": 2, "case_study": True})
    jobs = store.tables["media_generations"]
    comics = [j for j in jobs if j["meta"].get("design") == "comic"]
    carousel = next(j for j in jobs if j["meta"].get("design") != "comic")
    assert [c["meta"]["comic"]["page"] for c in comics] == [1, 2] and all(c["meta"]["comic"]["pages"] == 2 for c in comics)
    assert comics[1]["meta"]["comic"]["story_job"] == comics[0]["id"] and "story_job" not in comics[0]["meta"]["comic"]
    assert carousel["meta"]["comic_page_jobs"] == [c["id"] for c in comics]
    assert all(c["meta"]["carousel_page"] is True and "A CASE STUDY" in c["meta"]["brief"] for c in comics)


@pytest.mark.usefixtures("any_look")
def test_every_house_style_carousel_opens_with_a_comic_and_draws_charts_only_when_needed(monkeypatch):
    # Wan, 17 Dec 2026: "tambah komik page 2, dan flowchart (create soalan dan tindakan sendiri dari context), tambah heatmap
    # (create sendiri jadual 3 jalur)"
    for look in ideas.HOUSE_LOOKS:
        llm = Seq(_answer([COVER, FLOW, NUM, LAST]))
        store, _ = _run(llm, monkeypatch, brief={"look": look})
        jobs = store.tables["media_generations"]
        comic = [j for j in jobs if j["meta"].get("design") == "comic"]
        carousel = next(j for j in jobs if j["meta"].get("design") != "comic")
        assert len(comic) == 1 and comic[0]["meta"]["carousel_page"] is True, look
        assert carousel["meta"]["comic_page_job"] == comic[0]["id"], look
        flat = " ".join(llm.seen[0][0].split())
        # Wan, 22 Dec 2026: "for flowchart, heatmap appear when needed"
        assert "HEATMAP, ONLY WHEN THE STORY NEEDS ONE" in flat and "FLOW CHART, ONLY WHEN THE STORY NEEDS ONE" in flat, look
        assert "BAHASA MUDAH" in flat and "TECHNICAL TERMS IN THEIR ORIGINAL FORM" in flat, look     # Wan, 17 Dec 2026
    own, _ = _run(Seq(_answer([COVER, FLOW, NUM, LAST])), monkeypatch, brief={"look": "classic"})
    assert not any(j["meta"].get("design") == "comic" for j in own.tables["media_generations"]), "Semasa's own looks: no comic"


# ---- JAKIM's halal manual as amended (in force 1 April 2026) ------------------------------------------------------------------------
def _mpphm_rows():
    import json
    return {r["url"].split("#")[1]: r for r in json.loads(BANK.read_text(encoding="utf-8"))["rows"]
            if r["raw"]["doc"] == "mpphm-2020-pindaan-2026"}


def _flat(row):
    return " ".join(row["summary"].split())


def test_the_halal_manual_in_the_bank_is_the_amended_one_not_the_2020_text():
    """Every changed clause, word for word as Pekeliling 1/2026 prints it; and the 2020 wording it replaced is gone everywhere."""
    rows = _mpphm_rows()
    assert set(rows) == {t[0] for t in guidelines.DOCS["mpphm-2020-pindaan-2026"].topics}, "every topic was found and kept"
    for topic, words in (
        ("pemakaian", "Standard ISO/IEC, OIC/SMIIC atau mana-mana standard lain"),
        ("label", "bagi pasaran Malaysia hendaklah menggunakan Bahasa Melayu dan/ atau Bahasa Inggeris"),
        ("simpan", "Kontrak bagi kawalan halal hendaklah diwujudkan sekiranya penyimpanan"),
        ("angkut", "Kontrak bagi kawalan halal hendaklah diwujudkan sekiranya pengangkutan"),
        ("latihan", "hendaklah terhad kepada latihan secara dalaman (in-house training) bagi kakitangan syarikat sahaja"),
        ("rekod", "rekod berkaitan aduan pensijilan tersedia apabila diminta"),
        ("skim-premis-katering", "Minimum dua (2) orang pekerja Muslim warganegara dan berjawatan tetap"),
        ("skim-gunaan", "MS2738:2023 Halal Consumable Goods: General Requirements"),
        ("ncr-serius", "perpindahan atau penutupan sepenuhnya operasi premis tanpa makluman"),
        ("sijil-guna", "(6) Pemegang SPHM hendaklah membuat salinan lengkap SPHM"),
        ("sampel", "makmal yang diakreditasi di bawah ISO/IEC 17025"),
        ("isphm", "(a) Audit segera: Proses segera"),
        ("nama-iringan", "DILARANG | DIBENARKAN Carbonara | Beef Carbonara"),
    ):
        assert words in _flat(rows[topic]), topic
    every = " ".join(_flat(r) for r in rows.values())
    for gone in ("terjemahannya dalam mana-mana bahasa lain", "Makmal-makmal Panel Halal", "Fast track", "Kelulusan segera",
                 "Perjanjian Pensijilan Halal Malaysia", "MS 2594:2015", "Ramen | Carbonara Ramen", "organisasi atau individu yang berdaftar"):
        assert gone not in every, gone
    assert all(r["raw"]["cite"].startswith("JAKIM, Manual Prosedur") and "1 April 2026, Klausa " in r["raw"]["cite"]
               and not r["raw"]["truncated"] for r in rows.values())
    assert rows["label"]["raw"]["cite"].endswith("Klausa 17(6), hlm 22 hingga 23")


def test_the_halal_fee_tables_keep_each_fee_on_its_own_row():
    rows = _mpphm_rows()
    for row in ("Mikro | Nilai perolehan tahunan kurang daripada RM300,000.00 | 100", "Besar | Nilai perolehan tahunan melebihi RM50 Juta | 1,000",
                "Lain-lain Negara | 10,000"):
        assert row in rows["fi-produk"]["summary"], row
    assert "Besar | Nilai perolehan tahunan melebihi RM5 Juta | 700" in rows["fi-premis"]["summary"]
    assert "Sederhana | Kambing, biri-biri atau rusa | 500 – 700 ekor | 400" in rows["fi-lain"]["summary"]


def test_the_manual_builder_refuses_a_change_whose_old_words_are_not_there_once(monkeypatch):
    """An edit that no longer matches must stop the build: a silent miss would publish the 2020 rule as the 2026 one."""
    import importlib.util
    path = BANK.parents[1] / "backend" / "tools" / "guideline_pdf" / "build_mpphm.py"
    spec = importlib.util.spec_from_file_location("build_mpphm", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(tool, "EDITS", {1: [("old rule", "new rule")]})
    pages = {1: "the old rule"}
    tool.apply_edits(pages)
    assert pages == {1: "the new rule"}
    for text in ("nothing here", "old rule and old rule"):
        with pytest.raises(SystemExit):
            tool.apply_edits({1: text})
    assert tool.audit({5: "label in Malay only"}, {5: "label in Malay and English"}) == ["hlm 5: built [only] scan [and english]"]
