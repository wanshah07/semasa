"""Exact wording fixes on named posts Wan already approved (Wan, 25 Dec 2026: "Fix the 23 source lines").

The fix itself lives in the database, on the post's picture row (`meta.next_words`), never in this public repository or its log:

    {"swaps": [["bm.threads", "old words", "new words"], ["slides", "old", "new"]], "citation": "...", "draw": true, "why": "..."}

A swap names a caption ("bm.threads"), the hook ("hook") or the written pages ("slides", on the post and on its artwork). Its old
words must be there exactly once or more in that place, or nothing of the post is touched. The approval and the slot stay. A copy
already queued at the sender is taken out FIRST, so the old words can never go out beside the new ones, and the publisher queues
the post again with what is written now. `draw` draws the artwork again from the drawings it already has: no picture credit."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from . import caption_fit, db, ideas, publisher, rerender

log = logging.getLogger("semasa.word_fix")
KEY = "next_words"


class FixError(ValueError):
    """The stored fix does not match the post: nothing was changed."""


def _in_slides(slides: Any, old: str, new: str) -> tuple[list[dict[str, Any]], int]:
    """(the pages with the swap made in every written field, how many fields changed)"""
    n = 0

    def swap(v: Any) -> Any:
        nonlocal n
        if isinstance(v, str) and old in v:
            n += 1
            return v.replace(old, new)
        if isinstance(v, list):
            return [swap(x) for x in v]
        return v
    out = [{k: swap(v) for k, v in s.items()} for s in slides or [] if isinstance(s, dict)]
    return out, n


def plan(post: dict[str, Any], media: dict[str, Any], fix: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(the post's changed fields, the artwork's new meta). Raises FixError when a swap's old words are not where it says."""
    text = {lg: dict(chs) for lg, chs in (post.get("text") or {}).items() if isinstance(chs, dict)}
    hook, slides = str(post.get("hook") or ""), post.get("slides") or []
    meta = {k: v for k, v in (media.get("meta") or {}).items() if k != KEY}
    drawn = meta.get("slides") or []
    for row in fix.get("swaps") or []:
        if not (isinstance(row, list) and len(row) == 3 and all(isinstance(x, str) for x in row) and row[1]):
            raise FixError("a swap is not [place, old words, new words]")
        place, old, new = row
        if place == "hook":
            if old not in hook:
                raise FixError("the hook does not carry the old words")
            hook = hook.replace(old, new)
        elif place == "slides":
            slides, a = _in_slides(slides, old, new)
            drawn, b = _in_slides(drawn, old, new)
            if not a and not b:
                raise FixError("the pages do not carry the old words")
        else:
            lang, _, channel = place.partition(".")
            have = (text.get(lang) or {}).get(channel)
            if not isinstance(have, str) or old not in have:
                raise FixError(f"{place} does not carry the old words")
            text[lang][channel] = have.replace(old, new)
    citation = str(fix.get("citation") or "").strip()[:1000]
    # a caption is held to its platform's length only when this fix touched it
    text = {lg: {ch: caption_fit.fit_text({lg: {ch: v}}, post.get("stream") or "regulab")[lg][ch]
                 if v != ((post.get("text") or {}).get(lg) or {}).get(ch) else v for ch, v in chs.items()}
            for lg, chs in text.items()}
    patch: dict[str, Any] = {}
    for key, value in (("text", text), ("hook", hook), ("slides", slides), ("citation", citation or post.get("citation"))):
        if value != (post.get(key) if key != "slides" else post.get("slides") or []):
            patch[key] = value
    if citation:
        meta["citation"] = citation
    if drawn != (meta.get("slides") or []):
        meta["slides"] = drawn
    if patch:
        before = {k: post.get(k) for k in patch}
        patch["versions"] = [*(post.get("versions") or []),
                             {**before, "at": ideas.stamp(), "why": str(fix.get("why") or "Ayat dibetulkan")[:200]}][-20:]
    return patch, meta


def _draw(store: Any, media: dict[str, Any], meta: dict[str, Any], settings: Any, llm: Any) -> str:
    """The artwork again with its new words, from what is already drawn. "" when done, else why the old one is back."""
    row = {**media, "meta": meta}
    kind = str(meta.get("design") or "")
    if kind == "comic":
        got, why = rerender.reframe_comic(store, row, llm)
        if got is None:
            return why
        gone = [p for p in meta.get("slide_paths") or [] if p and p not in got["slide_paths"]]
        store.table(db.MEDIA).update({"status": "done", "meta": got, "generated_media_url": got["slide_urls"][0]}) \
            .eq("id", media["id"]).execute()
        from .media_generator import _drop_files
        _drop_files(store, media["id"], gone)
        return ""
    if kind == "poster" and meta.get("house_poster"):
        said = rerender.redraw_poster(store, row, settings)
    elif meta.get("canva"):
        was = meta["canva"]
        row["meta"] = {**meta, "canva_keep": {"pages": was.get("pages"), "shortened": was.get("shortened") or {}}}
        said = rerender.redraw_canva(store, row, settings, llm)
    else:
        said = rerender.redraw_same(store, row, settings)
    return "" if said == "done" else said


