"""The anti-slop filter for every text this system writes for the public: captions, clip captions, carousel and card words,
the words of a motion film, the ad copy of the fragrance tab.

The rules are the copywriting skill of github.com/miqdadbadjuber/anti-slop (v3.2.23, MIT; the skills are vendored in
.claude/skills/antislop*, Wan, 26 Oct 2026: "apply github miqdadbadjuber/anti-slop untuk buang AI slop dalam sistem").
Three pieces, one idea each:

  PROMPT   what the writers are told (appended to their system prompts), so the slop is not written in the first place
  clean()  the edits that are safe to make by machine on whatever still comes back: the em dash, a decorative emoji that
           opens a line, a chatbot closer, a filler phrase. Words are never added and no fact is touched
  tells()  the patterns that need a person (empty vocabulary, fake-candid openers, negative parallelism, weasel
           attribution), read from rules/compliance.json so the page's own scan and this module name the same tells; they
           are warnings in the post editor, never a block

Levels (Wan, 26 Oct 2026: "can buat berperingkat so we know if anti slop better or not"), set in Tetapan, read by the worker:
  off    nothing: the writers are not told the rules and nothing is edited (the control to compare against)
  clean  the machine edits only, the writers are not told the rules
  full   the rules in every writer's prompt AND the machine edits (the default)
Every text the worker writes is scored before and after the edits (hits: the edits clean() makes plus the tells that need
a person), and each output's score goes to semasa_antislop_log with the level in force, so the three levels can be compared
on real output.

Wan's own voice outranks the filter (the skill's own rule, R-37): the film's hook line (built on one of the 25 hook
shapes), the casual connecting sentences between scenes and the closing line stay as he asked.
"""

from __future__ import annotations

import re
from typing import Any

from . import compliance

PROMPT = """WRITE LIKE A PERSON, NOT A MODEL (the anti-slop rules; they apply to every word you write, in Malay and in English):
- No em dash and no double hyphen: use a full stop or a comma. No emoji as a bullet or a heading. No whole clause in ALL CAPS.
- No empty vocabulary: unlock, elevate, empower, delve, showcase, testament, landscape, journey, robust, seamless, cutting-edge,
  revolutionary, game-changer, next-level, "in today's fast-paced world"; in Malay no "era baharu", "pengubah permainan",
  "kelas dunia", "tanpa had", "perjalanan anda". Say what the thing does, with a concrete detail from the SOURCE.
- No claim that something is a turning point, a new era or the future of anything. No "experts say" or "kajian menunjukkan"
  unless the SOURCE names who. Never invent a number, name, date, quote or citation to sound specific.
- No fake-candid opener ("Honestly?", "Let's be honest", "Here's the thing", "Real talk"), no announcing what you are about to say
  ("Let's dive in", "Here's what you need to know"), no chatbot closer ("I hope this helps", "Let me know if", "Harap membantu").
- No "not just X, it's Y" ("bukan sekadar X, malah Y"), no run of short dramatic fragments ("No templates. No defaults. No
  safety."), no forced list of three, no aphorism ("X is the language of Y"), no upbeat send-off that says nothing ("the future
  looks bright"). End on the last concrete fact.
- Never announce that you will not guess ("Aku tak teka dapatannya", "Saya tidak akan meneka hasilnya", "I won't guess the
  findings", "I'm not going to speculate") or any sentence like it: it says nothing about the subject. State what the SOURCE
  gives, or leave it out.
- Name who does what: no passive with the actor missing when the actor is known, and no object that "understands" or "decides".
- Vary the sentence length. One short sentence for emphasis is fine; a row of them is not. Repeat the clearest word instead of
  cycling synonyms. No filler ("in order to", "it is important to note that").
- Keep a voice: plain, specific, a little warm. Cold and sterile text is as obvious as padded text.
- Sell the EXPERIENCE, not the product. Not "premium coffee beans" but "make your first sip the best part of your morning". Lead
  with what the reader gains, feels or can do — the outcome, not the feature. Name the benefit in the reader's own life, never
  the ingredient or the label. (Wan, 11 Nov 2026: "sell the experience, not coffee".)
"""

