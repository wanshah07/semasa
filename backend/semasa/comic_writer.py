"""The comic's script: written from Wan's idea, or typed by him, and judged by the same rules either way.

A script is four panels of one or two speech bubbles between the two people of a series (comic_library.py). The writer
works under the rules every artwork is written under (design.COMMON: no call to action, no URL, no social source, no fact
the brief does not give, the source named apart from the words) and in the stream's voice (design.VOICE). What comes back
is checked before a single picture is paid for:

  * its shape (comic.check: four panels, one or two bubbles, each person once a panel, a bubble short enough to read);
  * the post rules over the title and every bubble (compliance.scan, as for a poster's words), the vague-wording rule
    (compliance.vague_hits, over the title and the bubbles in reading order) and, on LinkedIn, that it is in English;
  * for a script the writer wrote: every figure in it must be in the brief (a number the brief never gave is invented).

A script that fails is asked for once more with the reason, then refused with that reason, which the page shows. A script
Wan typed is checked the same way, except for the figures: his own words are his own source.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from . import antislop, comic, comic_library, compliance, design
from .llm import LLM
from .log import get_logger

log = get_logger("semasa.comic_writer")

# EVERY comic is in Malaysian Malay, on every stream (Wan, 7 Dec 2026: "komik semua in malay not english")
LANG = {"regulab": "bm", "linkedin": "bm"}
MALAY_RULE = (
    "LANGUAGE. Every word of this comic, the title, every bubble and the source line, is in natural Malaysian Malay (Bahasa "
    "Malaysia), never English and never Bahasa Indonesia, whatever language the BRIEF is in: carry its meaning over. Official "
    "names (an Act, a guideline, an organisation, a product), clause numbers, dates and figures stay exactly as the BRIEF "
    "writes them; every other word is Malay. No English words in a bubble except a name that has no Malay form, and an "
    "ingredient, chemical, drug or scientific term, which keeps its original international name (chitosan, camphor, "
    "polysaccharide, methyl salicylate: never kitosan, kamfor, polisakarida, metil salisilat; Wan, 17 Dec 2026). Bubbles are "
    "how real people talk at a shop counter: short, warm and plain, for someone who has never read a regulation, never the "
    "wording of the law itself (Wan, 17 Dec 2026: \"kena improvekan bagi macam remaja baru belajar\").")
SHORT_LIMIT = 80          # a bubble shortened because it was over the limit is brought to this
FIT_LIMITS = (70, 55)     # bubbles shortened, in turn, to fit the space a drawing left above the people
_FIGURE = re.compile(r"\d+(?:[.,/]\d+)*")
_ENGLISH_HINT = re.compile(r"\b(the|of|and|for|under|act|agreement|guidelines?|regulations?|establishing|emergency|use)\b", re.I)
_SOURCE_LABEL = re.compile(r"^\s*(sumber|source|rujukan)\s*:", re.I)

SHAPE = """THE PAGE. Exactly 4 panels, read top left, top right, bottom left, bottom right.
- A QUESTION AND ANSWER comic (Wan, 22 Dec 2026: "do comic like Q&A"): EVERY panel has exactly 2 bubbles, first A asks one
  real question (it ends with "?"), then B answers it directly. Panel 1 asks the story's main question, panels 2 and 3 ask the
  follow-ups a shop owner would ask about the BRIEF's own subject, panel 4 asks what to do and B gives the answer the BRIEF
  gives. No filler ("Faham.", "Betul.", "Okey, baik."), no small talk, nothing off the subject. It never ends on an
  invitation, an offer or a call to action.
- A bubble has at most {chars} characters, spaces included, and you should aim for 45: two bubbles share each panel, and a
  long one leaves no room above the heads and the comic is refused. Never write a bubble past 60. One short spoken sentence.
- No narrator boxes, no sound effects, no thought bubbles. A name of an instrument, a clause number or a figure appears in a
  bubble only if the BRIEF gives it, copied exactly as the BRIEF writes it. If the BRIEF gives no figure, the comic has none.
