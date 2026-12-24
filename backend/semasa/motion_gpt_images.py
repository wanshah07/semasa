"""A picture drawn for each scene of a Motion film, from its storyboard and the styles chosen (Wan, 5 Nov 2026: "for motion - add
codex or chatgpt login Oauth, so image motion can generate based on story board and styles apply").

The storyboard is the writer's plan: the scenes, each with its heading, its lines on screen and its narration. For every scene
that is not the closing card this module asks ChatGPT (through Wan's saved login, semasa.chatgpt_login) for one picture, and the
prompt carries the film's look: the design (Bright Editorial or Continuous Line), the platform's palette and the chosen ambient
colour, the style repo's name, and the platform's tone (ws.regulab or LinkedIn). The picture becomes that scene's own photo, so
the style chooser frames it like any photograph (an arch, a side-by-side, a full-bleed ground) and Unsplash keeps every scene
this module did not draw.

Gemini (gemini_images.py, Wan's key pool) draws a scene ChatGPT could not, or every scene when ChatGPT is not connected, and
Cloudflare Workers AI (cloudflare_images.py, the free FLUX allowance) draws a scene neither could. When the storyboard
(motion_storyboard.py) has written a SHOT for a scene, that shot is what is drawn.

Nothing here may stop a film. Not connected, switched off, a login ChatGPT refuses, the plan's allowance used up, a scene whose
picture comes back empty: each is a note in the film's report and the scene keeps what it had. The picture is illustration, never
evidence, so every prompt forbids words, logos, packaging, faces and anything that reads as a before-and-after or a cure.
"""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any

from PIL import Image

from . import chatgpt_login, cloudflare_images, comic_library, gemini_images
from .log import get_logger

log = get_logger("semasa.motion.gpt")

BUDGET_S = 480                    # all the pictures of one film together: the film is rendered after, and the job has 30 minutes
LABEL = {"chatgpt": "ChatGPT", "gemini": "Gemini", "cloudflare": "Cloudflare", "openai": "OpenAI"}
ORDER = ("chatgpt", "gemini", "cloudflare")             # who draws a scene first, for an explainer film
MIN_SIDE = 256              # a picture smaller than this on either side is not a picture


def _kak_lin() -> str:
    """The "comic" look: the comics' own locked style and two people (rules/comic.json `only`), so a film and a comic post are
    drawn the same (Wan, 24 Dec 2026: "Lock motion video Komik to Kak Lin style too")."""
    lib = comic_library.library()
    style = comic_library.style_of(lib, lib["default_style"])
    a, b = (comic_library.series_of(lib, lib["default_series"])["cast"][k] for k in "AB")
    return (f"{style['prompt']} THE ONLY TWO PEOPLE, looking the same in every scene: {a['name']}, {a['look']}; and "
            f"{b['name']}, {b['look']}")


