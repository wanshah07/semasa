# ruff: noqa: E501
"""The DRGD as a bank of post sources, and the carousel a DRGD post is drawn as (Wan, 4 Dec 2026: "make sure content DRGD start to
have, have slide with flow chart, have slide with numbering"). The text is cut from the document's own pages, never retyped; the
post carries a flow chart slide and a numbered slide; where the clause or page is not printed the writer leaves it out."""
from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakestore import FakeStore  # noqa: E402

from semasa import autofill, carousel, drgd, ideas, watch  # noqa: E402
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


def test_a_topic_is_the_documents_own_lines_between_two_of_its_headings_with_a_page_marker_where_each_page_begins():
    lines = drgd.clean_lines(PAGES)
    got = drgd.excerpt(lines, r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities")
    assert got["clause"] == "5.1" and (got["first_page"], got["last_page"]) == (21, 22) and got["truncated"] is False
    text = got["text"]
    assert text.startswith("[hlm 21]\n5.1 Who Shall Apply for Product Registration\na) The applicant must be a locally incorporated")
    assert "\n[hlm 22]\nc) The product owner shall authorize" in text, "the marker sits where the page changes"
    assert "Drug Registration Guidance Document (DRGD)" not in text and "Page 21 of 82" not in text, "no running header or footer"
    assert "5.2 Responsibilities" not in text and "TABLE OF CONTENTS" not in text, "the contents page is not the body"


def test_the_printed_page_number_is_the_one_used_and_a_page_that_prints_none_keeps_its_place():
    pages = [(30, "5.1 Who Shall Apply\nline\n"), _page(31, "5.2 Responsibilities of the Applicant\nline")]
    assert sorted({p for p, _ in drgd.clean_lines(pages)}) == [30, 31]
    shifted = [(30, HEAD.format(n=29) + "5.1 Who Shall Apply\nx")]
    assert drgd.clean_lines(shifted)[0][0] == 29


def test_a_long_topic_is_cut_at_a_line_and_says_so_and_a_missing_heading_is_never_guessed():
    lines = drgd.clean_lines(PAGES)
    cut = drgd.excerpt(lines, r"^5\.1\s+Who Shall Apply", r"^SECTION B", limit=400)
    assert cut["truncated"] is True and len(cut["text"]) <= 400 and cut["text"].endswith(("disease.", "PRH in writing."))
    assert drgd.excerpt(lines, r"^9\.9\s+Nothing", r"^SECTION B") is None
    assert drgd.excerpt(lines, r"^5\.1\s+Who Shall Apply", r"^12\.\s+Nothing") is None


def test_a_row_is_a_folder_row_with_the_address_the_citation_and_the_drgd_flag(monkeypatch):
    monkeypatch.setattr(drgd, "TOPICS", [("prh", "Siapa boleh memohon?", "kerana", r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities"),
                                         ("hilang", "Tiada", "x", r"^77\.", r"^78\."),
                                         ("nipis", "Pendek", "x", r"^5\.3\s+How to Apply", r"^SECTION B")])
    monkeypatch.setattr(drgd, "MIN_CHARS", 200)
    found, missing = drgd.rows(PAGES)
    assert missing == ["hilang"], "a topic whose heading is not there is reported, and a long enough one is kept"
    row = found[0] if found[0]["raw"]["topic"] == "prh" else found[1]
    assert row["section"] == "folder" and row["url"] == "drgd://third-12th-2026#prh" and row["domain"] == "farmaseutikal"
    assert row["source"] == "NPRA · DRGD" and row["relevant"] is True and row["raw"]["drgd"] is True
    assert row["raw"]["cite"].endswith("Seksyen 5.1, hlm 21 hingga 22") and row["raw"]["pages"] == [21, 22]
    monkeypatch.setattr(drgd, "MIN_CHARS", 100000)
    assert drgd.rows(PAGES)[0] == [], "a stretch shorter than MIN_CHARS is a pointer, not a post"


def test_the_sql_is_idempotent_quotes_nothing_by_hand_and_never_touches_dismissed(monkeypatch):
    monkeypatch.setattr(drgd, "TOPICS", [("prh", "Siapa boleh memohon?", "kerana", r"^5\.1\s+Who Shall Apply", r"^5\.2\s+Responsibilities")])
    found, _ = drgd.rows(PAGES)
    found[0]["summary"] += "\nThe Authority's \"decision\" costs $5 and ends $d$ here."
    out = drgd.sql(found)
    assert "on conflict (url) do update" in out and "dismissed" not in out
    assert out.count("insert into") == 1
    assert "$dx$" in out, "a text that holds the usual dollar tag gets another one, so nothing needs escaping"
    assert "The Authority's \"decision\" costs $5 and ends $d$ here." in out, "the document's own characters are written as they are"


def test_a_drgd_source_is_the_stored_excerpt_and_its_issuer_is_named_in_the_post():
    idea = {"source_url": "drgd://third-12th-2026#prh", "source_summary": "[hlm 21]\n5.1 Who Shall Apply", "source_title": "T"}
    src = ideas.stored_source(idea)
    assert src["ok"] is True and src["url"] is None and "[hlm 21]" in src["text"]
    assert "Drug Registration Guidance Document" in src["label"] and "[hlm N]" in src["label"]
    assert watch.is_issuer("NPRA · DRGD") is True and watch.is_issuer("OneDrive · Halal") is False


def _slides(*templates):
    return [{"title": f"S{i}", "points": ["Satu | a", "Dua | b", "Tiga | c"], **({"template": t} if t else {})}
            for i, t in enumerate(templates)]


def test_missing_names_the_forms_a_set_lacks_and_only_middle_slides_count():
    assert drgd.missing(_slides("", "e_flow", "g_rows", "")) == []
    assert drgd.missing(_slides("", "e_flow", "", "")) == ["numbered slide"]
    assert drgd.missing(_slides("", "", "", "")) == ["flow chart", "numbered slide"]
    assert drgd.missing(_slides("e_flow", "", "", "g_rows")) == ["flow chart", "numbered slide"], "a cover or a closing slide never counts"
    assert drgd.missing([]) == ["flow chart", "numbered slide"] and drgd.missing(None) == ["flow chart", "numbered slide"]
    bare = [{"title": "a"}, {"title": "b", "template": "e_flow", "points": []}, {"title": "c"}]
    assert drgd.missing(bare) == ["flow chart", "numbered slide"], "a slide with nothing to draw is not a chart"


def test_assign_names_the_form_on_a_slide_that_has_the_points_and_adds_no_word():
    before = _slides("", "", "", "")
    after, still = drgd.assign(before)
    assert still == [] and [s.get("template") for s in after] == [None, "e_flow", "g_rows", None]
    assert [{k: v for k, v in s.items() if k != "template"} for s in after] == before, "only a template was added"
    verse = [{"title": "c"}, {"title": "v", "ayat": "2:168", "points": ["a", "b"]}, {"title": "m", "points": ["a", "b"]}, {"title": "z"}]
    assert drgd.assign(verse)[1] == ["numbered slide"], "a verse slide is never a chart, and with one candidate one form is left"
    five = [{"title": "c"}, {"title": "m", "points": list("abcde")}, {"title": "z"}]
    assert drgd.assign(five)[1] == ["flow chart", "numbered slide"], "more than four points cannot be drawn as a chart"


def test_a_flow_chart_or_numbered_slide_is_never_folded_into_its_neighbour():
    flow = {"title": "Aliran", "template": "e_flow", "points": ["a | 1", "b | 2"]}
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
FLOW = {"title": "Aliran", "template": "e_flow", "points": ["Hantar | melalui QUEST (Klausa 5.3, hlm 23)", "Bayar | 30 hari (Klausa 5.2, hlm 22)",
                                                              "Nilai | oleh NPRA (Klausa 10, hlm 49)"]}
NUM = {"title": "Syarat", "template": "g_rows", "points": ["PRH | syarikat tempatan (Klausa 5.1, hlm 21)", "Token | USB (Klausa 5.3, hlm 23)"]}
PLAIN = {"title": "Biasa", "points": ["Satu | a", "Dua | b", "Tiga | c"]}


def _run(llm, monkeypatch, brief=None):
    monkeypatch.setattr(ideas, "read_source", lambda url: {"ok": False, "why": "no link", "image": None})
    store = FakeStore(semasa_settings=[{"key": "brand", "value": {}}, {"key": "publishing", "value": {"enabled": False}}],
                      semasa_posts=[], media_generations=[], semasa_ideas=[])
    idea = {"id": "i1", "stream": "regulab", "source_title": "Bagaimana memohon?", "created_by": "u", "make_slides": True,
            "source_url": "drgd://third-12th-2026#quest", "source_name": "NPRA · DRGD", "source_summary": "[hlm 23]\n5.3 How to Apply",
            "brief": {"format": "carousel", "look": "grid", **(brief if brief is not None else {"drgd": True})}}
    store.tables["semasa_ideas"].append({**idea, "status": "working"})
    pid = ideas.process_idea(store, llm, idea, ideas.load_settings(store))
    return store, pid


def test_a_drgd_idea_is_told_the_two_fixed_slides_and_a_set_that_has_both_is_kept_as_written(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, FLOW, NUM, LAST]))
    store, _ = _run(llm, monkeypatch)
    system, user = llm.seen[0]
    flat = " ".join(system.split())
    assert "DRGD CAROUSEL" in flat and '"template": "e_flow"' in flat and '"template": "g_rows"' in flat and "(Klausa <no>, hlm <no>)" in flat
    assert "[hlm N] marker" in " ".join(user.split()) or "[hlm 23]" in user, "the source reaches the writer with its page markers"
    assert len(llm.seen) == 1
    slides = store.tables["semasa_posts"][0]["slides"]
    assert [s.get("template") for s in slides] == [None, None, "e_flow", "g_rows", None]
    brief = store.tables["semasa_ideas"][0]["brief"]
    assert brief["drgd"] is True and "drgd_missing" not in brief
    job = store.tables["media_generations"][0]
    assert job["meta"]["look"] == "grid" and [s.get("template") for s in job["meta"]["slides"]].count("e_flow") == 1


