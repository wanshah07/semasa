"""A paper is read from PubMed's data service, and a site's robot-check page is never taken for the article (24 Dec 2026)."""
import json

import pytest

from semasa import ideas, watch

XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>43104182</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue><Title>J Cosmet Dermatol</Title></Journal>
<ArticleTitle>Heavy metals in <i>lipstick</i>.</ArticleTitle>
<Abstract><AbstractText Label="METHODS">We tested 42 lipsticks for Pb<sub>2</sub>.</AbstractText>
<AbstractText Label="RESULTS">Lead was above 10 ppm in 3 of 42.</AbstractText></Abstract>
<AuthorList><Author><LastName>Tan</LastName><Initials>AB</Initials></Author><Author><LastName>Lim</LastName></Author>
<Author><LastName>Rao</LastName></Author><Author><CollectiveName>The Group</CollectiveName></Author></AuthorList>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="pubmed">43104182</ArticleId>
<ArticleId IdType="doi">10.1111/jocd.1</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.9999/other</ArticleId></ArticleIdList></Reference>
</ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""
PAGE = "https://pubmed.ncbi.nlm.nih.gov/43104182/"


@pytest.fixture
def no_web(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the web page must not be opened")
    monkeypatch.setattr(ideas, "get", boom)


def service(monkeypatch, xml=XML, ids=("43104182",)):
    asked = []

    def answer(url, timeout):
        asked.append(url)
        return json.dumps({"esearchresult": {"idlist": list(ids)}}) if "esearch" in url else xml
    monkeypatch.setattr(watch, "_eutils", answer)
    return asked


def test_a_pubmed_address_is_read_from_the_data_service(monkeypatch, no_web):
    asked = service(monkeypatch)
    out = ideas.read_source(PAGE)
    assert out["ok"] and out["what"] == "abstract" and out["title"] == "Heavy metals in lipstick."
    assert out["text"] == "METHODS: We tested 42 lipsticks for Pb2.\nRESULTS: Lead was above 10 ppm in 3 of 42."
    assert out["description"] == ("J Cosmet Dermatol 2026. Authors: Tan AB, Lim, Rao et al. DOI 10.1111/jocd.1. PMID 43104182")
    assert "full paper was not read" in out["label"]
    assert len(asked) == 1 and "id=43104182" in asked[0]


def test_a_doi_finds_its_paper(monkeypatch, no_web):
    asked = service(monkeypatch)
    assert ideas.read_source("https://doi.org/10.1111/jocd.1")["ok"]
    assert "esearch" in asked[0] and "10.1111%2Fjocd.1%5Bdoi%5D" in asked[0]


@pytest.mark.parametrize("ids", [(), ("1", "2")])
def test_a_doi_that_is_not_one_paper_is_not_guessed(monkeypatch, no_web, ids):
    service(monkeypatch, ids=ids)
    out = ideas.read_source("https://doi.org/10.1111/jocd.1")
    assert out["ok"] is False and out["why"] == "the paper is not on PubMed"


def test_no_abstract_no_record_and_no_answer_are_said(monkeypatch, no_web):
    bare = XML[:XML.index("<Abstract>")] + XML[XML.index("</Abstract>") + len("</Abstract>"):]
    service(monkeypatch, bare)
    out = ideas.read_source(PAGE)
    assert out["ok"] is False and out["why"] == "PubMed has no abstract for this paper"
    service(monkeypatch, "<PubmedArticleSet></PubmedArticleSet>")
    assert ideas.read_source(PAGE)["why"] == "PubMed has no record of this paper"

    def down(url, timeout):
        raise RuntimeError("429")
    monkeypatch.setattr(watch, "_eutils", down)
    out = ideas.read_source(PAGE)
    assert out["ok"] is False and out["text"] == "" and out["why"].startswith("PubMed did not answer")


class Page:
    headers = {"content-type": "text/html"}
    content = b"<html>"
    url = "https://berita.my/a"

    def __init__(self, title):
        self.text = (f"<html><head><title>{title}</title></head><body><p>Please enable cookies and JavaScript in your browser, "
                     "then reload this page to continue to the site.</p></body></html>")


@pytest.mark.parametrize("title", ["Checking your browser...", "Just a moment...", "Attention Required! | Cloudflare",
                                   "Access Denied"])
def test_a_robot_check_is_not_the_article(monkeypatch, title):
    monkeypatch.setattr(ideas, "get", lambda *a, **k: Page(title))
    out = ideas.read_source("https://berita.my/a")
    assert out["ok"] is False and out["text"] == "" and out["title"] == "" and "browser check" in out["why"]


@pytest.mark.parametrize("title", ["Security checks at KLIA find 300 fake creams", "Access to halal logos denied to three firms"])
def test_an_article_about_checks_is_still_read(monkeypatch, title):
    monkeypatch.setattr(ideas, "get", lambda *a, **k: Page(title))
    assert ideas.read_source("https://berita.my/a")["ok"]
