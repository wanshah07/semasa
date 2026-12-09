"""No draft appears again for something Wan rejected (Wan, 9 Dec 2026: "add guard so no repeat draft appear once rejected")."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fakestore import FakeStore  # noqa: E402

from semasa import autofill, db, idea_failures, ideas  # noqa: E402


class Llm:
    configured = True


def _store(rejected, others=(), settings=()):
    """`rejected`: (source_url, title, summary) of the idea behind each rejected post."""
    idea_rows, posts = [], []
    for n, (url, title, summary) in enumerate(rejected):
        idea_rows.append({"id": f"r{n}", "source_url": url, "source_title": title, "source_summary": summary})
        posts.append({"idea_id": f"r{n}", "status": "rejected"})
    for n, (url, title, summary) in enumerate(others):
        idea_rows.append({"id": f"o{n}", "source_url": url, "source_title": title, "source_summary": summary})
        posts.append({"idea_id": f"o{n}", "status": "approved"})
    return FakeStore(semasa_posts=posts, semasa_ideas=idea_rows, semasa_settings=list(settings), semasa_log=[])


def _idea(url, title, summary="", **brief):
    return {"id": "new1", "stream": "regulab", "source_url": url, "source_title": title, "source_summary": summary,
            "brief": {"auto": True, **brief}, "status": "working"}


REJ = ("https://example.org/a", "Kilang ditutup selepas ditemui bahan terlarang dalam krim", "Syarikat Maju Sdn Bhd ditutup")


def test_the_same_address_the_same_story_and_a_page_of_a_blocked_document_are_all_refused_and_a_new_story_is_not():
    st = _store([REJ, ("guide://drgd-app-22#a-p9", "DRGD Appendix 22 page 9", ""),
                 ("guide://drgd-app-22#a-p15", "DRGD page 15", "")])
    assert "rejected it" in autofill.rejected_source_match(st, _idea(REJ[0], "Another headline for the same link"))
    assert "same story" in autofill.rejected_source_match(st, _idea("https://other.example/x", REJ[1]))
    assert "document" in autofill.rejected_source_match(st, _idea("guide://drgd-app-22#a-p3", "DRGD Appendix 22 page 3"))
    assert autofill.rejected_source_match(st, _idea("https://example.org/new", "Harga minyak masak naik di Selangor")) == ""
    unblocked = _store([("guide://drgd-app-22#a-p9", "page 9", ""), ("guide://drgd-app-22#a-p15", "page 15", "")],
                       settings=[{"key": "autofill", "value": {"unblock_docs": ["drgd-app-22"]}}])
    assert autofill.rejected_source_match(unblocked, _idea("guide://drgd-app-22#a-p3", "page 3")) == "", "Wan can lift a document"


def test_an_automatic_idea_for_a_rejected_source_is_not_written_and_is_settled_as_a_twin_but_wans_own_idea_passes():
    st = _store([REJ])
    with pytest.raises(ideas.IdeaError) as err:
        ideas.process_idea(st, Llm(), _idea("https://other.example/y", REJ[1]), {})
    assert idea_failures.kind_of(str(err.value)) == "twin", "settled like any twin: deleted and remembered, never picked again"
    assert st.tables[db.POSTS] == [{"idea_id": "r0", "status": "rejected"}], "no post was written"
    with pytest.raises(Exception) as other:              # Wan's own idea with a note is a decision: it goes past the guard
        ideas.process_idea(st, Llm(), {**_idea("https://other.example/y", REJ[1]), "note": "a follow-up"}, {})
    assert idea_failures.TWIN_MARK not in str(other.value)
    with pytest.raises(Exception) as manual:
        ideas.process_idea(st, Llm(), {**_idea("https://other.example/y", REJ[1]), "brief": {}}, {})
    assert idea_failures.TWIN_MARK not in str(manual.value), "an idea Wan typed himself is not blocked"