def test_a_set_without_the_forms_is_asked_once_and_the_better_answer_is_used(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, PLAIN, LAST]), _answer([COVER, PLAIN, FLOW, NUM, LAST]))
    store, _ = _run(llm, monkeypatch)
    assert len(llm.seen) == 2 and "DID NOT HAVE THE TWO FIXED SLIDES" in llm.seen[1][1] and "flow chart and numbered slide" in llm.seen[1][1]
    assert [s.get("template") for s in store.tables["semasa_posts"][0]["slides"]] == [None, None, "e_flow", "g_rows", None]


def test_when_the_second_answer_still_lacks_them_the_forms_go_on_slides_that_have_the_points_and_nothing_is_lost(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, PLAIN, LAST]), _answer([COVER, PLAIN, PLAIN, LAST]))
    store, _ = _run(llm, monkeypatch)
    slides = store.tables["semasa_posts"][0]["slides"]
    assert [s.get("template") for s in slides] == [None, "e_flow", "g_rows", None]
    assert "drgd_missing" not in store.tables["semasa_ideas"][0]["brief"]
    thin = _answer([COVER, {"title": "x", "points": ["only one"]}, LAST])
    store, _ = _run(Seq(thin, thin), monkeypatch)
    assert store.tables["semasa_ideas"][0]["brief"]["drgd_missing"] == ["flow chart", "numbered slide"], "what could not be placed is said"