- "title": the poster's headline above the comic: the question or the wrong belief in at most 9 words and {title}
  characters. No asterisks anywhere (rule 6 above does not apply to a comic).
- "scene": for each panel, ONE English sentence for the illustrator: what A and B are doing and feeling (posture, gesture,
  expression, a prop in a hand). A is always on the left and B on the right. Never ask for text, a sign, a label, a logo
  or a brand name in a scene; a real mark (a halal logo, a regulator's logo) is never drawn: describe a plain unmarked
  emblem instead.
- "setting": "" to use the series' usual place, or ONE English sentence when this episode needs another place or a prop.
- "citation": the regulator and instrument the comic rests on, exactly as the BRIEF names it, or "" when it names none.

Answer with ONE JSON object only:
{{"title": "...", "setting": "", "panels": [{{"scene": "...", "lines": [{{"who": "A", "text": "..."}}, {{"who": "B",
"text": "..."}}]}}, {{...}}, {{...}}, {{...}}], "citation": "..."}}"""


def _flat(value: Any) -> str:
    return " ".join(str(value or "").split())


def _words_only(value: Any) -> str:
    """One bubble or the title as plain words: no emphasis marks (the lettering has none) and no line breaks."""
    return _flat(str(value or "").replace("*", ""))


def lang_of(stream: str) -> str:
    return LANG.get(stream, "bm")


# A sentence the writer left for itself in a citation ("Penerbit dokumen tidak dinyatakan dalam sumber.", "Authors, year and DOI
# tidak diberikan dalam SOURCE."): it tells a reader nothing and was printed under four comics (24 Dec 2026).
_NOTE = re.compile(r"(?:^|(?<=[.;”\"')])\s+)[^.;]*?\b(?:(?:tidak|tak)\s+(?:dinyatakan|diberikan|disebut|disertakan)|not\s+"
                   r"(?:stated|given|provided))\s+(?:dalam|di|in)\s+(?:the\s+)?(?:sumber|source|brief)\b[^.;]*[.;]?", re.I)
_OURS = re.compile(r",?\s*(?:daripada|dari)\s+[^,.;]*\brujukan\s+Wan\b", re.I)


def clean_source(source: str) -> str:
    """A citation without the writer's notes to itself, in Malaysian Malay."""
    text = _OURS.sub("", _NOTE.sub("", _flat(source)))
    return _flat(re.sub(r"\bdipublisikan\b", "diterbitkan", text)).rstrip(" ,;")


def source_line(source: str, stream: str) -> str:
    """What is printed under the comic: "Sumber: ..." ("Source: ..." in English). A source typed with its own label keeps it."""
    source = clean_source(source)
    if not source or _SOURCE_LABEL.match(source):
        return source
    return f"{'Source' if lang_of(stream) == 'en' else 'Sumber'}: {source}"


def assemble(raw: Any, series: dict[str, Any], stream: str, source: str = "") -> dict[str, Any]:
    """The script as it is drawn, from what the writer or Wan gave: {title, source, setting, cast, names, lang, panels}. The
    cast is ALWAYS the series' own words (comic_library.cast_of), whatever the input carried, so every episode describes
    the two people identically. A speaker given by name becomes A or B. Raises comic.ComicError naming what is wrong."""
    if not isinstance(raw, dict):
        raise comic.ComicError("there is no script: write the four panels, or give an idea for Semasa to write from")
    names = comic_library.names_of(series)
    by_name = {v.casefold(): k for k, v in names.items()}
    panels = []
    for panel in raw.get("panels") if isinstance(raw.get("panels"), list) else []:
        panel = panel if isinstance(panel, dict) else {}
        lines = []
        for line in panel.get("lines") if isinstance(panel.get("lines"), list) else []:
            if not isinstance(line, dict) or not _words_only(line.get("text")):
                continue                                   # an empty second bubble in the form is no bubble
            who = _flat(line.get("who"))
            who = who.upper() if who.upper() in comic.SPEAKERS else by_name.get(who.casefold(), who)
            lines.append({"who": who, "text": _words_only(line.get("text"))})
        panels.append({"scene": _flat(panel.get("scene"))[:comic.LIMITS["scene"]], "lines": lines})
    script = {"title": _words_only(raw.get("title")), "source": source_line(source, stream),
              "setting": _flat(raw.get("setting"))[:comic.LIMITS["setting"]] or series.get("setting") or "",
              "cast": comic_library.cast_of(series), "names": names, "lang": lang_of(stream), "panels": panels}
    if not script["title"]:
        raise comic.ComicError("the comic needs a title")
    comic.check(script)
    comic.bubbles(script)             # the words must also fit Semasa's own lettering: that is what a comic falls back to
    comic.layout(script)              # ... and the title and the source must fit the frame
    return script


def units(script: dict[str, Any]) -> list[str]:
    """The comic's words in reading order: the title, then every bubble."""
    return [script.get("title") or ""] + [line["text"] for panel in script["panels"] for line in panel["lines"]]


def artwork(script: dict[str, Any]) -> list[dict[str, Any]]:
    """The comic's words in the shape a design's words are kept in (meta.slides), so a post the comic is attached to has
    them judged like any artwork's: the title, then one entry a panel."""
    return [{"title": script.get("title") or "", "points": []}] + [
        {"title": "", "points": [line["text"] for line in panel["lines"]]} for panel in script["panels"]]


def flags(script: dict[str, Any], stream: str, brand: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """[{hard, where, msg}] for a script, by the rules a post's artwork is judged by. `where` is "Comic title", "Comic panel
    N", "Source" or "Comic"."""
    art = artwork(script)
    # normalise_slides drops an entry with no words, so each kept entry carries its own name
    labels = [("Comic title" if n == 0 else f"Comic panel {n}") for n, it in enumerate(art) if it["title"] or it["points"]]
    found = compliance.scan({"stream": stream, "citation": script.get("source") or "", "media": [{"artwork": art}]},
                            brand=brand)
    out = []
    for f in found:
        m = re.match(r"^Design \d+, slide (\d+)$", f["where"])
        if m:
            n = int(m.group(1)) - 1
            out.append({**f, "where": labels[n] if n < len(labels) else "Comic"})
        elif f["where"] == "Source":
            out.append(f)
    for phrase in compliance.vague_hits(units(script)):
        out.append({"hard": False, "where": "Comic",
                    "msg": f'vague: "{phrase}". {compliance.VAGUE_FIX} in that bubble or the two after it.'})
    text = "\n".join(units(script))
    out = [f for f in out if "reads as Bahasa Malaysia" not in f.get("msg", "")]      # a comic is Malay on every stream
    if re.search(r"[\u2014\u2013]", text):
        out.append({"hard": True, "where": "Comic", "msg": "an em dash. Use a full stop or a comma."})
    return out


def refusal(found: list[dict[str, Any]]) -> str:
    """The hard flags as one sentence for the page, or "" when nothing blocks."""
    hard = [f for f in found if f["hard"]]
    return "; ".join(f"{f['where']}: {f['msg']}" for f in hard[:4])


def unsourced_figures(script: dict[str, Any], given: str) -> list[str]:
    """Figures in the title or a bubble that the brief (and the source Wan typed) never gave. A writer that puts "30 hari"
    in a bubble when the brief has no 30 has invented it."""
    known = set(_FIGURE.findall(given or ""))
    known |= {part for token in list(known) for part in re.split(r"[.,/]", token)}
    out: list[str] = []
    for token in _FIGURE.findall("\n".join(units(script))):
        if token not in known and not all(part in known for part in re.split(r"[.,/]", token)) and token not in out:
            out.append(token)
    return out


def qa_problem(written: dict[str, Any]) -> str:
    """"" when every panel is one question from A then one answer from B, else what is wrong, in words the writer can act on."""
    for n, panel in enumerate(written.get("panels") or [], 1):
        lines = panel.get("lines") or []
        if [str(x.get("who")) for x in lines] != ["A", "B"] or not str(lines[0].get("text") or "").rstrip().endswith("?"):
            return f'panel {n} must be exactly two bubbles: A asks a question ending with "?", then B answers it'
    return ""


def system_prompt(stream: str, series: dict[str, Any]) -> str:
    def person(who: str, default: str) -> str:
        p = series["cast"][who]
        return (f"Character {who} is {p['name']}: {p.get('role') or default}. How {who} speaks: "
                f"{p.get('voice') or 'plainly'}.\n")
    return (f"You write the script of a four-panel dialogue comic for social media: two fixed characters talk one regulatory "
            f"question through. {design.VOICE['regulab']}\n\n{MALAY_RULE}\n\n"
            f"THE SERIES \"{series['name']}\". The same two people appear in every episode.\n"
            + person("A", "the one who asks") + person("B", "the one who answers")
            + "These notes describe each person's manner, whatever language the notes are in; the bubbles are in the language "
            "named above. A character never says the company's name, and nobody is a mascot or a spokesperson.\n\n"
            f"{design.COMMON}\n\n"
            + SHAPE.format(chars=comic.MAX_CHARS, title=comic.MAX_TITLE) + antislop.prompt_block())


def _tidy(out: dict[str, Any]) -> dict[str, Any]:
    """The writer's answer with the machine-safe slop taken out of every public word (antislop.clean) and nothing else changed."""
    panels = []
    for panel in out.get("panels") if isinstance(out.get("panels"), list) else []:
        panel = panel if isinstance(panel, dict) else {}
        lines = [{"who": line.get("who"), "text": antislop.clean(_words_only(line.get("text")))}
                 for line in (panel.get("lines") if isinstance(panel.get("lines"), list) else []) if isinstance(line, dict)]
        panels.append({"scene": _flat(panel.get("scene")), "lines": lines})
    return {"title": antislop.clean(_words_only(out.get("title"))), "setting": _flat(out.get("setting")), "panels": panels,
            "citation": _flat(out.get("citation"))[:comic.MAX_SOURCE]}


SHORTEN = (
    "You shorten the speech bubbles of a four-panel comic so the words fit above the people in the picture. "
    'Rewrite ONLY the "text" of each bubble. Keep every panel, every bubble, its order and its speaker exactly. '
    "Each bubble has at most {limit} characters, spaces included. Keep the meaning of each bubble, and copy every figure, "
    "clause number, date and name EXACTLY as it is written: shorten the other words around them. Never drop WHAT a rule "
    "applies to or its condition (which product, for what purpose, made where): shorten something else. Write whole, natural "
    "spoken sentences, never message shorthand such as sbg, skrg, utk or dgn. Add nothing that is not already there. "
    "Same language and register as the input (Malaysian Malay stays Malaysian Malay, never Bahasa "
    'Indonesia). Answer only with JSON: {{"panels": [{{"lines": [{{"who": "A", "text": "..."}}]}}]}}')


def shorten(llm: LLM | None, written: dict[str, Any], series: dict[str, Any], stream: str, limit: int, *,
            source: str = "", brand: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The same script with every bubble at most `limit` characters, or None when the writer cannot do it inside the rules
    (Wan, 7 Dec 2026: "make sure ... tak jadi gagal"). The panels, bubbles and speakers stay as they were; a figure that was not
    in the script before is refused (a shorter bubble may lose words, never gain a fact); the result must still pass every
    comic and post rule. Used when the words are too long for the writer's limit or too tall for the picture drawn."""
    if not llm or not getattr(llm, "configured", False) or not isinstance(written, dict):
        return None
    old = [[(str(ln.get("who") or ""), str(ln.get("text") or "")) for ln in (p.get("lines") or []) if isinstance(ln, dict)]
           for p in (written.get("panels") or []) if isinstance(p, dict)]
    ask = {"panels": [{"lines": [{"who": w, "text": t} for w, t in panel]} for panel in old]}
    try:
        out = llm.chat_json(SHORTEN.format(limit=limit), json.dumps(ask, ensure_ascii=False), max_tokens=1600)
    except Exception as exc:  # noqa: BLE001 - None: the caller keeps its own way out
        log.info("comic bubbles not shortened: %s", str(exc)[:120])
        return None
    panels = out.get("panels") if isinstance(out, dict) else None
    if not isinstance(panels, list) or len(panels) != len(old):
        return None
    known = " ".join(t for panel in old for _, t in panel) + f" {written.get('title') or ''} {written.get('citation') or ''}"
    new_panels = []
    for was, got in zip(old, panels, strict=True):
        lines = got.get("lines") if isinstance(got, dict) else None
        if not isinstance(lines, list) or len(lines) != len(was):
            return None
        texts = []
        for (who, _), ln in zip(was, lines, strict=True):
            text = _words_only(ln.get("text") if isinstance(ln, dict) else "")
            if not text or len(text) > limit:
                return None
            texts.append({"who": who, "text": text})
        new_panels.append(texts)
    candidate = {**written, "panels": [{**p, "lines": lines} for p, lines in
                                       zip(written["panels"], new_panels, strict=True)]}
    try:
        script = assemble(candidate, series, stream, source or str(written.get("citation") or ""))
    except comic.ComicError:
        return None
    if refusal(flags(script, stream, brand)) or unsourced_figures(script, known):
        return None
    return candidate


_GLOSS = re.compile(r"\(([^()]{3,120})\)")


def drop_repeated_gloss(text: str) -> str:
    """A bracketed phrase that only repeats the words just before it is dropped: "pengesahan penggunaan kecemasan (pengesahan
    penggunaan kecemasan)" becomes "pengesahan penggunaan kecemasan" (Wan, 8 Dec 2026). It happens when a Malay phrase and its
    English gloss are both put into Malay. A bracket that adds anything stays."""
    def norm(words: str) -> list[str]:
        return re.findall(r"[\w']+", words.lower())
    out, last = [], 0
    for m in _GLOSS.finditer(text):
        inner, before = norm(m.group(1)), norm(text[:m.start()])
        if inner and before[-len(inner):] == inner:
            out.append(text[last:m.start()].rstrip())
            last = m.end()
    out.append(text[last:])
    return re.sub(r"\s{2,}", " ", " ".join(x for x in out if x)).replace(" ,", ",").replace(" .", ".").strip()


PAGES_RULE = """
A STORY OVER {n} PAGES (Wan, 8 Dec 2026: a bubble that does not fit goes to another page). This overrides "exactly 4 panels":
the comic has {n} PAGES of exactly 4 panels each, ONE continuous story. Page 1 sets the situation up (the question or the
mistake), the middle page(s) work it out, and the last page lands on the answer the BRIEF gives. Every page follows every
rule above for its four panels. Do not repeat a bubble between pages and do not squeeze a page: a bubble that will not fit
goes to the next page. Answer in this JSON shape:
{{"title": "...", "setting": "...", "citation": "...", "pages": [{{"panels": [four panels as above]}}, ...]}}
with exactly {n} pages."""

CASE_STUDY = (
    "A CASE STUDY, so a reader UNDERSTANDS the guideline (Wan, 8 Dec 2026: from a guideline, tell a story or a case study that "
    "helps people understand it). Tell it as one small made-up example of a shop, a product or a label: a person meets the "
    "situation the guideline covers, makes the common mistake or asks the right question, and the answering character shows "
    "what the guideline says, clause by clause. The example is an illustration, not a real company or a real event: a "
    "character says so once (\"contoh\" or \"andaian\") and no real brand, person, product, place or date is named. Every "
    "rule, figure, clause and page comes from the SOURCE and is copied exactly; the story adds no rule, no penalty and no "
    "figure of its own.")


def write_story(llm: LLM | None, brief: str, stream: str, series: dict[str, Any], pages: int, *, source: str = "",
                brand: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """A story over `pages` pages: one script of four panels for each, written in ONE call so the pages continue each other.
    Each script carries the story's title, setting and citation, and is checked like a single comic (shape, rules, figures
    the brief does not give). Raises comic.ComicError with the reason after two refused answers."""
    brief = str(brief or "").strip()
    if not brief:
        raise comic.ComicError("there is no idea to write the comic from: give an idea, or write the script yourself")
    if not llm or not llm.configured:
        raise comic.ComicError("the writer is off, so the story cannot be written: "
                               + (llm.why_off() if llm else "no writer") + ". Write the script yourself instead.")
    pages = max(2, min(int(pages), 4))
    system = system_prompt(stream, series) + "\n" + PAGES_RULE.format(n=pages)
    user = f"BRIEF (Wan's idea or prompt):\n{brief[:4000]}"
    if source.strip():
        user += f"\n\nSOURCE Wan named (printed under every page; a bubble may name it): {source.strip()[:comic.MAX_SOURCE]}"
    why = ""
    for _ in range(2):
        ask = user + (f"\n\nYour last story was refused: {why}. Write it again and fix exactly that." if why else "")
        out = llm.chat_json(system, ask, max_tokens=4200)
        got = out.get("pages") if isinstance(out, dict) else None
        if not isinstance(got, list) or len(got) != pages:
            why = f"it must have exactly {pages} pages in a list called pages"
            continue
        written, why = [], ""
        for n, page in enumerate(got, 1):
            part = _tidy({"title": out.get("title"), "setting": out.get("setting"), "citation": out.get("citation"),
                          "panels": (page or {}).get("panels") if isinstance(page, dict) else None})
            try:
                script = assemble(part, series, stream, source or part["citation"])
            except comic.ComicError as exc:
                why = f"page {n}: {exc}"
                break
            why = refusal(flags(script, stream, brand))
            if why:
                why = f"page {n}: {why}"
                break
            written.append(part)
        if not why:
            extra = unsourced_figures({"title": "", "panels": [p for w in written for p in w["panels"]]}, f"{brief}\n{source}")
            if extra:
                why = f"it gives a figure the brief does not ({', '.join(extra[:4])})"
        if not why:
            return written
        log.info("comic story refused (%s); asked again", why[:160])
    raise comic.ComicError(f"the story was refused twice: {why}. Change the idea, or write the script yourself.")


def malay_source(llm: LLM | None, source: str) -> str:
    """The poster's source line in Malaysian Malay (the comic's footer printed "Marrakesh Agreement Establishing the World Trade
    Organization (Final Act of the Uruguay Round ...)": the document's official name stays, the words around it are Malay).
    The original comes back when the writer cannot be reached, or when its answer loses or adds a figure or runs over the
    source limit: a translated line never carries a different clause, date or number."""
    source = " ".join(str(source or "").split())
    if not source or not llm or not getattr(llm, "configured", False):
        return source
    if not _ENGLISH_HINT.search(source):
        return source                   # no English word in it (a Malay line, or names and numbers only): left as it is
    try:
        out = llm.chat_json(
            "Rewrite a source line printed under a Malaysian comic entirely in natural Malaysian Malay (never Bahasa Indonesia). "
            "Translate every English word, including the title of a foreign agreement, report or law, into Malay (for example "
            "'Marrakesh Agreement Establishing the World Trade Organization' becomes 'Perjanjian Marrakesh Menubuhkan "
            "Pertubuhan Perdagangan Dunia'); an organisation may keep its well-known abbreviation in brackets, for example "
            "'Pertubuhan Perdagangan Dunia (WTO)'. Keep exactly: every number, clause, page and date, abbreviations, and names "
            "of people and places. A Malaysian title already in Malay stays as it is. Add nothing and drop nothing. "
            'Answer only with JSON: {"source": "..."}', source, max_tokens=500)
    except Exception as exc:  # noqa: BLE001 - the original line is used
        log.info("comic source not put into Malay: %s", str(exc)[:120])
        return source
    new = " ".join(str(out.get("source") if isinstance(out, dict) else "").split())
    if not new or len(new) > comic.MAX_SOURCE or sorted(_FIGURE.findall(new)) != sorted(_FIGURE.findall(source)):
        log.info("comic source kept as written: the Malay version changed a figure, was empty or was too long")
        return source
    new = drop_repeated_gloss(new)
    if new == source or len(_ENGLISH_HINT.findall(new)) >= len(_ENGLISH_HINT.findall(source)):
        log.info("comic source kept as written: the writer left the English in")
        return source
    return new


def write(llm: LLM | None, brief: str, stream: str, series: dict[str, Any], *, source: str = "",
          note: str = "", brand: dict[str, Any] | None = None, extra_rules: str = "",
          check: Callable[[dict[str, Any]], str] | None = None) -> dict[str, Any]:
    """The script written from Wan's idea: {title, setting, panels, citation}, already checked. Raises comic.ComicError with
    the reason for the page when the writer is off, does not answer, or twice returns a script that breaks a rule.

    `extra_rules` is added to the writer's rules (the daily series' halal and fatwa rules, comic_daily.py) and `check` is one
    more judge: it gets the assembled script and answers "" or the reason it is refused, which goes back to the writer once."""
    brief = str(brief or "").strip()
    if not brief:
        raise comic.ComicError("there is no idea to write the comic from: give an idea, or write the script yourself")
    if not llm or not llm.configured:
        raise comic.ComicError("the writer is off, so the script cannot be written from the idea: "
                               + (llm.why_off() if llm else "no writer") + ". Write the script yourself instead.")
    system = system_prompt(stream, series) + (f"\n\n{extra_rules.strip()}" if extra_rules.strip() else "")
    user = f"BRIEF (Wan's idea or prompt):\n{brief[:4000]}"
    if source.strip():
        user += f"\n\nSOURCE Wan named (printed under the comic; a bubble may name it): {source.strip()[:comic.MAX_SOURCE]}"
    if note.strip():
        user += f"\n\nChanges Wan asked for on the last version: {note.strip()[:600]}"
    why = ""
    for _ in range(3):
        ask = user + (f"\n\nYour last script was refused: {why}. Write it again and fix exactly that." if why else "")
        out = llm.chat_json(system, ask, max_tokens=2200)
        if not isinstance(out, dict):
            raise comic.ComicError("the writer did not answer (see the run log): press Retry, or write the script yourself")
        written = _tidy(out)
        try:
            script = assemble(written, series, stream, source or written["citation"])
        except comic.ComicError as exc:
            why = str(exc)
            if "characters" in why:     # a bubble too long: the same script with shorter bubbles, rather than another try
                short = shorten(llm, written, series, stream, SHORT_LIMIT, source=source or written["citation"], brand=brand)
                if short is not None and not (check and check(assemble(short, series, stream,
                                                                        source or written["citation"]))):
                    return short
            continue
        why = refusal(flags(script, stream, brand))
        if not why and check:
            why = check(script) or ""
        if not why:
            extra = unsourced_figures(script, f"{brief}\n{source}\n{note}")
            if extra:
                why = (f"it gives a figure the brief does not ({', '.join(extra[:4])}): a comic states only what the "
                       "brief states")
        if not why:
            return written
        log.info("comic script refused (%s); asked again", why[:160])
    raise comic.ComicError(f"the script was refused three times: {why}. Change the idea, or write the script yourself.")
