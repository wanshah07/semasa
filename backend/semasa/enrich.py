"""The house carousel's heatmap, flow chart and comic page for a draft written before they were asked for (Wan, 17 Dec 2026,
answering whether the drafts already written get them too: "Merge, add to existing").

New drafts are told to write both charts (ideas.HOUSE_RULES) and get their comic page job when written (ideas.process_idea).
A draft written earlier has only numbered pages. For each ws.regulab DRAFT carousel this:
  * asks the writer for the missing HEATMAP and/or FLOW CHART, built from the draft's OWN slides, caption and citation. The
    writer chooses the rows, columns and questions; every fact must already be in the draft: a page that brings in a figure or
    a date the draft does not carry is refused, and so is a page of the wrong shape. Both go in before the SUMBER page.
  * queues the comic page job (ideas.comic_job, `carousel_page`) for a carousel that has none. A carousel that already has a
    comic page keeps it (Wan, 17 Dec 2026: "Leave comics as is").
The artwork is not touched here: the comic is drawn by the media worker, then `rerender --canva --only <ids>` draws the set
again in Canva with its new pages (the old artwork stays whenever Canva cannot). Only drafts: an approved post's words are
Wan's approved words. The status, slot and caption are never changed; the old slides are kept in `versions`.
"""

from __future__ import annotations

import json
from typing import Any

from . import canva_render, carousel, compliance, db, ideas, publisher
from .log import get_logger

log = get_logger("semasa.enrich")

FLOW_TITLE = "Apa perlu buat sekarang?"

ENRICH = """You add chart pages to a finished ws.regulab carousel, in Malaysian Malay (boleh, ubat, syarikat; never Indonesian).
You get JSON {"want": [...], "slides": [the carousel's pages], "caption": "...", "citation": "..."}. Return ONE JSON object
with a key for each page in "want" and nothing else:
"heat": {"title": "at most 30 characters", "lead": "one line of at most 14 words", "points": [4 strings], "note": "..."}
  A 3 by 3 table you build from THIS carousel. Pick 3 things it compares (products, ingredients, parties, cases, label
  items...) as the rows and 3 sides of them as the columns (years, stages, who must act, before and after, what is allowed).
  points[0] is the column heads "Perkara | col | col | col" (at most 3 words each); points[1..3] are the rows
  "item | cell | cell | cell" (item at most 3 words, each cell at most 3 words). A cell that is allowed, required or done
  starts with "Boleh", "Ya" or "Wajib"; one that is not starts with "Tidak" or "Dilarang"; any other cell is a short fact.
  "note" is the two legend lines "what Boleh/Ya means | what Tidak means".
"flow": {"title": "Apa perlu buat sekarang?", "lead": "the first check the reader makes, at most 10 words", "points": [3
  strings], "note": "one closing line of at most 10 words"}
  Each point is "Question? | Action": a question a reader in this story would ask about their own product or business (at most
  6 words) and the action the carousel supports (at most 14 words).
The rows, columns and questions are yours to choose. Every FACT in them must already be in the slides, caption or citation:
never a new figure, date, status, rule, product or body. No asterisks, emoji, hashtags, URL or call to action.""" + \
    compliance.ORIGINAL_TERMS + compliance.PLAIN_VOICE


def kinds(slides: list[dict[str, Any]]) -> set[str]:
    return {canva_render.kind_of(s) for s in slides[1:-1]}


def missing(slides: list[dict[str, Any]]) -> list[str]:
    have = kinds(slides)
    return [k for k in ("heat", "flow") if k not in have]


def facts_of(post: dict[str, Any]) -> str:
    """Every word the draft already carries: its slides, its captions in every language, its hook and citation."""
    texts = [compliance.slide_text(s) for s in post.get("slides") or []]
    for words in (post.get("text") or {}).values():
        if isinstance(words, dict):
            texts += [str(v or "") for v in words.values()]
    texts += [str(post.get("hook") or ""), str(post.get("citation") or "")]
    return "\n".join(texts)


