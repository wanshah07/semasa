"""Posts are a storyline from the guideline, not a hook (Wan, 3 Dec 2026: "tak perlu ikut hook, tulis content based on guideline,
klausa berapa, halaman berapa, dan buat dalam bentuk storyline"; "banyakkan fakta, & number"; "tak perlu tulis aku tak teka
dapatan atau equivalent"). Every post, the numbered hooks only when settings.writing.hooks is true, a PDF source carries its
page markers, and a sentence announcing that the writer will not guess is taken out by machine."""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakestore import FakeStore  # noqa: E402

from semasa import antislop, ideas, rotation, storyline, watch  # noqa: E402
from semasa.config import LLMSettings  # noqa: E402
from semasa.llm import LLM  # noqa: E402

pytestmark = pytest.mark.storyline


class Seq(LLM):
    def __init__(self, *answers):
        super().__init__(LLMSettings(provider="openai", api_key="k", base_url="https://x/v1", model="m", timeout=5))
        self.answers, self.seen = list(answers), []

    def chat_json(self, system, user, **kw):
        self.seen.append((system, user))
        return self.answers.pop(0) if self.answers else None


CAP = ("Garis Panduan NPRA ni minta tiga dokumen sebelum notifikasi. 1. Borang Notifikasi (Klausa 4.2, hlm 12). "
       "2. Senarai ramuan lengkap (Klausa 4.3, hlm 13).")
ANSWER = {"fit": True, "hook": "Garis Panduan NPRA: tiga dokumen sebelum notifikasi", "hook_shape": None, "domain": "kosmetik",
          "citation": "NPRA, Garis Panduan, Klausa 4.2 hlm 12", "text": {"bm": {"instagram": CAP}}}


def _store():
    return FakeStore(semasa_settings=[{"key": "brand", "value": {}}, {"key": "publishing", "value": {"enabled": False}}],
                     semasa_posts=[], media_generations=[], semasa_ideas=[])


def _write(llm, monkeypatch, settings_extra=None):
    monkeypatch.setattr(ideas, "read_source", lambda url: {"ok": False, "why": "no link", "image": None})
    store = _store()
    idea = {"id": "i1", "stream": "regulab", "source_title": "T", "created_by": "u", "make_media": "none"}
    store.tables["semasa_ideas"].append({**idea, "status": "working"})
    settings = {**ideas.load_settings(store), **(settings_extra or {})}
    return store, ideas.process_idea(store, llm, idea, settings)


def test_the_default_is_the_storyline_and_hooks_come_back_only_when_switched_on():
    assert storyline.hooks_on({}) is False and storyline.hooks_on(None) is False
    assert storyline.hooks_on({"writing": {"hooks": False}}) is False
    assert storyline.hooks_on({"writing": {"hooks": True}}) is True


def test_the_writer_is_told_a_storyline_with_clause_and_page_and_no_hook_shape_is_offered(monkeypatch):
    llm = Seq(ANSWER)
    _write(llm, monkeypatch)
    system, user = llm.seen[0]
    system = " ".join(system.split())              # the block is wrapped for the editor; its words are what matter
    assert "STORYLINE FROM THE GUIDELINE" in system and "(Klausa <nombor>, hlm <nombor>)" in system
    assert "4.2" not in storyline.block("regulab") and "hlm 9" not in storyline.block("regulab"), "no example number to copy"
    assert "HOOK SHAPE (REQUIRED" not in system and "Shapes you may use:" not in system
    assert "HOOK REQUIRED" not in user and "HOOK, ATTEMPT" not in user
    assert "NEVER invent a clause or a page" in system and "never write a placeholder or [SAHKAN]" in system
    assert system.endswith(" ".join(storyline.block("regulab").split())), "the block is last, so it outranks the rest"


def test_the_new_rules_ask_for_facts_and_numbers_and_forbid_announcing_that_the_writer_will_not_guess():
    block = " ".join(storyline.block("regulab").split())
    assert "MANY FACTS, WITH NUMBERS" in block and "a sentence with no fact in it is left out" in block.lower()
    assert "NO HEDGING ABOUT THE WRITING ITSELF" in block and "aku tak teka dapatannya" in block
    assert "Never announce that you will not guess" in " ".join(antislop.PROMPT.split())


def test_a_post_without_a_hook_shape_is_written_in_one_ask_and_keeps_no_shape(monkeypatch):
    llm = Seq(ANSWER)
    store, pid = _write(llm, monkeypatch)
    brief = store.tables["semasa_ideas"][0]["brief"]
    assert len(llm.seen) == 1, "no hook retry, no turn ask, no readability ask"
    assert brief["hook_shape"] is None and brief["storyline"] is True and "readability" not in brief
    post = store.tables["semasa_posts"][0]
    assert post["id"] == pid and post["text"]["bm"]["instagram"].startswith("Garis Panduan NPRA ni minta tiga dokumen")
    assert "hlm 12" in post["text"]["bm"]["instagram"] and "hlm 12" in post["citation"]


def test_a_post_still_needs_a_citation_even_without_a_hook(monkeypatch):
    llm = Seq({**ANSWER, "citation": ""}, {**ANSWER, "citation": ""})
    with pytest.raises(ideas.IdeaError, match="no citation"):
        _write(llm, monkeypatch)


def test_with_the_hooks_switched_on_the_numbered_shapes_are_required_again(monkeypatch):
    monkeypatch.setattr(rotation, "turn_for", lambda *a, **k: rotation.Turn())
    llm = Seq(ANSWER, ANSWER)
    with pytest.raises(ideas.IdeaError, match="hook"):
        _write(llm, monkeypatch, {"writing": {"hooks": True}})
    assert "HOOK SHAPE (REQUIRED" in llm.seen[0][0] and "STORYLINE FROM THE GUIDELINE" not in llm.seen[0][0]


def _pdf(pages):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in pages:
        w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_a_pdf_source_can_carry_page_markers_and_the_default_read_is_unchanged(monkeypatch):
    class FakePage:
        def __init__(self, t):
            self.t = t

        def extract_text(self):
            return self.t

    class FakeReader:
        metadata = {"/Title": "Garis Panduan Kawalan Kosmetik"}

        def __init__(self, _):
            self.pages = [FakePage("Perkara 4.2 Dokumen."), FakePage(""), FakePage("Perkara 5.1 Had.")]

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)
    _, plain = watch.pdf_text(b"x")
    _, marked = watch.pdf_text(b"x", pages=True, max_pages=40)
    assert "[hlm" not in plain and "Perkara 4.2 Dokumen." in plain
    assert marked.startswith("[hlm 1]\nPerkara 4.2 Dokumen.") and "[hlm 3]\nPerkara 5.1 Had." in marked
    assert "[hlm 2]" not in marked, "a page with no text carries no marker"


def test_a_sentence_announcing_that_the_writer_will_not_guess_is_taken_out_and_nothing_else_is():
    antislop.begin(None)
    assert antislop.clean("Kajian ini ada 120 peserta. Aku tak teka dapatannya. Hasilnya turun 12%.") == \
        "Kajian ini ada 120 peserta. Hasilnya turun 12%."
    assert antislop.clean("I won't guess the findings. The trial enrolled 240 people.") == "The trial enrolled 240 people."
    assert antislop.clean("Kita tak boleh teka dapatan. Had ialah 2%.") == "Had ialah 2%."
    # a sentence about what a document says is a fact, not a hedge
    kept = "Dokumen ini tak teka apa-apa tentang had. Garis panduan tidak menyatakan tempoh."
    assert antislop.clean(kept) == kept