def test_an_ordinary_idea_is_not_given_the_drgd_rules_or_asked_for_the_forms(monkeypatch):
    llm = Seq(_answer([COVER, PLAIN, LAST]))
    store, _ = _run(llm, monkeypatch, brief={})
    assert len(llm.seen) == 1 and "DRGD CAROUSEL" not in llm.seen[0][0]
    assert "drgd" not in store.tables["semasa_ideas"][0]["brief"]


# ---- autofill ------------------------------------------------------------------------------------------------------------------
NOW = datetime(2026, 12, 5, 2, 0, tzinfo=UTC)
ROTA = ["farmaseutikal", "kosmetik", "halal_my", "makanan"]
BRAND = {"regulab": {"slots": ["08:00", "13:00", "21:00"], "schedule": {str(d): ROTA for d in range(7)}}, "linkedin": {"slots": ["06:00"]}}


def test_autofill_writes_a_drgd_row_as_a_grid_carousel_with_the_drgd_flag():
    row = {"id": "w1", "section": "folder", "source": "NPRA · DRGD", "kind": "Garis panduan", "title": "Bagaimana memohon pendaftaran?",
           "url": "drgd://third-12th-2026#quest", "summary": "[hlm 23]\n5.3 How to Apply", "why": "kerana", "domain": "farmaseutikal",
           "relevant": True, "dismissed": False, "created_at": NOW.isoformat(), "published_at": None,
           "raw": {"drgd": True, "topic": "quest", "cite": "DRGD, Seksyen 5.3, hlm 23"}}
    store = FakeStore(isu_semasa_trends=[], semasa_watch=[row], semasa_ideas=[], semasa_posts=[], semasa_log=[], semasa_settings=[])
    settings = {"brand": BRAND, "autofill": {"enabled": True, "days_ahead": 1, "per_run": 3, "streams": ["regulab"], "min_drafts": 0,
                                             "history": False, "evergreen": False, "news": False, "focus": []}}
    autofill.run(store, settings, NOW)
    made = [m for m in store.tables["semasa_ideas"] if m["source_url"] == "drgd://third-12th-2026#quest"]
    assert len(made) == 1
    m = made[0]
    assert m["brief"]["drgd"] is True and m["brief"]["look"] == "grid" and m["brief"]["format"] == "carousel"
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