def page_ok(kind: str, page: Any, known: set[str]) -> dict[str, Any] | None:
    """The page as stored when it has the shape Wan's template draws and brings in no figure the draft lacks, else None."""
    if not isinstance(page, dict):
        return None
    points = [str(p or "").strip() for p in page.get("points") or [] if str(p or "").strip()]
    slide = {"title": str(page.get("title") or "").strip(), "lead": str(page.get("lead") or "").strip(),
             "note": str(page.get("note") or "").strip(), "points": points}
    if kind == "flow":
        slide["title"] = FLOW_TITLE
        if len(points) != 3 or any(len(canva_render.cells(p)) != 2 or not all(canva_render.cells(p)) for p in points):
            return None
    else:
        if len(points) != 4 or any(len(canva_render.cells(p)) != 4 or not all(canva_render.cells(p)) for p in points):
            return None
        if not slide["title"]:
            return None
    if canva_render.kind_of(slide) != kind:
        return None
    if canva_render.figures(compliance.slide_text(slide)) - known:
        return None                                  # a figure or date the draft never had
    return compliance.normalise_slides([slide])[0]


def candidates(store: Any, only: set[str] | None = None) -> list[dict[str, Any]]:
    """[{post, media}]: every ws.regulab DRAFT carousel (a finished slides job that is not a single card, a poster or a comic)."""
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").eq("stream", "regulab").eq("status", "draft").order("date"))
    out = []
    for post in posts:
        if only and post["id"] not in only:
            continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        if not ids or not post.get("slides"):
            continue
        for media in store.table(db.MEDIA).select("*").in_("id", ids).eq("status", "done").execute().data or []:
            meta = media.get("meta") or {}
            if media.get("mode") == "slides" and not meta.get("design") and meta.get("look") not in ("threads", "comic"):
                out.append({"post": post, "media": media})
                break
    return out


def enrich_one(store: Any, llm: Any, post: dict[str, Any], media: dict[str, Any], settings: dict[str, Any]) -> str:
    """What was added to this draft ("heat, flow, comic"), or why nothing was."""
    slides = compliance.normalise_slides(post.get("slides"))
    want = missing(slides)
    meta = dict(media.get("meta") or {})
    if not want and compliance.normalise_slides(meta.get("slides")) != slides:
        meta["slides"] = slides         # a run stopped between the post and its carousel job: the job draws what the post says
        meta["undrawn"] = True          # ...and its pictures still carry the old words until they are drawn again
    comic = not (meta.get("comic_page_job") or meta.get("comic_page_jobs"))
    added: list[str] = []
    if want:
        caption = compliance.text_of(post, "instagram", compliance.lang_of(post))
        ask = {"want": want, "slides": slides, "caption": caption, "citation": str(post.get("citation") or "")}
        try:
            # one try per model, as canva_render.fit (17 Dec 2026): the first model in the chain is a thinking model that answers
            # nothing, and its own retries spent five minutes a draft before the next model was asked
            out = llm.chat_json(ENRICH, json.dumps(ask, ensure_ascii=False), max_tokens=1600, retries=0)
        except Exception as exc:  # noqa: BLE001 - nothing changed
            return f"not changed: the writer did not answer ({str(exc)[:120]})"
        known = canva_render.figures(facts_of(post))
        pages = {k: page_ok(k, (out or {}).get(k) if isinstance(out, dict) else None, known) for k in want}
        refused = [k for k, v in pages.items() if v is None]
        if refused:
            return f"not changed: the writer's {' and '.join(refused)} page was refused (wrong shape, or a new figure)"
        new = [*slides[:-1], *[pages[k] for k in ("heat", "flow") if k in pages], slides[-1]]
        # the new pages count towards the pictures a post takes (Wan, 24 Dec 2026): its pages are joined to make the room
        most = carousel.written_most(new, len(meta.get("comic_page_jobs") or []) or 1)
        new = carousel.compact(new, "regulab", most)[0]
        if len(new) > most:
            return f"not changed: with {' and '.join(want)} it would pass {compliance.MAX_PICTURES} pictures"
        brand = settings.get("brand") or {}
        reg = brand.get("regulab") or {}
        shown = [publisher.scan_entry(m) for m in publisher.media_for(store, list(post.get("media_ids") or []))
                 if m.get("status") == "done"]
        flags = compliance.scan({**post, "slides": new, "media": shown}, brand=reg, schedule=reg.get("schedule"),
                                indo_extra=(settings.get("bahasa") or {}).get("indo"))
        update = {
            "slides": new, "flags": flags, "hard_flags": compliance.hard_count(flags),
            "versions": [*(post.get("versions") or []), {"slides": slides, "at": ideas.stamp(),
                                                         "why": "heatmap dan carta alir ditambah"}][-20:],
            "decisions": [*(post.get("decisions") or []), {"at": ideas.stamp(), "by": "bot", "action": "enriched",
                                                           "note": "ditambah: " + ", ".join(want)}][-50:],
        }
        got = store.table(db.POSTS).update(update).eq("id", post["id"]).eq("status", "draft").execute().data or []
        if not got:
            return "not changed: the post is no longer a draft"
        meta["slides"] = new
        meta["undrawn"] = True
        added += want
    if comic:
        idea = (store.table(db.IDEAS).select("*").eq("id", post.get("idea_id")).limit(1).execute().data or [None])[0] \
            if post.get("idea_id") else None
        if idea:
            job = ideas.comic_job(idea, post, post["id"])
            job["meta"]["carousel_page"] = True
            made = store.table(db.MEDIA).insert(job).execute().data or []
            if made and (made[0] or {}).get("id"):
                meta["comic_page_job"] = made[0]["id"]
                added.append("comic")
    if meta != (media.get("meta") or {}):
        store.table(db.MEDIA).update({"meta": meta}).eq("id", media["id"]).execute()
    return ", ".join(added) if added else "nothing missing"