def apply(store: Any, zernio: Any, post: dict[str, Any], media: dict[str, Any], *, settings: Any = None, llm: Any = None) -> str:
    """"" when the post carries its new words (and picture), else what was not done. Words come before the picture: a caption that
    is right beside an old picture is better than both wrong, and the fix stays on the row so the picture can be tried again."""
    fix = (media.get("meta") or {}).get(KEY) or {}
    patch, meta = plan(post, media, fix)                       # raises before anything is touched
    if post.get("status") not in rerender.NO_SENDER:
        try:
            rerender._hold(store, zernio, post, media)         # the queued copy goes first; the row waits as `processing`
        except Exception as exc:  # noqa: BLE001 - what could not be taken out stays queued as it is
            store.table(db.MEDIA).update({"status": "done"}).eq("id", media["id"]).execute()
            return f"NOT touched ({str(exc)[:140]})"
    if patch:
        store.table(db.POSTS).update(patch).eq("id", post["id"]).execute()
    if not fix.get("draw"):
        store.table(db.MEDIA).update({"status": "done", "meta": meta}).eq("id", media["id"]).execute()
        return ""
    try:
        why = _draw(store, media, meta, settings, llm)
    except Exception as exc:  # noqa: BLE001 - the old artwork goes back
        why = f"{type(exc).__name__}: {str(exc)[:160]}"
    if why:
        now = (store.table(db.MEDIA).select("status,meta").eq("id", media["id"]).limit(1).execute().data or [{}])[0]
        if (now.get("meta") or {}).get("slide_paths") != (media.get("meta") or {}).get("slide_paths"):
            return f"words fixed and drawn, look at the picture ({why})"       # its old files are gone: the new one stands
        left = {**(media.get("meta") or {}), KEY: {"swaps": [s for s in fix.get("swaps") or [] if s[0] == "slides"],
                                                  "citation": fix.get("citation"), "draw": True, "why": fix.get("why")}}
        rerender._restore(store, {**media, "meta": left})
        return f"words fixed, but it kept its old picture ({why})"
    return ""


def run(store: Any, only: set[str], *, dry: bool = False, clients: dict[str, Any] | None = None, settings: Any = None,
        llm: Any = None, now: datetime | None = None) -> dict[str, Any]:
    """`--words`: every named post whose picture row carries a stored fix. The log says which post, never a word of it."""
    now = now or datetime.now(UTC)
    result: dict[str, Any] = {"candidates": 0, "done": 0, "failed": 0, "lines": []}
    posts = store.table(db.POSTS).select("*").in_("id", sorted(only)).order("date").order("slot").execute().data or []
    zernio: Any = None
    for post in posts:
        ids = [i for i in (post.get("media_ids") or []) if i]
        rows = store.table(db.MEDIA).select("*").in_("id", ids).execute().data or [] if ids else []
        fixes = [m for m in rows if isinstance((m.get("meta") or {}).get(KEY), dict)]
        if not fixes:
            continue
        result["candidates"] += 1
        media = fixes[0]
        label = (f"{post.get('status')} {post.get('date')} {post.get('slot')} {post['id'][:8]}"
                 + (" + picture" if media["meta"][KEY].get("draw") else ""))
        why = ""
        if len(rows) > 1:
            why = "it has more than one picture row: left alone"
        elif media.get("status") != "done":
            why = f"its picture is {media.get('status')}: left alone"
        elif rerender._sent(post) or post.get("status") not in ("draft", "approved", "scheduled"):
            why = "already sent, or not waiting: left alone"
        elif not rerender._in_time(post, now):
            why = "its slot is within two hours: left alone"
        else:
            try:
                plan(post, media, media["meta"][KEY])
            except FixError as exc:
                why = f"NOT touched ({exc})"
        if not why and not dry:
            try:
                if zernio is None and post["status"] not in rerender.NO_SENDER:
                    zernio = (clients if clients is not None
                              else publisher.make_clients(publisher.load_settings(store))).get("zernio")
                if media["meta"][KEY].get("draw") and settings is None:
                    from .media_generator import MediaSettings
                    settings = MediaSettings.load()
                if media["meta"][KEY].get("draw") and llm is None:
                    from . import ai_config
                    from .config import LLMSettings
                    from .llm import LLM
                    llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
                why = apply(store, zernio, post, media, settings=settings, llm=llm)
            except Exception as exc:  # noqa: BLE001 - one post must not stop the others
                why = f"{type(exc).__name__}: {str(exc)[:160]}"
        result["failed" if why else "done"] += 1
        result["lines"].append(f"{label}: {why or ('ready' if dry else 'fixed')}")
    if result["done"] and not dry:
        db.log_event(store, "info", "post", "post.words",
                     f"Ayat dibetulkan pada {result['done']} post (kelulusan kekal)", detail={"lines": result["lines"][:40]})
    return result
