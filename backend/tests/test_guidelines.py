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
        assert text.startswith("[hlm ") and len(text) <= guidelines.MAX_CHARS + 200, r["url"]
        marks = [int(x) for x in __import__("re").findall(r"^\[hlm (\d+)\]$", text, flags=__import__("re").M)]
        assert marks and marks == sorted(marks) and (marks[0], marks[-1]) == (raw["pages"][0], raw["pages"][1]), r["url"]
    assert seen_docs == set(guidelines.DOCS), "every registered document has rows in the file"
    assert sum(1 for r in rows if r["raw"]["doc"] == "third-12th-2026") == 13


def test_load_upserts_by_address_in_chunks_sending_only_the_file_columns(tmp_path):
    rows = [{"url": f"guide://x#{i}", "title": f"T{i}", "section": "folder", "summary": "s", "raw": {}} for i in range(23)]
    path = tmp_path / "b.json"
    guidelines.write_json(rows, str(path))
    seen = []

    class Table:
        def upsert(self, payload, on_conflict=None):
            seen.append((len(payload), on_conflict, set(payload[0])))
            return self

        def execute(self):
            return self

    class Store:
        def table(self, name):
            assert name == "semasa_watch"
            return Table()

    assert guidelines.load(Store(), str(path)) == 23
    assert [n for n, _, _ in seen] == [10, 10, 3] and all(c == "url" for _, c, _ in seen)
    assert all("dismissed" not in cols and "created_at" not in cols for _, _, cols in seen), "a dismissed row stays dismissed"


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