LOOK = {
    "bright-editorial": "bright editorial photo-illustration: clean and airy, soft natural daylight, gentle depth of field, "
                        "calm composition with generous empty space for large type",
    "continuous-line": "one continuous hand-drawn line illustration on a pale ground: minimal, a single flowing ink line, "
                       "a few flat colour accents, lots of white space",
    # the 2D film styles (motion_skins): the scene's picture is drawn in the film's own look, so it sits inside the style
    # instead of being a photograph pasted onto it (Wan, 11 Nov 2026: "the motion must be embedded with generated images")
    "comic": _kak_lin(),
    "pixel": "16-colour pixel art scene on a dark navy night ground, chunky square pixels, warm yellow and orange highlights",
    "chalk": "white and pastel chalk drawing on a dark green chalkboard: hand-drawn, slightly rough strokes, no photograph",
    "glow": "warm white glowing line drawing on a pure black ground: outlines only, soft neon glow, no fills",
    "flat": "flat vector illustration: no gradients, no outlines, deep navy and muted blue shapes with one orange accent",
    "papercut": "layered paper cut-out illustration: torn kraft paper shapes in cream, tan, "
                 "terracotta and brown with soft drop shadows",
    "dankoe": "minimal fine white line drawing on pure black: very few thin lines, lots of empty space, no colour",
    "riso": "two-colour risograph print illustration: blue and pink inks with a little "
             "yellow, visible grain, slightly off register, cream paper",
    "blueprint": "technical blueprint drawing: fine white line work, centre lines and dimension "
                  "marks on Prussian blue paper, no shading",
    "transit": "clean transit-map style diagram illustration on off-white paper: bold flat "
                "lines and dots in red, blue, green and yellow",
    "swiss": "Swiss graphic design poster illustration: high-contrast black and white "
              "photograph or shapes on white with one red element",
    "whiteboard": "dry-erase marker drawing on a white board: dark blue marker lines with small "
                   "red and green accents, hand-drawn",
}
OWN_PALETTE = frozenset(LOOK) - {"bright-editorial", "continuous-line"}      # looks that carry their own colours
TONE = {
    "regulab": "warm, friendly and clear, for small Malaysian businesses",
    "linkedin": "sober, credible and professional, for industry peers",
}
ROLE = {
    "hook": "an arresting establishing image that makes a viewer stop scrolling",
    "fact": "an objective, documentary-style still life of the subject (a bench, a shelf, a document, an instrument)",
    "why": "a clear visual metaphor for the one detail most people overlook",
    "solution": "a calm, welcoming image of a situation in order that invites the viewer to come back for more",
}
NEVER = ("No text, no letters, no numbers, no logos, no brand names, no packaging or product labels, no watermarks. "
         "No recognisable real person and no clear faces. No before-and-after, no medical or cure imagery, no warning signs. "
         "It is an illustration of the topic and never evidence of anything.")
# The Komik film: only the makers that keep Kak Lin and Encik Adam the same people draw it, each picture is a wide panel (that is
# the shape the film shows it in, so no head is cut off), and a scene nobody drew shows no photo at all.
COMIC = "comic"
COMIC_ORDER = tuple(comic_library.ONLY.get("makers") or ("chatgpt", "openai"))
COMIC_SHAPE = ("One single wide comic panel, not a page of panels. The people are shown from the chest or the waist up in the "
               "middle of the picture, their whole heads inside it with clear space above.")
COMIC_NEVER = ("No text, no letters, no numbers, no speech bubbles, no captions, no logos, no brand names, no packaging or "
               "product labels, no watermarks. Nobody else is in the picture and nobody looks like a real person. "
               "No before-and-after, no medical or cure imagery, no warning signs. "
               "It is an illustration of the topic and never evidence of anything.")