def run(store: Any, *, dry: bool = False, only: set[str] | None = None, llm: Any = None) -> dict[str, Any]:
    todo = candidates(store, only)
    result: dict[str, Any] = {"candidates": len(todo), "done": 0, "failed": 0, "lines": []}
    if dry:
        for c in todo:
            meta = c["media"].get("meta") or {}
            lack = missing(compliance.normalise_slides(c["post"].get("slides")))
            lack += [] if meta.get("comic_page_job") or meta.get("comic_page_jobs") else ["comic"]
            result["lines"].append(f"{c['post']['date']} {c['post']['id']}: would add {', '.join(lack) or 'nothing'}")
        return result
    if llm is None:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
    settings = ideas.load_settings(store)
    for c in todo:
        post = c["post"]
        try:
            line = enrich_one(store, llm, post, c["media"], settings)
        except Exception as exc:  # noqa: BLE001 - one draft never stops the rest
            line = f"not changed: {str(exc)[:160]}"
        ok = not line.startswith("not changed")
        result["done" if ok else "failed"] += 1
        result["lines"].append(f"{post['date']} {post['id']}: {line}")
    if result["done"] or result["failed"]:
        db.log_event(store, "info", "post", "post.enriched",
                     f"{result['done']} draf ditambah halaman carta/komik, {result['failed']} tidak berubah",
                     detail={"lines": result["lines"][:40]})
    return result


# --- plain words for drafts already written (Wan, 17 Dec 2026: "ayat untuk content semua kaku, kena improvekan bagi macam remaja
# baru belajar atau orang bukan teknikal", then "Yes rewrite drafts") ------------------------------------------------------------

PLAIN_NOTE = ("Tulis semula dalam BAHASA MUDAH untuk remaja yang baru belajar atau pemilik kedai yang tak pernah baca peraturan: "
              "ayat pendek, satu idea satu ayat, tiada bahasa undang-undang dalam ayat, fakta sama. Kekalkan nama asal setiap "
              "istilah (biocompatible, antimicrobial, chitosan derivative) dan terangkan maksudnya dalam ayat yang sama.")

