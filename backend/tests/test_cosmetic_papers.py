"""14 Dec 2026 (Wan: "buang idea farmaseutikal paper, masukkan paper in layman untuk kosmetik saja"): a paper is a candidate
only in a cosmetic domain, and the idea asks the writer to tell it in plain words."""
from __future__ import annotations

from semasa import autofill, ideas


def test_only_a_cosmetic_paper_is_a_candidate():
    farma = {"section": "publication", "domain": "farmaseutikal", "url": "https://pubmed.ncbi.nlm.nih.gov/1/"}
    kos = {"section": "publication", "domain": "sains_kosmetik", "url": "https://pubmed.ncbi.nlm.nih.gov/2/"}
    notice = {"section": "regulatory", "domain": "farmaseutikal", "url": "https://www.npra.gov.my/x"}
    ok = [r for r in (farma, kos, notice) if not autofill.is_paper(r) or r["domain"] in autofill.PAPER_DOMAINS]
    assert ok == [kos, notice], "a pharma paper is dropped; an NPRA notice in the same domain is kept"
    assert autofill.config({"autofill": {"paper_domains": []}})["paper_domains"] == ()


def test_a_cosmetic_paper_idea_is_told_in_plain_words():
    brief = {"paper_layman": True, "source_priority": "official"}
    idea = {"stream": "regulab", "source_title": "Niacinamide and the skin barrier", "source_name": "PubMed",
            "source_summary": "A trial in 40 people", "domain": "sains_kosmetik", "brief": brief}
    _system, user = ideas.build_request(idea, {}, {"regulab": {}})
    assert "A PAPER IN PLAIN WORDS" in user and "never more than the paper claims" in user