class OpenAIDrawer:
    """OpenAI's own picture API (the maker of the comics), behind the same two calls the other makers have here."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def ready(self) -> bool:
        from .config import MediaSettings
        from .media_generator import has_credentials
        return has_credentials("openai", MediaSettings.load(), self.store)

    def draw(self, prompt: str, *, resolution: str = "square") -> bytes:
        from .config import MediaSettings
        from .media_generator import make_provider
        got = make_provider("openai", MediaSettings.load()).generate_from_text(prompt, {"size": size_for(resolution)})
        if not got.data:
            raise RuntimeError("no picture came back")
        return got.data


def only_drawn(scenes: list[dict[str, Any]], drawn: dict[str, Any], design: str) -> None:
    """On a Komik film a scene nobody drew loses the photo it was given: a photograph is not the Kak Lin style."""
    if design != COMIC:
        return
    for sc in scenes:
        if str(sc.get("id")) not in drawn:
            for key in ("photo", "photo2", "photo_credit"):
                sc.pop(key, None)


def ready(store: Any, *, login: Any = None, gemini: Any = None, cloudflare: Any = None, design: str = "",
          openai: Any = None) -> bool:
    """Whether any picture maker can draw now (ChatGPT connected and on, a usable Gemini key, or Cloudflare set up; for a Komik
    film ChatGPT or OpenAI): the storyboard is only worth writing when something will draw it."""
    cfg = (login or chatgpt_login.Login(store)).settings()
    if cfg and cfg.get("enabled"):
        return True
    if cfg is None and chatgpt_login.extra_logins(store):      # no main login, but an extra picture account (095) can draw
        return True
    if design == COMIC:
        return bool("openai" in COMIC_ORDER and (openai if openai is not None else OpenAIDrawer(store)).ready())
    return bool((gemini if gemini is not None else gemini_images.Drawer(store)).ready()
                or (cloudflare if cloudflare is not None else cloudflare_images.Drawer(store)).ready())


def size_for(resolution: str) -> str:
    return chatgpt_login.SIZES.get(resolution, "1024x1024")


def scene_prompt(row: dict[str, Any], sc: dict[str, Any], *, design: str, palette: dict[str, str], ambient: str,
                 style_name: str = "") -> str:
    """The picture request for one scene of the storyboard."""
    stream = "linkedin" if row.get("stream") == "linkedin" else "regulab"
    said = " ".join(x for x in (sc.get("heading"), *(sc.get("lines") or [])) if isinstance(x, str) and x.strip())
    told = " ".join(str(sc.get("narration") or "").split())
    role = ROLE.get(str(sc.get("role") or "").lower(), "a clear, specific image of the scene's subject")
    brief = " ".join(str(row.get("brief") or "").split())[:240]
    shot = " ".join(str(sc.get("shot") or "").split())[:340]      # the storyboard shot written for this scene, if any
    mood = " ".join(str(sc.get("mood") or "").split())[:80]
    parts = [
        f"A picture for one scene of a short explainer video. Scene: {' '.join(said.split())[:260]}.",
        f"What the narrator says over it: {told[:300]}." if told else "",
        f"The film's topic: {brief}." if brief else "",
        COMIC_SHAPE if design == COMIC else "",
        f"Directed shot (draw this): {shot}." if shot else (
            "Show the two people below talking about the scene's subject, with a plain object that stands for it."
            if design == COMIC else f"Show {role}."),
        f"Mood: {mood}." if shot and mood else "",
        f"Look: {LOOK.get(design, LOOK['bright-editorial'])}.",
        "" if design in OWN_PALETTE else (
            f"Palette: ground {palette.get('ground', '#e5f6ed')}, ink {palette.get('ink', '#143e35')}, "
            f"accent {palette.get('accent', '#287b65')}"
            + (f", with a soft {ambient} ambient tone" if ambient else "") + "."),
        f"Tone: {TONE[stream]}.",
        f"In the visual spirit of the chosen style reference: {style_name}." if style_name and design != COMIC else "",
        COMIC_NEVER if design == COMIC else NEVER,
    ]
    return " ".join(p for p in parts if p)


def storyboard(scenes: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """The scenes that get a picture: every teaching scene in order (never the closing card), at most `limit`."""
    return [sc for sc in scenes if sc.get("id") != "brand-outro" and (sc.get("heading") or sc.get("narration"))][:max(0, limit)]


def save(data: bytes, folder: Path, name: str) -> str:
    """The picture as assets/<name>.jpg at 1600 px at most; raises on bytes that are not a usable picture."""
    im = Image.open(io.BytesIO(data))
    im.load()
    if min(im.size) < MIN_SIDE:
        raise ValueError(f"picture too small ({im.size[0]}x{im.size[1]})")
    im = im.convert("RGB")
    im.thumbnail((1600, 1600))
    rel = f"assets/{name}.jpg"
    (folder / "assets").mkdir(parents=True, exist_ok=True)
    im.save(folder / rel, "JPEG", quality=88)
    return rel


def draw_scenes(store: Any, row: dict[str, Any], scenes: list[dict[str, Any]], folder: Path, *, design: str,
                palette: dict[str, str], ambient: str, resolution: str, style_name: str = "", login: Any = None,
                clock: Any = None, gemini: Any = None, cloudflare: Any = None, order: tuple[str, ...] = ORDER,
                prompt_of: Any = None, openai: Any = None) -> tuple[dict[str, dict[str, Any]], str]:
    """({scene id: photo} for the scenes drawn, note). A photo is {path, id, credit, page, alt, generated} like the others, so the
    film's report and credits treat it the same way. ({}, note) when nothing was drawn, and the note says why.

    Each scene is drawn by ChatGPT (Wan's login) and, when that fails or is not connected, by Gemini (his key pool,
    gemini_images.py), and when that fails too, by Cloudflare Workers AI (cloudflare_images.py).
    A provider whose allowance is used up or whose login is refused is not asked again for the rest of the film.

    `order` changes who is asked first (the film templates ask ChatGPT, then Cloudflare, then Gemini: Wan, 7 Nov 2026, "picture
    from chatgpt or cloudflare"), and `prompt_of(scene)` gives a scene's whole picture request when the caller wrote its own.

    A Komik film (design "comic") is drawn by COMIC_ORDER only, ChatGPT and then OpenAI, whatever `order` says."""
    kaklin = design == COMIC and prompt_of is None
    if kaklin:
        order, resolution = COMIC_ORDER, "landscape"
    paid = (openai if openai is not None else OpenAIDrawer(store)) if kaklin and "openai" in order else None
    paid_on = bool(paid and paid.ready())
    login = login or chatgpt_login.Login(store)
    drawer = gemini if gemini is not None else gemini_images.Drawer(store)
    cfg = login.settings()
    # More than one ChatGPT account (supabase/095; Wan, 24 Nov 2026): the main login draws first, and when it says its allowance
    # is used up (or its login is refused) the next extra picture account draws. The main login's switch turns all of them off.
    extras = chatgpt_login.extra_logins(store) if (cfg is None or cfg["enabled"]) else []
    gpt: list[tuple[Any, str]] = [(login, str(cfg["model"]))] if cfg and cfg["enabled"] else []
    gpt += [(acc, str((acc.settings() or {}).get("model") or chatgpt_login.DEFAULT_MODEL)) for acc in extras]
    chatgpt_on = bool(gpt)
    gemini_on = not kaklin and bool(drawer.ready())
    flare = cloudflare if cloudflare is not None else cloudflare_images.Drawer(store)
    flare_on = not kaklin and bool(flare.ready())
    if cfg is None and not extras and not gemini_on and not flare_on and not paid_on and not kaklin:
        return {}, ""                                     # nothing connected: not worth a line in every film's report
    if not chatgpt_on and not gemini_on and not flare_on and not paid_on:
        return {}, ("Kak Lin pictures: neither ChatGPT nor OpenAI can draw now, so the scenes have no picture" if kaklin
                    else "ChatGPT pictures: switched off")
    clock = clock or time.monotonic
    started = clock()
    first = cfg or (extras[0].settings() if extras else None)
    todo = storyboard(scenes, first["max_images"] if first else drawer.max_images())
    spent: set[int] = set()                    # ChatGPT accounts not asked again in this film (limit, or login refused)
    drew: set[int] = set()
    on = {"chatgpt": chatgpt_on, "gemini": gemini_on, "cloudflare": flare_on, "openai": paid_on}
    active = [name for name in dict.fromkeys(order) if on.get(name)]
    tripped: set[str] = set()
    out: dict[str, dict[str, Any]] = {}
    by: dict[str, int] = {"chatgpt": 0, "gemini": 0, "cloudflare": 0, "openai": 0}
    problems: list[str] = []

    def gpt_draw(sid: str, prompt: str) -> bytes:
        """ChatGPT's picture from the first account that draws it. An account at its limit or with a refused login is not asked
        again in this film (an extra account also rests, chatgpt_login.rest) and the next account draws this same scene. Any
        other failure is raised as it is: the next maker draws the scene, and ChatGPT is asked again for the next one."""
        last: chatgpt_login.ChatGPTError | None = None
        for i, (acc, model) in enumerate(gpt):
            if i in spent:
                continue
            try:
                data = acc.draw(prompt, size=size_for(resolution), model=model)
            except chatgpt_login.ChatGPTError as exc:
                if acc is not login and exc.limit:
                    chatgpt_login.rest(acc, str(exc))
                else:
                    acc.failed(str(exc))
                if not (exc.limit or exc.auth):
                    raise
                spent.add(i)
                if last is not None:                       # the one before it is told here; the last one is told by the caller
                    problems.append(f"{sid} (ChatGPT): {last}")
                last = exc
                continue
            drew.add(i)
            if last is not None:
                problems.append(f"{sid} (ChatGPT, then account {chatgpt_login.name_of(acc)} drew): {last}")
            return data
        raise last or chatgpt_login.ChatGPTError("every ChatGPT account is at its limit or refused", limit=True)

    for sc in todo:
        if clock() - started > BUDGET_S:
            problems.append("out of time for the rest")
            break
        if all(name in tripped for name in active):
            break
        sid = str(sc.get("id") or len(out))
        prompt = (prompt_of(sc) if prompt_of else
                  scene_prompt(row, sc, design=design, palette=palette, ambient=ambient, style_name=style_name))
        for name in active:
            if name in tripped:
                continue
            try:
                if name == "chatgpt":
                    data = gpt_draw(sid, prompt)
                elif name == "gemini":
                    data = drawer.draw(prompt, resolution=resolution)
                elif name == "openai":
                    data = paid.draw(prompt, resolution=resolution)
                else:
                    data = flare.draw(prompt, resolution=resolution)
                rel = save(data, folder, f"scene-{sid}")
            except chatgpt_login.ChatGPTError as exc:
                problems.append(f"{sid} (ChatGPT): {exc}")
                if len(spent) >= len(gpt):
                    tripped.add("chatgpt")                  # every account's allowance or login is the same for every scene
                continue
            except gemini_images.GeminiError as exc:
                problems.append(f"{sid} (Gemini): {exc}")
                if exc.limit:
                    tripped.add("gemini")
                continue
            except cloudflare_images.CloudflareError as exc:
                problems.append(f"{sid} (Cloudflare): {exc}")
                if exc.limit:
                    tripped.add("cloudflare")
                continue
            except Exception as exc:  # noqa: BLE001 - one unreadable picture never stops the film
                problems.append(f"{sid} ({LABEL[name]}): {str(exc)[:120]}")
                continue
            by[name] += 1
            out[sid] = {"path": rel, "id": f"{name}-{sid}", "credit": "", "page": "", "generated": True,
                        "alt": str(sc.get("heading") or "")[:140]}
            break
    for i in sorted(drew):
        gpt[i][0].ok()                                      # each account that drew a picture is proven
    tail = f" ({'; '.join(problems)[:300]})" if problems else ""
    if kaklin:
        note = f"Kak Lin pictures: {len(out)} of {len(todo)} scenes drawn (ChatGPT {by['chatgpt']}, OpenAI {by['openai']})" + tail
    elif flare_on:
        note = (f"Pictures: {len(out)} of {len(todo)} scenes drawn "
                f"(ChatGPT {by['chatgpt']}, Gemini {by['gemini']}, Cloudflare {by['cloudflare']})" + tail)
    elif gemini_on:
        note = (f"Pictures: {len(out)} of {len(todo)} scenes drawn (ChatGPT {by['chatgpt']}, Gemini {by['gemini']})" + tail)
    else:
        note = f"ChatGPT pictures: {len(out)} of {len(todo)} scenes drawn" + tail
    return out, note


def pin(scenes: list[dict[str, Any]], drawn: dict[str, dict[str, Any]]) -> None:
    """Make each drawn picture its own scene's photo. It replaces what the scene had (an Unsplash photo, or one of the idea's
    own), and the second photo of a pair goes with it, because a scene shows the picture drawn for it, not a mixture."""
    for sc in scenes:
        p = drawn.get(str(sc.get("id")))
        if not p:
            continue
        sc["photo"], sc["photo_credit"] = p["path"], p.get("credit", "")
        sc.pop("photo2", None)


def used(scenes: list[dict[str, Any]], photos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The photos some scene still shows (the report and the credits list these, not pictures that were set aside)."""
    shown = {x for sc in scenes for x in (sc.get("photo"), sc.get("photo2")) if x}
    return [p for p in photos if p.get("path") in shown]