PLAIN_SLIDES = """You rewrite the words of a finished ws.regulab carousel so a 16-year-old who is just learning, or a shop owner
who has never read a regulation, understands every page at once. You get JSON {"slides": [...]}: each page has "kind" (cover,
point, time, heat, flow, end) and its words. Return JSON {"slides": [...]} with the SAME number of pages in the SAME order,
each with the same "kind" and the same keys.
- Say the same facts in plain Malaysian Malay. Never add a fact, a figure, a date or a name; never drop a figure or a name.
- Every "title" stays EXACTLY as it is (Wan's trial, 17 Dec 2026: the titles came back worse); rewrite only "lead", "note" and
  "points".
- "cover": "lead" one sentence of at most 18 words.
- "point": "lead" one paragraph of at most 32 words, in whole sentences; "points" stay [] when they were [].
- A term keeps its original name and is explained in everyday words in the same sentence ("biocompatible, maksudnya selamat
  bersentuhan dengan kulit"), never replaced by the explanation.
- "time", "heat", "flow": keep every "points" item's shape exactly ("a | b", "a | b | c | d"; the heat table still opens with
  "Perkara |"), keep each cell short (at most 3 words in a heat cell, at most 14 in a flow action), only make the words plainer.
- No asterisks except the *one key word* a title already marks, no emoji, hashtags, URL or call to action.""" + \
    compliance.ORIGINAL_TERMS + compliance.PLAIN_VOICE

PLAIN_KEYS = ("title", "lead", "note", "points")


def kind_label(i: int, n: int, slide: dict[str, Any]) -> str:
    return "cover" if i == 0 else "end" if i == n - 1 else canva_render.kind_of(slide)


def heat_tones(page: dict[str, Any]) -> list[str]:
    """The colour Canva gives each cell of a heat table, row by row: a plain rewording must never change one."""
    return [canva_render.tone(c) for p in page.get("points") or [] for c in canva_render.cells(p)[1:]]


def plain_page(old: dict[str, Any], new: Any, kind: str) -> dict[str, Any]:
    """The rewritten page when it keeps every fact and the shape Wan's template draws, else the page as it was. Its footnote
    (the glossary's own definitions) and any other key are kept from the old page."""
    if not isinstance(new, dict):
        return old
    page = {**old, **{k: new[k] for k in PLAIN_KEYS if k in new and k != "title"}}     # titles are never rewritten
    page["points"] = [str(p).strip() for p in page.get("points") or [] if str(p).strip()]
    for k in ("title", "lead", "note"):
        if k in page and page[k] is not None:
            page[k] = str(page[k]).strip()
    before, after = compliance.slide_text(old), compliance.slide_text(page)
    if canva_render.figures(after) != canva_render.figures(before):
        return old
    if canva_render.names(after) != canva_render.names(before):
        return old
    if kind not in ("cover", "end") and canva_render.kind_of(page) != canva_render.kind_of(old):
        return old
    if len(page["points"]) != len(old.get("points") or []):
        return old
    if kind == "heat" and not page["points"][0].casefold().startswith("perkara"):
        return old
    if kind == "heat" and heat_tones(page) != heat_tones(old):     # "Risiko ditolak" -> "Boleh ditolak" paints a bad cell green
        return old
    if kind != "cover" and kind != "end" and not str(page.get("title") or "").strip() and str(old.get("title") or "").strip():
        return old
    return page