PROMPT_FILM = PROMPT + """
- A film keeps its hook line (built on one of the 25 hook shapes) and the short
  connecting sentences between scenes: those are the owner's own voice, not slop."""

LEVELS = ("off", "clean", "full")
DEFAULT_LEVEL = "full"
_state: dict[str, Any] = {"level": DEFAULT_LEVEL, "chars": 0, "raw": 0, "final": 0}
LOG = "semasa_antislop_log"


def level_of(value: Any) -> str:
    """The level a stored setting names: {"level": "clean"} or "clean"; anything unknown is the default."""
    v = (value.get("level") if isinstance(value, dict) else value)
    return v if v in LEVELS else DEFAULT_LEVEL


def level() -> str:
    return _state["level"]


def load(store: Any) -> Any:
    """The `antislop` setting from the database; the default when it cannot be read."""
    try:
        rows = store.table("semasa_settings").select("value").eq("key", "antislop").execute().data or []
        return (rows[0].get("value") if rows else None) or {}
    except Exception:  # noqa: BLE001
        return {}


def begin(setting: Any = None) -> str:
    """Start one output (a post, a film): take the level from the setting and zero the score."""
    _state.update(level=level_of(setting), chars=0, raw=0, final=0)
    return _state["level"]


def prompt_block(film: bool = False) -> str:
    """What is added to a writer's system prompt: the rules at level full, nothing otherwise."""
    return ("\n\n" + (PROMPT_FILM if film else PROMPT)) if _state["level"] == "full" else ""


def finish(store: Any, kind: str, ref: Any) -> None:
    """Write the score of the output just made (never raises; a missing table only means no score is kept)."""
    row = {"kind": kind, "ref": str(ref or ""), "level": _state["level"], "chars": _state["chars"],
           "raw_hits": _state["raw"], "final_hits": _state["final"]}
    _state.update(chars=0, raw=0, final=0)
    if not row["chars"]:
        return
    try:
        store.table(LOG).insert(row).execute()
    except Exception:  # noqa: BLE001
        pass


_EMOJI = r"[\U0001F000-\U0001FAFF☀-➿⭐⬆✅❌‼⁉️‍]"
_LINE_EMOJI = re.compile(rf"(?m)^[ \t]*(?:{_EMOJI})+[ \t]*")
_DASH = re.compile(r"\s*(?:—|--+| – )\s*")
_CLOSER = re.compile(
    r"(?:(?<=[.!?])\s+|^)(?:I hope this helps|Hope this helps|Let me know if[^.!?\n]*|Would you like me to[^.!?\n]*|"
    r"Feel free to (?:reach out|ask)[^.!?\n]*|Harap (?:ini )?membantu|Semoga (?:ini )?bermanfaat)[.!?]*\s*$", re.I)
_OPENER = re.compile(r"^\s*(?:Let'?s dive in|Here'?s what you need to know|Without further ado)[.!:,]?\s*", re.I)
_FILLERS = (
    (re.compile(r"\bin order to\b", re.I), "to"),
    (re.compile(r"\bdue to the fact that\b", re.I), "because"),
    (re.compile(r"\bat this point in time\b", re.I), "now"),
    (re.compile(r"\bdalam usaha untuk\b", re.I), "untuk"),
    (re.compile(r"\bbagi tujuan untuk\b", re.I), "untuk"),
)
# A sentence in which the writer announces that it will not guess (Wan, 3 Dec 2026: "tak perlu tulis aku tak teka dapatan atau
# equivalent"): "Aku tak teka dapatannya", "Saya tidak akan meneka hasilnya", "I won't guess the findings", "I'm not going to
# speculate". It says nothing about the subject, so the whole sentence goes. Narrow on purpose: only a first-person "will not
# guess / speculate" sentence, never a sentence that states what a source does or does not say.
_HEDGE_CORE = (r"(?:(?:aku|saya|kami|kita)\s+(?:tak|tidak)\s+(?:nak\s+|mahu\s+|akan\s+|ingin\s+|boleh\s+)?"
               r"(?:meneka|teka|spekulasi)\b"
               r"|(?:aku|saya|kami|kita)\s+(?:tidak|tak)\s+(?:akan\s+)?berspekulasi\b"
               r"|\bI(?:'m|\s+am|'ll|\s+will|\s+won't|\s+do\s*n[o']t|\s+don't|\s+can(?:'|no)t)?(?:\s+not)?(?:\s+going\s+to)?"
               r"\s+(?:guess|speculate)\b)")
