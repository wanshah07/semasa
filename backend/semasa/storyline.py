"""Posts are written as a STORYLINE from the guideline, not on a hook shape (Wan, 3 Dec 2026: "tak perlu ikut hook, tulis content
based on guideline, klausa berapa, halaman berapa, dan buat dalam bentuk storyline"; asked whether it covers every post, he
chose "semua post, hook dibuang terus").

What changes for the writer: no numbered hook shape, no hook rotation, no "hook_shape" to declare; the caption is told as a
sequence (who issued it, what it requires in the order the document gives it, what it means, one closing line) and every
requirement says WHERE it is written, the clause and the page, exactly as the SOURCE prints them. A PDF source carries its page
markers ("[hlm N]", ideas.read_source). Where the source does not print a clause or a page the writer leaves it out and invents
nothing (Wan: "tinggalkan kosong, jangan reka"), and writes no [SAHKAN] for it, so a source without pages never blocks a post.

The hook machinery (hook_bank, hook_learning, rotation, the style bank) is kept and switchable: `settings.writing.hooks = true`
brings the numbered hooks back on every post, as they were. Pure functions, no network.
"""

from __future__ import annotations

from typing import Any


def hooks_on(settings: dict[str, Any] | None) -> bool:
    """True only when Wan has switched the numbered hooks back on (`settings.writing.hooks`); the default is the storyline."""
    return ((settings or {}).get("writing") or {}).get("hooks") is True


BLOCK = """

STORYLINE FROM THE GUIDELINE (Wan, 3 Dec 2026: "tak perlu ikut hook, tulis content based on guideline, klausa berapa, halaman
berapa, dan buat dalam bentuk storyline"). THIS BLOCK OVERRIDES EVERY EARLIER INSTRUCTION ABOUT A HOOK: this post has NO hook
shape.
Ignore "the first line is the hook", "built on the hook shape", "HOOK REQUIRED" and any numbered shape, answer "hook_shape": null,
and do not open with a question, a shock, a dare or "Tahukah anda". It also overrides WORTH READING's "a clause number goes in
the citation and not in the body": in this post the clause and the page BELONG in the body, in brackets after the sentence they
support, so the sentence itself still reads easily.
1. TELL IT AS A STORYLINE, one thread a reader can follow from the first line to the last, in this order:
   a. the situation: who issued the guideline, regulation or notice, its name and what it is for;
   b. what it requires or says, ONE point at a time and in the order the document gives them, each with where it is written;
   c. what it means for the reader's product, shop or business, in plain words;
   d. ONE short closing line.
   When the SOURCE is not a document (a history fact, a trivia fact, an ayat or a hadith, an FAQ answer), tell it as a short story
   in the same order (what happened or what is said, what follows from it, what it means for the reader) and name where it
   comes from.
2. THE FIRST LINE says plainly what the post is about: the instrument and who it concerns, or the subject of the story. It is a
   statement, not a hook. The field "hook" holds that first line and is also the cover headline, so keep it short (at most 12
   words).
3. WHERE IT IS WRITTEN. After each requirement give the clause and the page exactly as the SOURCE prints them: "(Klausa
   <nombor>, hlm <nombor>)"
   in Malay, "(Clause <number>, p. <number>)" in English. The SOURCE marks a PDF's pages as [hlm N]; a clause is whatever
   number the document
   itself prints (Klausa, Perkara, Seksyen, Bahagian, Peraturan, Perenggan, Annex entry). Give only what the SOURCE shows: the
   clause
   without the page when only the clause is printed, the instrument alone when neither is. NEVER invent a clause or a page, never
   count pages yourself, and never write a placeholder or [SAHKAN] for a missing one: leave it out.
4. THE CITATION names the instrument, its issuer, its edition or date when the SOURCE gives them, and every clause and page
   used in
   the post.
5. STAY PLAIN. One short sentence per point, everyday words, a little warmth; what a rule means in a few words before moving on. A
   storyline is not a list of legal text: never paste a clause, say what it asks.
6. MANY FACTS, WITH NUMBERS (Wan, 3 Dec 2026: "banyakkan fakta, dan number, bukan ayat biasa tanpa context"). This overrides
   WORTH READING's
   "not every fact the SOURCE holds" and its short list: give as many of the SOURCE's facts as the caption holds, numbered "1.
   ... 2. ..."
   (six to ten points when the SOURCE has them). Every sentence carries a concrete fact with its context: a figure, a limit, a
   date, a count, a name, a clause, a page, who it covers, since when. Write "had <angka>% dalam produk siap (Klausa <nombor>,
   hlm <nombor>)", never a
   sentence that could be said of any guideline ("peraturan ini penting untuk anda"). A sentence with no fact in it is left out.
   The numbers are the SOURCE's own and printed exactly: never round, convert or add one, and never invent one to fill the room.
7. NO HEDGING ABOUT THE WRITING ITSELF (Wan, 3 Dec 2026: "tak perlu tulis aku tak teka dapatan atau equivalent"). Never write that
   you will not guess, speculate or assume ("aku tak teka dapatannya", "saya tidak meneka", "I won't guess the findings"), that
   something is not known to you, or any apology or disclaimer about your own method. Say what the SOURCE gives and stop. A
   fact the
   SOURCE does not give is simply left out, with no sentence about its absence.
8. ARTWORK (slides, poster, card): the cover title is the first line; every later slide is the next step of the storyline and
   carries
   its (Klausa, hlm) in its lead or its points; the last slide is the closing line.
"""


def block(stream: str) -> str:
    """The storyline block for the writer's system prompt, appended last so it outranks the hook wording above it."""
    return BLOCK