def plain_one(store: Any, llm: Any, post: dict[str, Any], media: dict[str, Any], settings: dict[str, Any]) -> str:
    """The caption through the page's own Tulis semula (ideas.revise_one, which now carries BAHASA MUDAH), then every page of the
    carousel in plain words, each page kept as it was when its rewrite loses or adds a fact. Words only: no artwork is drawn."""
    said: list[str] = []
    store.table(db.POSTS).update({"revise_state": "working", "revise_note": PLAIN_NOTE, "revise_error": None}) \
        .eq("id", post["id"]).eq("status", "draft").execute()
    try:
        ideas.revise_one(store, llm, {**post, "revise_state": "working", "revise_note": PLAIN_NOTE}, settings)
        said.append("caption")
    except Exception as exc:  # noqa: BLE001 - the caption stays as it was; the pages are still tried
        store.table(db.POSTS).update({"revise_state": None, "revise_note": None}).eq("id", post["id"]).execute()
        said.append(f"caption kept ({str(exc)[:80]})")
    now = (store.table(db.POSTS).select("*").eq("id", post["id"]).limit(1).execute().data or [post])[0]
    slides = compliance.normalise_slides(now.get("slides"))
    n = len(slides)
    ask = {"slides": [{"kind": kind_label(i, n, s), **{k: s.get(k) for k in PLAIN_KEYS if s.get(k) is not None}}
                      for i, s in enumerate(slides)]}
    try:
        out = llm.chat_json(PLAIN_SLIDES, json.dumps(ask, ensure_ascii=False), max_tokens=3500, retries=0)
    except Exception as exc:  # noqa: BLE001
        return ", ".join([*said, f"pages kept (the writer did not answer: {str(exc)[:80]})"])
    got = (out or {}).get("slides") if isinstance(out, dict) else None
    if not isinstance(got, list) or len(got) != n:
        return ", ".join([*said, "pages kept (the writer changed the number of pages)"])
    new = [plain_page(s, got[i], kind_label(i, n, s)) for i, s in enumerate(slides)]
    changed = sum(1 for a, b in zip(slides, new, strict=True) if a != b)
    if changed:
        reg = (settings.get("brand") or {}).get("regulab") or {}
        shown = [publisher.scan_entry(m) for m in publisher.media_for(store, list(now.get("media_ids") or []))
                 if m.get("status") == "done"]
        flags = compliance.scan({**now, "slides": new, "media": shown}, brand=reg, schedule=reg.get("schedule"),
                                indo_extra=(settings.get("bahasa") or {}).get("indo"))
        store.table(db.POSTS).update({
            "slides": new, "flags": flags, "hard_flags": compliance.hard_count(flags),
            "versions": [*(now.get("versions") or []), {"slides": slides, "at": ideas.stamp(), "why": PLAIN_NOTE}][-20:],
        }).eq("id", post["id"]).eq("status", "draft").execute()
        meta = {**(media.get("meta") or {}), "slides": new, "undrawn": True}     # pictures stay old until drawn again
        store.table(db.MEDIA).update({"meta": meta}).eq("id", media["id"]).execute()
    said.append(f"{changed} of {n} pages in plain words")
    return ", ".join(said)


def run_plain(store: Any, *, dry: bool = False, only: set[str] | None = None, llm: Any = None) -> dict[str, Any]:
    todo = candidates(store, only)
    result: dict[str, Any] = {"candidates": len(todo), "done": 0, "failed": 0, "lines": []}
    if dry:
        result["lines"] = [f"{c['post']['date']} {c['post']['id']}: would rewrite the caption and "
                           f"{len(c['post'].get('slides') or [])} pages" for c in todo]
        return result
    if llm is None:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
    settings = ideas.load_settings(store)
    for c in todo:
        post = c["post"]
        try:
            line = plain_one(store, llm, post, c["media"], settings)
        except Exception as exc:  # noqa: BLE001 - one draft never stops the rest
            line = f"not changed: {str(exc)[:160]}"
        ok = not line.startswith("not changed")
        result["done" if ok else "failed"] += 1
        result["lines"].append(f"{post['date']} {post['id']}: {line}")
    if result["done"] or result["failed"]:
        db.log_event(store, "info", "post", "post.plain",
                     f"{result['done']} draf ditulis semula dalam bahasa mudah, {result['failed']} tidak berubah",
                     detail={"lines": result["lines"][:40]})
    return result