_HEDGE = re.compile(rf"(?mi)(^|(?<=[.!?])[ \t]+){_HEDGE_CORE}[^.!?\n]*[.!?]*[ \t]*")
_LEAD_INS = re.compile(r"(^|[.!?]\s+|)(?:it is important to note that|adalah penting untuk diingat bahawa),?\s+(\w)", re.I)


def _as_cased(match: re.Match[str], to: str) -> str:
    """`to`, starting with a capital when the words it replaces did (a sentence that began with them keeps beginning)."""
    return to[:1].upper() + to[1:] if match.group(0)[:1].isupper() else to


def hits(text: str) -> int:
    """How much slop `text` holds: every edit clean() would make plus every tell that needs a person."""
    if not text:
        return 0
    n = len(_DASH.findall(text)) + len(_LINE_EMOJI.findall(text)) + len(_OPENER.findall(text)) + len(_LEAD_INS.findall(text))
    n += sum(len(rx.findall(text)) for rx, _ in _FILLERS) + len(_CLOSER.findall(text)) + len(_HEDGE.findall(text))
    return n + len(tells(text))


_POST_BREAK = re.compile(r"(?m)^[ \t]*---[ \t]*$")
_POST_BREAK_SPLIT = re.compile(r"(?m)(^[ \t]*---[ \t]*$)")


def clean(text: str) -> str:
    """`text` with the machine-safe slop taken out (at level off it is only counted). Nothing is added, no number or name is
    changed, and a text with none of these in it comes back as it was."""
    if not text:
        return text
    if _POST_BREAK.search(text):
        # a Threads thread: the posts are cleaned one by one, and the lines holding only --- survive
        # (a dash is slop, a separator is not)
        pieces = _POST_BREAK_SPLIT.split(text)
        out_pieces = []
        for i, p in enumerate(pieces):
            if i % 2 or not p.strip():
                out_pieces.append(p)
                continue
            core = p.strip()
            out_pieces.append(p[:len(p) - len(p.lstrip())] + clean(core) + p[len(p.rstrip()):])    # the blank lines stay
        return "".join(out_pieces)
    out = text if _state["level"] == "off" else _clean(text)
    _state["chars"] += len(text)
    _state["raw"] += hits(text)
    _state["final"] += hits(out)
    return out


def _clean(text: str) -> str:
    out = _DASH.sub(", ", text)
    out = re.sub(r",\s*([.,;:!?])", r"\1", out)                       # ", ." left by a dash at the end of a clause
    out = re.sub(r"(?m)^[ \t]*,\s*", "", out)                         # a dash that opened a line
    out = _LINE_EMOJI.sub("", out)
    out = _OPENER.sub("", out)
    out = _HEDGE.sub(lambda m: m.group(1), out)
    for rx, to in _FILLERS:
        out = rx.sub(lambda m, to=to: _as_cased(m, to), out)
    out = _LEAD_INS.sub(lambda m: m.group(1) + (m.group(2).upper() if m.group(1) or m.start() == 0 else m.group(2)), out)
    for _ in range(3):                                                        # a closer can be several sentences long
        shorter = _CLOSER.sub("", out)
        if shorter == out:
            break
        out = shorter.rstrip()
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"(?m)[ \t]+$", "", out)
    return out.strip() if out != text else text


def tells(text: str) -> list[str]:
    """The tells that need a person (the labels of the `tell` entries in rules/compliance.json) found in `text`."""
    return [r["label"] for r in compliance.RULES["soft"]
            if r.get("tell") and re.search(r["re"], text, re.I if "i" in r.get("flags", "") else 0)]
