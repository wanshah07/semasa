"""Redraw what is already approved, in place, keeping its approval (Wan, 11 Nov 2026).

Wan: "Re-render the carousels and films", answering the question "the worker refuses to redraw approved artwork, how?" with
"in place, keep approvals". So, for every ws.regulab post that is approved or scheduled but not yet sent, and not due within the
next two hours:

  1. its pictures are marked `processing` first, which holds the post back from the publisher (a post whose pictures are not
     done is never sent) while this runs;
  2. its Zernio copy is DELETED, and the channel records are cleared, because the old picture files are removed once the new
     ones exist and Zernio fetches them when the post goes out; the status goes back to `approved` (the publisher only queues
     an approved post, and the post keeps its date, slot and every word);
  3. a carousel is drawn again from its stored words (`semasa.media_generator.process_slides`, called directly: the guard that
     refuses to touch approved artwork sits in `process_row` and is the thing this one-off steps around, on Wan's word);
     a film gets the branded cover added to the finished file (ffmpeg only: no AI, no new storyboard, no cost);
  4. a failed redraw puts the old artwork back exactly as it was, so the post is queued again with what it had.

The publisher queues the posts again at its next run (dispatch it right after). Nothing here writes `approved` on a post that was
not approved, sets `posted`, or touches a post any of whose channels has already gone out (but a named one that a platform is
still to get, `_part_sent`: its pictures are drawn again and the records of the platforms that have it are never touched).

    python -m semasa.rerender --dry          # list what would be redrawn, change nothing
    python -m semasa.rerender                # do it
    python -m semasa.rerender --only <post id>[,<post id>...]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import requests

from . import archive, caption_fit, carousel, compliance, db, illustrated, publisher, terms
from .config import SupabaseSettings
from .log import get_logger

log = get_logger("semasa.rerender")
MARGIN = timedelta(hours=2)          # a post due sooner than this is left alone: there is no time to queue it again


def _sent(post: dict[str, Any]) -> bool:
    return any(isinstance(r, dict) and r.get("status") in ("sent", "error") for r in (post.get("published") or {}).values())


def _part_sent(post: dict[str, Any]) -> bool:
    """An APPROVED post some platforms already have and another never got (Wan, 27 Dec 2026: "Redraw and repost", a carousel that
    went to Facebook and Threads while Instagram waited for its cover). Every record is `sent`, so no sender holds a copy of it:
    new pictures reach only the platform still to come, and the records must stay, or the others would get the post twice."""
    recs = list((post.get("published") or {}).values())
    return (post.get("status") == "approved" and bool(recs)
            and all(isinstance(r, dict) and r.get("status") == "sent" for r in recs))


NO_SENDER = ("draft", "rejected")     # no copy at a sender, no due time to protect, and a status the redraw never changes
REQUESTS = "semasa_post_redraws"      # supabase/093: the Redraw buttons (Semasa and Telegram) ask by inserting a row here


def poster_candidates(store: Any, now: datetime, only: set[str]) -> list[dict[str, Any]]:
    """The named ws.regulab posts whose single poster is drawn again in the house design (Wan, 23 Dec 2026: "Merge 457 and
    redraw").
    Named only, never a sweep: these are posts Wan approved. The same margin as a carousel: nothing close to its slot is
    touched."""
    out = []
    for post in store.table(db.POSTS).select("*").in_("id", sorted(only)).execute().data or []:
        if (post.get("stream") or "regulab") != "regulab" or _sent(post):
            continue
        if post.get("status") not in ("draft", "approved", "scheduled"):
            continue
        due = publisher.due_utc(post.get("date"), post.get("slot"))
        if post["status"] != "draft" and (due is None or due < now + MARGIN):
            continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        rows = store.table(db.MEDIA).select("*").in_("id", ids).eq("status", "done").execute().data or [] if ids else []
        if len(rows) == 1 and (rows[0].get("meta") or {}).get("design") == "poster":
            out.append({"post": post, "kind": "poster", "media": rows[0]})
    return sorted(out, key=lambda c: (str(c["post"].get("date")), str(c["post"].get("slot"))))


def redraw_poster(store: Any, media: dict[str, Any], settings: Any) -> str:
    """The poster in the house design, or its old artwork back. meta.next_poster ({"slides", "look", "citation"}) holds the same
    facts laid out for the new body, as Wan was shown them; without it the stored words are drawn as they are."""
    meta = {k: v for k, v in (media.get("meta") or {}).items() if k != "next_poster"}
    new = (media.get("meta") or {}).get("next_poster") or {}
    meta.update({k: v for k, v in new.items() if k in ("slides", "look", "citation") and v})
    from .house_poster import THEMES
    if meta.get("look") not in THEMES:
        meta["look"] = "teal"
    store.table(db.MEDIA).update({"meta": meta}).eq("id", media["id"]).execute()
    said = redraw_carousel(store, {**media, "meta": meta}, settings)
    now = (store.table(db.MEDIA).select("meta").eq("id", media["id"]).limit(1).execute().data or [{}])[0].get("meta") or {}
    if said == "done" and not now.get("house_poster"):
        said = f"not the house design: {str(now.get('poster_fallback') or '')[:160]}"
    return said


def term_words(post: dict[str, Any], media: list[dict[str, Any]]) -> tuple[dict[str, Any], list[tuple[dict[str, Any], dict[str,
Any]]]]:
    """(the post's fields, [(media row, its new meta)]) with every listed term in English; empty when there is nothing to
    change."""
    patch: dict[str, Any] = {}
    hook, text = terms.english(post.get("hook") or ""), terms.captions(post.get("text") or {}, "bm")
    slides = terms.slides(post.get("slides"))
    if hook != (post.get("hook") or ""):
        patch["hook"] = hook
    if text != (post.get("text") or {}):
        patch["text"] = caption_fit.fit_text(text, "regulab")
    if slides != [s for s in (post.get("slides") or []) if isinstance(s, dict)]:
        patch["slides"] = slides
    art = []
    for m in media:
        meta = m.get("meta") or {}
        if m.get("mode") != "slides" or m.get("status") != "done" or meta.get("design") == "comic":
            continue
        words = terms.slides(meta.get("slides"))
        old = [s for s in meta.get("slides") or [] if isinstance(s, dict)]
        title = terms.english(meta.get("cover_title") or "")
        kept = terms.art(meta.get("art"))                       # the caption printed under a picture is words too
        if words and (words != old or title != (meta.get("cover_title") or "") or kept != (meta.get("art") or {})):
            art.append((m, {**meta, "slides": words, **({"cover_title": title} if title else {}),
                            **({"art": illustrated.carry_art(kept, old, words, "regulab")} if kept else {})}))
    return patch, art


def run_terms(store: Any, now: datetime | None = None, *, dry: bool = False, only: set[str] | None = None, drafts: bool = False,
              clients: dict[str, Any] | None = None, settings: Any = None, llm: Any = None) -> dict[str, Any]:
    """`--terms` (Wan, 23 Dec 2026: "the word/term in content ... make sure use english - ujian tampal > patch test"): the
    technical
    terms of ws.regulab posts already written, put in English in the caption and on the artwork. Only those words change and an
    approved post keeps its approval and slot; its Zernio copy is taken out first and the publisher queues it again. Drafts only
    with `drafts`; anything close to its slot is not touched. Artwork that cannot be drawn again keeps its old words and picture,
    the caption included, so what is drawn is always what is written."""
    now = now or datetime.now(UTC)
    states = ["draft"] if drafts else ["draft", "approved", "scheduled"]
    result: dict[str, Any] = {"candidates": 0, "done": 0, "failed": 0, "lines": []}
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").eq("stream", "regulab").in_("status", states).order("date"))
    zernio = None
    for post in posts:
        if (only and post["id"] not in only) or _sent(post) or compliance.lang_of(post) != "bm":
            continue
        if post["status"] != "draft":
            due = publisher.due_utc(post.get("date"), post.get("slot"))
            if due is None or due < now + MARGIN:
                continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        media = store.table(db.MEDIA).select("*").in_("id", ids).execute().data or [] if ids else []
        patch, art = term_words(post, media)
        if not patch and not art:
            continue
        result["candidates"] += 1
        found = terms.left("\n".join([post.get("hook") or "", *((post.get("text") or {}).get("bm") or {}).values(),
                                      *(compliance.slide_text(s) for m, _ in art for s in
                                        compliance.normalise_slides(m["meta"]["slides"])),
                                      *(terms.labels(m["meta"].get("art")) for m, _ in art)]))
        label = (f"{post['status']} {post.get('date')} {post.get('slot')} {post['id'][:8]} ({', '.join(found)})"
                 + (" + artwork" if art else ""))
        if dry:
            result["lines"].append(label)
            continue
        if zernio is None and post["status"] != "draft":
            zernio = (clients if clients is not None else publisher.make_clients(publisher.load_settings(store))).get("zernio")
        why = _apply_terms(store, zernio, post, patch, art, settings, llm)
        result["failed" if why else "done"] += 1
        result["lines"].append(f"{label}: {why or 'done'}")
    if result["done"]:
        db.log_event(store, "info", "post", "post.terms",
                     f"Istilah teknikal ditukar ke English pada {result['done']} post (kelulusan kekal)",
                     detail={"lines": result["lines"][:40]})
    return result


def _apply_terms(store: Any, zernio: Any, post: dict[str, Any], patch: dict[str, Any], art: list[tuple[dict[str, Any],
dict[str, Any]]], settings: Any, llm: Any) -> str:
    """"" when done, else why the post was left as it was (its old words and picture both back)."""
    if len(art) > 1:
        return "it has more than one artwork: left alone"           # a second that fails could not give the first its files back
    if post["status"] != "draft":
        hold = art[0][0] if art else next(iter(store.table(db.MEDIA).select("*").in_("id", post.get("media_ids") or []).limit(1)
                                               .execute().data or []), None)
        if hold is None:
            return "no picture row to hold it with: left alone"
        try:
            _hold(store, zernio, post, hold)
        except Exception as exc:  # noqa: BLE001
            store.table(db.MEDIA).update({"status": hold.get("status") or "done"}).eq("id", hold["id"]).execute()
            return f"NOT touched ({str(exc)[:140]})"
        store.table(db.MEDIA).update({"status": hold.get("status") or "done"}).eq("id", hold["id"]).execute()
    if art and settings is None:
        from .media_generator import MediaSettings
        settings = MediaSettings.load()
    if art and llm is None:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
    for row, meta in art:
        new = {**row, "meta": meta}
        poster = meta.get("design") == "poster" and meta.get("house_poster")
        if poster:
            said = redraw_poster(store, new, settings)
        elif meta.get("design") or meta.get("canva"):
            if post["status"] != "draft" and isinstance(was := meta.get("canva"), dict):
                # Wan approved these pages: the wording they were shortened to stays, only its terms change
                short = {k: terms.english(v) for k, v in (was.get("shortened") or {}).items()}
                new["meta"] = {**meta, "canva_keep": {"pages": was.get("pages"), "shortened": short}}
            said = redraw_canva(store, new, settings, llm)
        else:
            said = redraw_same(store, new, settings)
        if said != "done":
            _restore(store, row)
            return f"kept as it was ({said})"
    if patch:
        store.table(db.POSTS).update(patch).eq("id", post["id"]).execute()
    return ""


def candidates(store: Any, now: datetime, only: set[str] | None = None, force: bool = False) -> list[dict[str, Any]]:
    """[{post, kind: 'carousel' | 'film', media}] for ws.regulab posts that are draft, approved or scheduled and not yet sent. A
    carousel is a candidate when it has no branded cover or one drawn in an older design (`meta.cover_v` below
    carousel.COVER_VERSION: Wan, 22 Nov 2026, "make sure all using new cover"); a draft has no copy at a sender and no due time
    to protect, so it is redrawn at once. `force` (a Redraw button, Wan, 24 Nov 2026) redraws a carousel whatever its cover."""
    # a REJECTED post is redrawn only when named (Wan, 6 Dec 2026: "render all rejected draft", so he can judge it again in the
    # new type): like a draft it has no copy at a sender and no due time, and it stays rejected
    states = ["draft", "approved", "scheduled"] + (["rejected"] if only else [])
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").eq("stream", "regulab").in_("status", states).order("date"))
    out = []
    for post in posts:
        if only and post["id"] not in only:
            continue
        if _sent(post) and not (only and _part_sent(post)):       # one platform still to come: only when named
            continue
        if post.get("status") not in NO_SENDER:
            if not post.get("date") or not post.get("slot"):
                continue
            if publisher.due_utc(post["date"], post["slot"]) < now + MARGIN:
                continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        if not ids:
            continue
        for media in store.table(db.MEDIA).select("*").in_("id", ids).eq("status", "done").execute().data or []:
            meta = media.get("meta") or {}
            if media.get("mode") == "slides" and not meta.get("design") and meta.get("look") != "threads" \
                    and (force or meta.get("cover") is not True or int(meta.get("cover_v") or 1) < carousel.COVER_VERSION):
                out.append({"post": post, "kind": "carousel", "media": media})
            elif post.get("status") in NO_SENDER:
                continue                                  # a draft's (or a rejected post's) film is not touched here
            elif media.get("type") == "video" and meta.get("flow") == "motion" and not meta.get("film_purged_at") \
                    and meta.get("motion_id") and not publisher.film_has_cover(meta, publisher.film_reports(store, [media]).get(
                        str(meta["motion_id"]))):
                out.append({"post": post, "kind": "film", "media": media})
    return out


def redrawable(post: dict[str, Any], media: list[dict[str, Any]]) -> bool:
    """Would a Redraw request for this post find something to redraw? A finished carousel (not a Diari/Threads design pack, not a
    poster), or, once it is no longer a draft, a Motion film. The same test `candidates` applies to each media row, so the buttons
    are shown only where the worker will not refuse (Codex review on #341)."""
    if (post.get("stream") or "regulab") != "regulab":
        return False
    for m in media:
        meta = m.get("meta") or {}
        if m.get("status") != "done":
            continue
        if m.get("mode") == "slides" and not meta.get("design") and meta.get("look") != "threads":
            return True
        if post.get("status") != "draft" and m.get("type") == "video" and meta.get("flow") == "motion" \
                and not meta.get("film_purged_at") and meta.get("motion_id"):
            return True
    return False


def _hold(store: Any, zernio: Any, post: dict[str, Any], media: dict[str, Any]) -> None:
    """Hold the post back from the publisher, then take its Zernio copy out and clear its records. Raises when a copy cannot be
    deleted: the copies already deleted are cleared from the post (it is queued again for those channels), the rest stay as
    they were, and the caller lifts the hold."""
    store.table(db.MEDIA).update({"status": "processing"}).eq("id", media["id"]).execute()
    if _part_sent(post):
        return                                 # nothing is queued, and a cleared record would send the post there again
    published = dict(post.get("published") or {})
    deleted: list[str] = []
    try:
        for channel, rec in published.items():
            if not isinstance(rec, dict):
                continue
            if not str(rec.get("route") or "").startswith("zernio"):
                raise RuntimeError(f"{channel} is held by {rec.get('route') or 'another sender'}, not Zernio: left alone")
            if zernio is None:
                raise RuntimeError("no Zernio sender is set up here")
            zernio.delete(rec["id"], rec.get("account") or "")
            deleted.append(channel)
    except Exception:
        if deleted:
            left = {k: v for k, v in published.items() if k not in deleted}
            store.table(db.POSTS).update({"published": left, "status": "approved"}).eq("id", post["id"]).execute()
        raise
    if published or post.get("errors"):
        store.table(db.POSTS).update({"published": {}, "errors": {}, "status": "approved"}).eq("id", post["id"]).execute()
    elif post.get("status") != "approved":
        store.table(db.POSTS).update({"status": "approved"}).eq("id", post["id"]).execute()


def _restore(store: Any, before: dict[str, Any]) -> None:
    store.table(db.MEDIA).update({"status": "done", "error": before.get("error"),
                                  "generated_media_url": before.get("generated_media_url"),
                                  "reference_url": before.get("reference_url"), "meta": before.get("meta") or {}}) \
        .eq("id", before["id"]).execute()


def redraw_carousel(store: Any, media: dict[str, Any], settings: Any) -> str:
    """Draw the set again from its stored words. 'done' on success; on any failure the old row is put back, reason returned."""
    from . import media_generator
    row = {**media, "status": "processing", "attempts": 1}
    try:
        media_generator.process_slides(store, row, settings, None)
    except Exception as exc:  # noqa: BLE001 - the old artwork goes back
        _restore(store, media)
        return f"redraw failed: {str(exc)[:160]}"
    now = (store.table(db.MEDIA).select("*").eq("id", media["id"]).limit(1).execute().data or [{}])[0]
    if now.get("status") != "done" or not (now.get("meta") or {}).get("slide_urls"):
        _restore(store, media)
        return f"redraw did not finish (status {now.get('status')}): the old artwork is back"
    return "done"


def redraw_same(store: Any, media: dict[str, Any], settings: Any) -> str:
    """The carousel drawn again in the design it already has, with the pictures it already has: nothing is bought, and one whose
    pictures are not all kept is left as it was."""
    said = redraw_carousel(store, {**media, "meta": {**(media.get("meta") or {}), "kept_art_only": True}}, settings)
    if said != "done":
        return said
    row = (store.table(db.MEDIA).select("meta").eq("id", media["id"]).limit(1).execute().data or [{}])[0]
    store.table(db.MEDIA).update({"meta": {k: v for k, v in (row.get("meta") or {}).items() if k != "kept_art_only"}}) \
        .eq("id", media["id"]).execute()
    return "done"


def _download(url: str, to: Path) -> Path:
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    to.write_bytes(r.content)
    return to


def add_cover_to_film(store: Any, media: dict[str, Any], runner: Any = subprocess.run) -> str:
    """The branded cover added to the finished film (and its social copy and poster), with the files uploaded under new names
    and the old ones removed after the records point at the new ones. 'done', or the reason it could not be."""
    from . import motion
    if runner is subprocess.run and not shutil.which("ffmpeg"):
        return "ffmpeg is not installed on this machine"
    meta = dict(media.get("meta") or {})
    film = (store.table("semasa_motions").select("*").eq("id", meta["motion_id"]).limit(1).execute().data or [{}])[0]
    if not film.get("video_url"):
        return "the film's file is gone"
    first = (film.get("script") or [{}])[0] if film.get("script") else {}
    title = str(first.get("heading") or film.get("title") or film.get("brief") or "")[:200]
    with tempfile.TemporaryDirectory() as tmp:
        src = _download(film["video_url"], Path(tmp) / "film.mp4")
        covered = motion.with_cover(src, title, eyebrow=str(first.get("kicker") or "")[:60], runner=runner)
        if covered == src:
            return "the cover could not be added"
        info = motion.probe(covered, runner)
        full = covered.read_bytes()
        small = motion.social_copy(covered, runner)
        jpg = motion.poster(covered, runner)
        base = f"motion/{film['id']}-c{datetime.now(UTC):%d%H%M%S}"
        video_url = db.upload_generated(store, f"{base}.mp4", full, "video/mp4")
        social_url = db.upload_generated(store, f"{base}-social.mp4", small.read_bytes(), "video/mp4") if small else ""
        poster_url = db.upload_generated(store, f"{base}.jpg", jpg, "image/jpeg") if jpg else ""
        social_bytes = small.stat().st_size if small else 0
    old = [film.get("video_path"), archive.path_of(film.get("social_url")), archive.path_of(film.get("poster_url"))]
    report = dict(film.get("check_report") or {})
    report["cover"] = {"seconds": 1.1, "added_by": "rerender"}
    store.table("semasa_motions").update({
        "video_path": f"{base}.mp4", "video_url": video_url, "social_url": social_url, "poster_url": poster_url,
        "bytes": len(full), "social_bytes": social_bytes, "duration_s": info["duration_s"], "check_report": report,
    }).eq("id", film["id"]).execute()
    meta.update(poster_url=poster_url, seconds=info["duration_s"], bytes=social_bytes or len(full),
                compressed=bool(social_url), cover_added_at=datetime.now(UTC).isoformat())
    store.table(db.MEDIA).update({"status": "done", "generated_media_url": social_url or video_url, "reference_url": video_url,
                                  "meta": meta}).eq("id", media["id"]).execute()
    gone = [p for p in old if p]
    if gone:
        try:
            store.storage.from_(db.GENERATED_BUCKET).remove(gone)
        except Exception as exc:  # noqa: BLE001 - housekeeping: a file left behind is not a failure
            log.info("film %s: old files not removed: %s", film["id"], str(exc)[:100])
    return "done"


def run(store: Any, now: datetime | None = None, *, dry: bool = False, only: set[str] | None = None,
        clients: dict[str, Any] | None = None, settings: Any = None, runner: Any = subprocess.run,
        force: bool = False, posters: bool = False) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    todo = poster_candidates(store, now, only or set()) if posters else candidates(store, now, only, force)
    result: dict[str, Any] = {"candidates": len(todo), "done": 0, "failed": 0, "lines": []}
    if dry:
        result["lines"] = [f"{c['kind']:8} {c['post']['date']} {c['post']['slot']} {c['post']['id']}" for c in todo]
        return result
    clients = clients if clients is not None else publisher.make_clients(publisher.load_settings(store))
    zernio = clients.get("zernio")
    if settings is None:
        from .media_generator import MediaSettings
        settings = MediaSettings.load()
    for c in todo:
        post, media = c["post"], c["media"]
        label = f"{c['kind']} {post['date']} {post['slot']} {post['id'][:8]}"
        try:
            if post.get("status") in NO_SENDER:
                # no sender holds it, and its status is never touched: _hold would write `approved`, which on a rejected post
                # would approve something Wan turned down
                store.table(db.MEDIA).update({"status": "processing"}).eq("id", media["id"]).execute()
            else:
                _hold(store, zernio, post, media)
        except Exception as exc:  # noqa: BLE001 - nothing was changed beyond the hold: lift it and leave the post as it was
            store.table(db.MEDIA).update({"status": "done"}).eq("id", media["id"]).execute()
            result["failed"] += 1
            result["lines"].append(f"{label}: NOT touched ({str(exc)[:140]})")
            continue
        try:
            if c["kind"] == "carousel":
                outcome = redraw_carousel(store, media, settings)
            elif c["kind"] == "poster":
                outcome = redraw_poster(store, media, settings)
            else:
                outcome = add_cover_to_film(store, media, runner)
        except Exception as exc:  # noqa: BLE001 - the old artwork goes back
            outcome = f"failed: {str(exc)[:160]}"
        if outcome != "done":
            _restore(store, media)
            result["failed"] += 1
            result["lines"].append(f"{label}: kept its old artwork ({outcome})")
        else:
            result["done"] += 1
            result["lines"].append(f"{label}: redrawn")
    if result["done"] or result["failed"]:
        db.log_event(store, "info", "post", "post.rerendered",
                     f"{result['done']} post dilukis semula di tempat (kelulusan kekal), {result['failed']} dibiarkan",
                     detail={"done": result["done"], "failed": result["failed"], "lines": result["lines"][:40]})
    return result


def _in_time(post: dict[str, Any], now: datetime) -> bool:
    """True for a post no sender holds, and for an approved or scheduled one more than MARGIN before its slot."""
    if post.get("status") in NO_SENDER:
        return True
    return bool(post.get("date") and post.get("slot")) and publisher.due_utc(post["date"], post["slot"]) >= now + MARGIN


CANVA_KINDS = ("", "poster", "card")       # a carousel, and the 4:5 single card (both have a Canva template)


def canva_candidates(store: Any, only: set[str] | None = None, now: datetime | None = None) -> list[dict[str, Any]]:
    """[{post, media}] for `--canva`: every finished carousel or single card on a ws.regulab DRAFT (or a named post) that
    Canva has not drawn yet. A draft has no copy at a sender, so nothing is held or deleted; a carousel built on a picture
    drawn from a reference is left alone. An approved or scheduled post is offered only when named, and only while it is more
    than MARGIN from its slot (`run_canva` swaps its queued copy)."""
    now = now or datetime.now(UTC)
    states = ["draft"] + (["approved", "scheduled", "rejected"] if only else [])
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").eq("stream", "regulab").in_("status", states).order("date"))
    out = []
    for post in posts:
        if (only and post["id"] not in only) or not _in_time(post, now) or (_sent(post) and not (only and _part_sent(post))):
            continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        if not ids:
            continue
        for media in store.table(db.MEDIA).select("*").in_("id", ids).eq("status", "done").execute().data or []:
            meta = media.get("meta") or {}
            if media.get("mode") == "slides" and str(meta.get("design") or "") in CANVA_KINDS \
                    and meta.get("look") not in ("threads", "comic") and meta.get("bg") != "from_ref" \
                    and (only or not meta.get("canva")):           # already drawn by Canva: again only when named
                out.append({"post": post, "media": media})
    return out


def redraw_canva(store: Any, media: dict[str, Any], settings: Any, llm: Any) -> str:
    """Draw one set again in Wan's Canva template ONLY. A look with no Canva template becomes teal. 'done' when Canva drew it; on
    anything else the old row (artwork and look) is put back and the reason returned. No picture credit is spent
    (media_generator: canva_only stops before Semasa's own renderer and never makes a new sticker)."""
    from . import canva_render, media_generator
    meta = dict(media.get("meta") or {})
    look = str(meta.get("look") or "")
    meta.update(canva_only=True, look=look if look in canva_render.LOOKS else "teal")
    row = {**media, "status": "processing", "attempts": 1, "meta": meta}
    store.table(db.MEDIA).update({"status": "processing", "meta": meta}).eq("id", media["id"]).execute()
    try:
        media_generator.process_slides(store, row, settings, llm)
    except Exception as exc:  # noqa: BLE001 - the old artwork goes back
        _restore(store, media)
        return f"not Canva: {str(exc)[:200]}"
    now = (store.table(db.MEDIA).select("*").eq("id", media["id"]).limit(1).execute().data or [{}])[0]
    got = dict(now.get("meta") or {})
    if now.get("status") != "done" or not got.get("canva") or not got.get("slide_urls"):
        _restore(store, media)
        why = got.get("canva_fallback") or now.get("error") or ""      # process_slides keeps its error on the row, not in meta
        return f"not Canva (status {now.get('status')}): {str(why)[:200]}"
    got.pop("canva_only", None)
    store.table(db.MEDIA).update({"meta": got}).eq("id", media["id"]).execute()
    return "done"


def _swap_queued(store: Any, zernio: Any, post_id: str, media: dict[str, Any], now: datetime | None = None) -> str:
    """After the new artwork is on the post: take its queued Zernio copy out, so the publisher queues it again with the new
    pictures for the same slot. "" when done or when nothing was queued, else why the queued copy could not be swapped (the
    caller puts the old artwork back, so the post and its queued copy still match).
    The post is read AGAIN here: Canva takes minutes, and the publisher may have queued, sent or Wan rejected it meanwhile."""
    now = now or datetime.now(UTC)
    post = next(iter(store.table(db.POSTS).select("*").eq("id", post_id).limit(1).execute().data or []), None)
    if post is None:
        return "the post is gone"
    if post.get("status") in NO_SENDER:
        return ""
    if _part_sent(post):
        return ""                              # the platforms that have it keep their record; the next one takes these pictures
    if _sent(post) or post.get("status") not in ("approved", "scheduled"):
        return "it was sent while Canva was drawing"
    if not post.get("published"):
        return ""
    if not _in_time(post, now):
        return "its slot is too close to swap the queued copy"
    try:
        _hold(store, zernio, post, media)
    except Exception as exc:  # noqa: BLE001 - what could not be taken out stays queued as it is
        return f"the queued copy could not be taken out ({str(exc)[:140]})"
    finally:
        store.table(db.MEDIA).update({"status": "done"}).eq("id", media["id"]).execute()
    return ""


def run_canva(store: Any, *, dry: bool = False, only: set[str] | None = None, settings: Any = None,
              llm: Any = None, now: datetime | None = None, clients: dict[str, Any] | None = None) -> dict[str, Any]:
    """`--canva` (Wan, 17 Dec 2026: "render semua draft guna canva design"): each draft's carousel or single card drawn again in
    the Canva template, replacing the old artwork only when Canva drew it. A NAMED approved or scheduled post is drawn too (Wan,
    23 Dec 2026: "Use 05 Lora" for all carousels): its approval, slot and caption stay, the wording of an earlier Canva drawing
    is kept where it fits, and its queued copy is swapped only after the new pictures exist."""
    from . import canva_render
    todo = canva_candidates(store, only, now)
    result: dict[str, Any] = {"candidates": len(todo), "done": 0, "failed": 0, "lines": []}
    if dry:
        result["lines"] = [f"{(c['media'].get('meta') or {}).get('look')!s:8} {c['post'].get('status')!s:9} {c['post']['date']} "
                           f"{c['post'].get('slot') or '-'} {c['post']['id']}" for c in todo]
        return result
    if not canva_render.ready(store):
        result["lines"].append("Canva is not ready (switched off, not signed in, or no client): nothing touched")
        result["failed"] = len(todo)
        return result
    if settings is None:
        from .media_generator import MediaSettings
        settings = MediaSettings.load()
    if llm is None:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))    # shortens words too long for a Canva box
    zernio: Any = None
    for c in todo:
        post, media = c["post"], c["media"]
        kind = str((media.get("meta") or {}).get("design") or "carousel")
        label = f"{kind} {post['date']} {post['id'][:8]}"
        queued = post.get("status") not in NO_SENDER
        try:
            if queued and not _in_time(post, now or datetime.now(UTC)):        # the posts before it took their time
                result["failed"] += 1
                result["lines"].append(f"{label}: NOT touched (its slot is within two hours)")
                continue
            if queued and zernio is None:
                made = clients if clients is not None else publisher.make_clients(publisher.load_settings(store))
                zernio = made.get("zernio")
            drawing = media
            if isinstance(was := (media.get("meta") or {}).get("canva"), dict):
                drawing = {**media, "meta": {**media["meta"], "canva_prefer": {"pages": was.get("pages"),
                                                                              "shortened": was.get("shortened") or {}}}}
            outcome = redraw_canva(store, drawing, settings, llm)
            if outcome != "done":
                _restore(store, media)                     # without the note to the renderer
            elif queued and (why := _swap_queued(store, zernio, post["id"], media, now)):
                _restore(store, media)
                outcome = why
        except Exception as exc:  # noqa: BLE001 - the old artwork goes back
            _restore(store, media)
            outcome = f"failed: {str(exc)[:160]}"
        if outcome == "done":
            result["done"] += 1
            result["lines"].append(f"{label}: drawn in Canva")
        else:
            result["failed"] += 1
            result["lines"].append(f"{label}: kept its old artwork ({outcome})")
    if result["done"] or result["failed"]:
        db.log_event(store, "info", "post", "post.rerendered",
                     f"{result['done']} post dilukis semula dalam Canva (kelulusan kekal), {result['failed']} kekal seperti asal",
                     detail={"done": result["done"], "failed": result["failed"], "lines": result["lines"][:40]})
    return result


def reframe_comic(store: Any, row: dict[str, Any], llm: Any = None) -> tuple[dict[str, Any] | None, str]:
    """(the row's new meta, "") with the Kak Lin poster framed again by Canva from the drawing already paid for: the kept wordless
    drawing with the script's words printed on it, or the comic lifted off the finished poster. (None, why) when it cannot be.
    The new file is uploaded; the old one is left for the caller."""
    import hashlib

    from . import comic_job, comic_library, comic_writer, ideas
    meta, c = dict(row.get("meta") or {}), dict((row.get("meta") or {}).get("comic") or {})
    stream, bucket = str(meta.get("stream") or "regulab"), store.storage.from_(db.GENERATED_BUCKET)
    try:
        lib = comic_library.library(ideas.load_settings(store).get("comic"))
        series = comic_library.series_of(lib, c.get("series"), c.get("series_copy"))
        script = comic_job.script_of(meta, lib)
        picture = comic_job.picture_of(bucket, meta, script)
        if picture is None:
            return None, "no drawing is kept to frame again"
        c.update(frame=c.get("frame") or "teal", frame_v=comic_job.FRAME_V)
        name = str(c.get("series_name") or (series or lib["series"][0])["name"])
        data = comic_job.canva_kaklin(store, row["id"], c, picture, script, name, int(c.get("episode") or 0),
                                      int(c.get("page") or 1), int(c.get("pages") or 1), stream, llm)
        if data is None:
            return None, f"Canva could not frame it ({c.get('canva_fallback') or 'Canva is not ready'})"
        path = f"{datetime.now(UTC):%Y/%m}/{row['id']}-{datetime.now(UTC):%d%H%M%S}-comic.jpg"
        url = db.upload_generated(store, path, data, "image/jpeg")
    except Exception as exc:  # noqa: BLE001 - the poster it has stays
        return None, f"{type(exc).__name__}: {str(exc)[:200]}"
    meta.update(comic=c, slides=comic_writer.artwork(script), slide_urls=[url], slide_paths=[path], bytes=len(data),
                sha256=[hashlib.sha256(data).hexdigest()])
    return meta, ""


def _old_frame(row: dict[str, Any]) -> bool:
    """A finished ws.regulab comic poster that Canva has not drawn in today's frame: the first white posters and the dark ones
    count too (Wan, 24 Dec 2026: 25 of them were passed over because only an older CANVA frame was looked for)."""
    meta = row.get("meta") or {}
    c = meta.get("comic") or {}
    from .comic_job import FRAME_V
    return bool(c.get("script")) and str(meta.get("stream") or "regulab") == "regulab" and not meta.get("carousel_page") \
        and int((c.get("canva") or {}).get("v") or (1 if c.get("canva") else 0)) < FRAME_V


PAGE_V = 2        # a carousel's comic page: 2 = today's frame, put in by reframe_page


def _comic_page(row: dict[str, Any]) -> int | None:
    """Which picture of a finished ws.regulab carousel is its one comic page, when that page is not in today's frame yet."""
    meta = row.get("meta") or {}
    urls, pages = meta.get("slide_urls") or [], (meta.get("canva") or {}).get("pages") or []
    if meta.get("design") == "comic" or not meta.get("comic_page_job") or len(meta.get("comic_page_jobs") or []) > 1 \
            or str(meta.get("stream") or "regulab") != "regulab" or int(meta.get("comic_page_v") or 1) >= PAGE_V:
        return None
    at = pages.index("comic") if "comic" in pages else 1 if int(meta.get("comic_pages") or 0) == 1 else None
    return at if at is not None and at < len(urls) == len(meta.get("slide_paths") or []) else None


def reframe_page(store: Any, row: dict[str, Any], at: int) -> tuple[dict[str, Any] | None, str]:
    """(the carousel's new meta, "") with its comic page framed again from the comic already drawn; every other page is the same
    file. (None, why) when it cannot be. The new file is uploaded; the old one is left for the caller."""
    import hashlib

    from . import media_generator as mg
    meta = dict(row.get("meta") or {})
    try:
        job = next(iter(store.table(db.MEDIA).select("id,status,meta").eq("id", meta["comic_page_job"]).limit(1).execute().data
                        or []), None)
        if not job or job.get("status") != "done":
            return None, "its comic is gone or not drawn"
        data = mg._square_from_art(store, job.get("meta") or {})
        if data is None:
            return None, "no drawing is kept to frame again"
        path = f"{datetime.now(UTC):%Y/%m}/{row['id']}-{datetime.now(UTC):%d%H%M%S}-comicpage.jpg"
        url = db.upload_generated(store, path, data, "image/jpeg")
    except Exception as exc:  # noqa: BLE001 - the page it has stays
        return None, f"{type(exc).__name__}: {str(exc)[:200]}"

    def put(key: str, value: str) -> list[str]:
        out = list(meta.get(key) or [])
        if at < len(out):
            out[at] = value
        return out
    meta.update(slide_urls=put("slide_urls", url), slide_paths=put("slide_paths", path),
                sha256=put("sha256", hashlib.sha256(data).hexdigest()), comic_page_v=PAGE_V)
    return meta, ""


def run_comics(store: Any, only: set[str], *, dry: bool = False, clients: dict[str, Any] | None = None,
               now: datetime | None = None, llm: Any = None) -> dict[str, Any]:
    """`--comics` (Wan, 24 Dec 2026: "make sure only this style comic design to be used, not other"): a named post whose comic was
    drawn again as a job of its own (a finished comic whose meta.redraw_of is the old picture's id) gets that drawing in its
    place, and a Kak Lin poster or a carousel's comic page still in an older frame is framed again from its own drawing. The
    caption, approval and slot stay; the queued Zernio copy is taken out first, so the publisher queues the post again with the
    new picture. Nothing is drawn here and no credit is spent; a replaced picture row is kept, off the post."""
    now = now or datetime.now(UTC)
    result: dict[str, Any] = {"candidates": 0, "done": 0, "failed": 0, "lines": []}
    zernio: Any = None
    for post in store.table(db.POSTS).select("*").in_("id", sorted(only)).order("date").execute().data or []:
        ids = [i for i in (post.get("media_ids") or []) if i]
        olds = store.table(db.MEDIA).select("*").in_("id", ids).execute().data or [] if ids else []
        for old in (m for m in olds if (m.get("meta") or {}).get("design") == "comic" and m.get("status") == "done"):
            made = (store.table(db.MEDIA).select("*").eq("meta->>redraw_of", old["id"]).eq("status", "done")
                    .order("created_at", desc=True).limit(1).execute().data or [])
            new = made[0] if made and (made[0].get("meta") or {}).get("slide_urls") else old
            if new is old and not _old_frame(old):
                continue
            result["candidates"] += 1
            what = "new drawing" if new is not old else "new frame"
            label = f"{what} {post.get('date')} {post.get('slot')} {post['id'][:8]}"
            if dry:
                result["lines"].append(label)
                continue
            if post["status"] not in NO_SENDER and zernio is None:
                cl = clients if clients is not None else publisher.make_clients(publisher.load_settings(store))
                zernio = cl.get("zernio")
            why = _swap_comic(store, zernio, post, ids, old, new, now, llm)
            result["failed" if why else "done"] += 1
            result["lines"].append(f"{label}: {why or 'on the post'}")
        for old in olds:
            at = _comic_page(old) if old.get("status") == "done" else None
            if at is None:
                continue
            result["candidates"] += 1
            label = f"new comic page {post.get('date')} {post.get('slot')} {post['id'][:8]}"
            if dry:
                result["lines"].append(label)
                continue
            if post["status"] not in NO_SENDER and zernio is None:
                cl = clients if clients is not None else publisher.make_clients(publisher.load_settings(store))
                zernio = cl.get("zernio")
            why = _swap_comic(store, zernio, post, ids, old, old, now, llm, page=at)
            result["failed" if why else "done"] += 1
            result["lines"].append(f"{label}: {why or 'on the post'}")
    if result["done"]:
        db.log_event(store, "info", "post", "post.rerendered",
                     f"{result['done']} post komik diberi lukisan atau bingkai baharu (kelulusan kekal)",
                     detail={"lines": result["lines"][:40]})
    return result


def _swap_comic(store: Any, zernio: Any, post: dict[str, Any], ids: list[str], old: dict[str, Any], new: dict[str, Any],
                now: datetime, llm: Any, page: int | None = None) -> str:
    """"" when `new` (framed again first when its frame is an older one) is the post's comic, else why the post was left. With
    `page`, `new` is a carousel and only that picture of it is framed again."""
    if _sent(post) or not _in_time(post, now):
        return "already sent, or its slot is within two hours"
    meta = new.get("meta") or {}
    gone: list[str] = []
    if page is not None or _old_frame(new):
        got, why = reframe_page(store, new, page) if page is not None else reframe_comic(store, new, llm)
        if got is None:
            return why
        meta, gone = got, [p for p in meta.get("slide_paths") or [] if p and p not in got["slide_paths"]]
    if post["status"] not in NO_SENDER and (why := _swap_queued(store, zernio, post["id"], old, now)):
        return why
    if gone:
        store.table(db.MEDIA).update({"meta": meta, "generated_media_url": meta["slide_urls"][0]}).eq("id", new["id"]).execute()
        from .media_generator import _drop_files
        _drop_files(store, new["id"], gone)
    if new is not old:
        store.table(db.POSTS).update({"media_ids": [new["id"] if i == old["id"] else i for i in ids]}) \
            .eq("id", post["id"]).execute()
        store.table(db.MEDIA).update({"post_id": post["id"]}).eq("id", new["id"]).execute()
    return ""


COVERS_MINUTES = 36          # the workflow stops at 45; what is left is picked up by the next run, soonest slot first


def _cover_todo(media: dict[str, Any]) -> str:
    """What a finished ws.regulab picture set needs to sit inside Instagram's profile grid: "cover" (a square Canva carousel's
    first page is drawn again), "footer" (a 4:5 comic or poster gets its footer band again) or "" (nothing, or not this kind)."""
    from . import canva_render
    meta = media.get("meta") or {}
    if media.get("mode") != "slides" or str(meta.get("stream") or "regulab") != "regulab" or meta.get("carousel_page") \
            or not meta.get("slide_urls") or int(meta.get("grid_v") or 1) >= canva_render.GRID_V:
        return ""
    if str(meta.get("design") or "") in ("comic", "poster", "card"):
        return "footer" if len(meta["slide_urls"]) == 1 else ""
    return "cover" if meta.get("canva") and meta.get("look") in canva_render.LOOKS and len(meta["slide_urls"]) > 1 else ""


def redraw_cover(store: Any, media: dict[str, Any], brand: dict[str, Any], canva: Any) -> bytes:
    """The first picture again and nothing else: the same words, label, photograph, circle and page count in the template as it is
    now, or the same 4:5 picture with its footer band put on again. Raises when it cannot be made exactly so."""
    import requests

    from . import canva_render, carousel, house_frame
    from . import media_generator as mg
    meta = media.get("meta") or {}

    def fetch(url: str) -> bytes:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        return r.content
    if _cover_todo(media) == "footer":
        data = house_frame.refooted(old := fetch(meta["slide_urls"][0]))
        if data == old:
            raise ValueError("the picture could not be opened")
        return data
    items = [s for s in meta.get("slides") or [] if not (isinstance(s, dict) and carousel.is_follow_slide(s))]
    items = carousel.with_front_cover(items or list(meta.get("slides") or []), "regulab")
    title = str((meta["canva"].get("shortened") or {}).get("cover_title") or (items[0].get("title") if items else "") or "")
    ground, _ = mg.slide_ground(store, media)
    if str(meta.get("bg") or "none") != "none" and ground is None and not meta.get("bg_missing"):
        raise ValueError("its background photograph could not be read")
    sticker = fetch(meta["sticker_url"]) if meta.get("sticker_url") and meta.get("sticker") is not False else None
    eyebrow = mg.eyebrow_of(meta, "regulab", brand.get("regulab") or {}, {})
    plan = canva_render.plan_cover(title, look=meta["look"], eyebrow=eyebrow, total=len(meta["slide_urls"]),
                                   has_ground=bool(ground), has_sticker=bool(sticker))
    return canva_render.render(canva, plan, ground=ground, sticker=sticker, comic_art=None,
                               title=f"Semasa {media['id']} ({meta['look']}) cover")[0]


def _table_at(media: dict[str, Any]) -> tuple[int, dict[str, Any]] | None:
    """(which picture, its written slide) of a finished ws.regulab Canva carousel whose table page would come out different today:
    a must on white, or a key to a colour the table does not have. None when there is none, or its place is not certain."""
    from . import canva_render as cr
    from . import carousel
    meta = media.get("meta") or {}
    made = meta.get("canva") or {}
    pages, urls = made.get("pages") or [], meta.get("slide_urls") or []
    comics = int(meta.get("comic_pages") or 0)
    if media.get("mode") != "slides" or str(meta.get("stream") or "regulab") != "regulab" or meta.get("look") not in cr.LOOKS \
            or "heat" not in pages or "comic" in pages or made.get("verses") or int(meta.get("table_v") or 1) >= cr.TABLE_V \
            or len(urls) != len(pages) + comics + 1:                   # + 1: the follow card
        return None
    tables = [s for s in meta.get("slides") or [] if isinstance(s, dict) and not carousel.is_follow_slide(s)
              and cr.kind_of(s) == "heat" and cr.table_fits(s)]
    if len(tables) != 1:
        return None
    _, body = cr.table_parts(tables[0])
    must = any(cr.MUST.match(c) for r in body for c in r[1:])
    if not must and {"ok", "bad"} <= {cr.tone(c) for r in body for c in r[1:]}:
        return None
    return pages.index("heat") + comics, tables[0]


def redraw_table(store: Any, media: dict[str, Any], canva: Any) -> bytes:
    """The table page again and nothing else: the same words in the same template, its colours and key as they are read now."""
    from . import canva_render
    meta = media["meta"]
    at, slide = _table_at(media)
    lang = "en" if any(str((s or {}).get("foot") or "").lstrip().lower().startswith("definition")
                       for s in meta.get("slides") or [] if isinstance(s, dict)) else "bm"
    plan = canva_render.plan_table(slide, look=meta["look"], lang=lang, spot=at + 1, total=len(meta["slide_urls"]),
                                   kept=meta["canva"].get("shortened") or {})
    return canva_render.render(canva, plan, ground=None, sticker=None, comic_art=None,
                               title=f"Semasa {media['id']} ({meta['look']}) table")[0]


def run_covers(store: Any, only: set[str] | None = None, *, dry: bool = False, clients: dict[str, Any] | None = None,
               now: datetime | None = None, tables: bool = False) -> dict[str, Any]:
    """`--covers` (Wan, 25 Dec 2026: "make sure cover page fit for each platform and not cutoff/overflow"): the first picture of
    every waiting ws.regulab post brought inside what Instagram's profile grid shows. Every other picture, the caption, the
    approval and the slot stay; a queued copy is swapped after the new picture exists, and the old picture goes back when it
    cannot be. No picture credit is spent.

    `tables` (Wan, 27 Dec 2026: "Colour all four") does the same for a carousel's table page instead of its cover."""
    import hashlib
    import time

    from . import canva_render, ideas
    from .media_generator import _drop_files
    result: dict[str, Any] = {"candidates": 0, "done": 0, "failed": 0, "left": 0, "lines": []}
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").eq("stream", "regulab")
                         .in_("status", ["draft", "approved", "scheduled"]).order("date").order("slot"))
    brand = {} if dry else ideas.load_settings(store).get("brand") or {}
    canva, zernio, start = canva_render.Canva(store), None, time.monotonic()
    for post in posts:
        if (only and post["id"] not in only) or not _in_time(post, now or datetime.now(UTC)) \
                or (_sent(post) and not (only and _part_sent(post))):
            continue
        ids = [i for i in (post.get("media_ids") or []) if i]
        rows = store.table(db.MEDIA).select("*").in_("id", ids).eq("status", "done").execute().data or [] if ids else []
        for media in rows:
            found = _table_at(media) if tables else None
            what, at = ("table" if found else "", found[0] if found else 0) if tables else (_cover_todo(media), 0)
            if not what:
                continue
            result["candidates"] += 1
            label = f"{what} {post['status']} {post.get('date')} {post.get('slot')} {post['id'][:8]}"
            if dry or time.monotonic() - start > COVERS_MINUTES * 60:
                result["left"] += 1
                result["lines"].append(label + ("" if dry else ": left for the next run"))
                continue
            queued, meta = post.get("status") not in NO_SENDER, dict(media.get("meta") or {})
            why, path = "", ""
            try:
                if queued and zernio is None:
                    made = clients if clients is not None else publisher.make_clients(publisher.load_settings(store))
                    zernio = made.get("zernio")
                data = redraw_table(store, media, canva) if tables else redraw_cover(store, media, brand, canva)
                part = "table" if tables else "cover"
                path = f"{datetime.now(UTC):%Y/%m}/{media['id']}-{datetime.now(UTC):%d%H%M%S}-{part}.jpg"
                url = db.upload_generated(store, path, data, "image/jpeg")
                old = (meta.get("slide_paths") or [""])[at] if len(meta.get("slide_paths") or [""]) > at else ""
                for key, value in (("slide_urls", url), ("slide_paths", path), ("sha256", hashlib.sha256(data).hexdigest())):
                    if len(meta.get(key) or []) > at:
                        meta[key] = [*meta[key][:at], value, *meta[key][at + 1:]]
                meta["table_v" if tables else "grid_v"] = canva_render.TABLE_V if tables else canva_render.GRID_V
                fresh = (store.table(db.MEDIA).select("status,meta").eq("id", media["id"]).limit(1).execute().data or [{}])[0]
                if fresh.get("status") != "done" or (fresh.get("meta") or {}).get("slide_urls") != media["meta"]["slide_urls"]:
                    raise ValueError("it was drawn again meanwhile")
                store.table(db.MEDIA).update({"meta": meta, "generated_media_url": meta["slide_urls"][0]}) \
                    .eq("id", media["id"]).execute()
                if queued and (why := _swap_queued(store, zernio, post["id"], media, now)):
                    _restore(store, media)
                    _drop_files(store, media["id"], [path])
                elif old and old != path:
                    _drop_files(store, media["id"], [old])
            except Exception as exc:  # noqa: BLE001 - the picture it has stays
                why = f"{type(exc).__name__}: {str(exc)[:200]}"
            result["failed" if why else "done"] += 1
            result["lines"].append(f"{label}: {why or ('new table page' if tables else 'new cover')}")
    if result["done"] or result["failed"]:
        said = "halaman jadual diwarnakan semula" if tables else "muka depan muat dalam grid Instagram"
        db.log_event(store, "info", "post", "post.rerendered",
                     f"{result['done']} {said} (kelulusan kekal), {result['failed']} dibiarkan",
                     detail={"lines": result["lines"][:60]})
    return result


MISSED_PER_RUN, MISSED_TRIES = 2, 4


def retry_missed(store: Any, settings: Any = None, llm: Any = None) -> dict[str, int]:
    """Drafts Canva could not hold when they were made (meta.canva_fallback) are tried again, a couple an hour and
    MISSED_TRIES times each, until they are in Wan's format (22 Dec 2026: "Make sure all draft use the format"). Drafts only;
    `canva_only` means no picture is bought, and a try that fails leaves the draft as it was."""
    from . import canva_render
    counts = {"done": 0, "failed": 0}
    todo = [c for c in canva_candidates(store) if (c["media"].get("meta") or {}).get("canva_fallback")
            and int((c["media"].get("meta") or {}).get("canva_tries") or 0) < MISSED_TRIES][:MISSED_PER_RUN]
    if not todo or not canva_render.ready(store):
        return counts
    if settings is None:
        from .media_generator import MediaSettings
        settings = MediaSettings.load()
    if llm is None:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
    for c in todo:
        media, post = c["media"], c["post"]
        meta = {**(media.get("meta") or {})}
        meta["canva_tries"] = int(meta.get("canva_tries") or 0) + 1
        try:
            outcome = redraw_canva(store, {**media, "meta": meta}, settings, llm)      # a failure puts this meta back, counted
        except Exception as exc:  # noqa: BLE001 - one draft never stops the next
            _restore(store, {**media, "meta": meta})
            outcome = f"failed: {str(exc)[:160]}"
        counts["done" if outcome == "done" else "failed"] += 1
        log.info("format retry %s/%s on %s: %s", meta["canva_tries"], MISSED_TRIES, str(post["id"])[:8], outcome)
        if outcome != "done" and meta["canva_tries"] >= MISSED_TRIES:
            db.log_event(store, "warning", "post", "post.format_missed",
                         f"Draf {str(post.get('hook') or '')[:80]} masih bukan format Canva selepas {MISSED_TRIES} cubaan",
                         detail={"post_id": post["id"], "why": outcome[:300]})
    return counts


def need_redraw(store: Any, now: datetime | None = None) -> int:
    """How many posts a redraw would touch right now (the Telegram /redraw line and the Semasa count)."""
    return len({c["post"]["id"] for c in candidates(store, now or datetime.now(UTC))})


def run_requests(store: Any, now: datetime | None = None, clients: dict[str, Any] | None = None, settings: Any = None,
                 runner: Any = subprocess.run) -> dict[str, int]:
    """The Redraw buttons' requests (supabase/093): each pending row redraws that ONE post in place, whatever its cover,
    keeping its approval, slot and words exactly as the batch does (run). Refused, with the reason on the row, when the post is
    gone, is not ws.regulab, was already sent, is due within two hours or has no carousel. A failed redraw puts the old artwork
    back."""
    now = now or datetime.now(UTC)
    rows = store.table(REQUESTS).select("*").eq("state", "pending").order("requested_at").limit(10).execute().data or []
    counts = {"done": 0, "refused": 0}
    if not rows:
        return counts
    if clients is None:
        clients = publisher.make_clients(publisher.load_settings(store))
    for row in rows:
        post_id = row["post_id"]
        posts = store.table(db.POSTS).select("id,stream,status").eq("id", post_id).limit(1).execute().data or []
        if not posts:
            state, note = "refused", "the post no longer exists"
        elif (posts[0].get("stream") or "regulab") != "regulab":
            state, note = "refused", ("only ws.regulab carousels are redrawn here (a LinkedIn carousel has no brand cover: use "
                                      "Refresh in the editor)")
        else:
            try:
                res = run(store, now, only={post_id}, clients=clients, settings=settings, runner=runner, force=True)
            except Exception as exc:  # noqa: BLE001 - one bad request never stops the others
                res = {"candidates": 1, "done": 0, "failed": 1, "lines": [f"failed: {str(exc)[:160]}"]}
            if not res["candidates"]:
                state, note = "refused", ("nothing to redraw: it has no carousel or film, was already sent, or is due within two "
                                          "hours")
            elif res["done"]:
                state, note = "done", "redrawn in place; approval, slot and words unchanged"
            else:
                state, note = "refused", "; ".join(res["lines"])[:300] or "the redraw failed: the old artwork is back"
        done = {"state": state, "note": note[:500], "done_at": now.isoformat()}
        store.table(REQUESTS).update(done).eq("id", row["id"]).execute()
        counts[state] += 1
    return counts


def requeue_threads(store: Any, zernio: Any, now: datetime | None = None, *, dry: bool = False) -> dict[str, Any]:
    """Threads posts already in Zernio whose caption has a line of hashtags alone: Zernio sent that line as a post of its own and
    Threads refused it (11 Nov 2026, "The parameter text is required"). Each one's Zernio Threads copy is deleted and its
    Threads record cleared (the other channels stay), and the post goes back to `approved`, so the publisher makes the Threads
    post again with the tags under the words. A post due in under 20 minutes is left to run its course."""
    from . import compliance, senders
    now = now or datetime.now(UTC)
    posts = db.fetch_all(lambda: store.table(db.POSTS).select("*").in_("status", ["approved", "scheduled"]).order("date"))
    result: dict[str, Any] = {"candidates": 0, "done": 0, "failed": 0, "lines": []}
    for post in posts:
        rec = (post.get("published") or {}).get("threads")
        if not isinstance(rec, dict) or rec.get("route") != "zernio" or rec.get("status") not in ("scheduled", "error"):
            continue
        text = compliance.text_of(post, "threads", compliance.lang_of(post))
        if not senders.has_loose_tags(text):
            continue
        result["candidates"] += 1
        label = f"{post['date']} {post['slot']} {str(post['id'])[:8]}"
        if dry:
            result["lines"].append(f"would re-queue Threads: {label}")
            continue
        try:
            if zernio is None:
                raise RuntimeError("no Zernio sender is set up here")
            zernio.delete(rec["id"], rec.get("account") or "")
            left = {k: v for k, v in (post.get("published") or {}).items() if k != "threads"}
            errors = {k: v for k, v in (post.get("errors") or {}).items() if k != "threads"}
            store.table(db.POSTS).update({"published": left, "errors": errors, "status": "approved"}) \
                .eq("id", post["id"]).execute()
            result["done"] += 1
            result["lines"].append(f"{label}: Threads copy removed, queued again")
        except Exception as exc:  # noqa: BLE001 - left exactly as it was
            result["failed"] += 1
            result["lines"].append(f"{label}: NOT touched ({str(exc)[:140]})")
    if result["done"] or result["failed"]:
        db.log_event(store, "info", "post", "post.threads_requeued",
                     f"{result['done']} post Threads dihantar semula (hashtag kekal di bawah ayat), {result['failed']} dibiarkan",
                     detail={"done": result["done"], "failed": result["failed"], "lines": result["lines"][:40]})
    return result


class _NoView:
    """The no-double-post view the publisher keeps; a one-off send has none (the channel is known to be empty)."""
    cache: dict[str, Any] = {}

    def find(self, *a: Any, **k: Any) -> None:
        return None

    def claim(self, *a: Any, **k: Any) -> None:
        return None

    def add(self, *a: Any, **k: Any) -> None:
        return None


def send_now(store: Any, zernio: Any, post_id: str, channel: str, now: datetime | None = None) -> str:
    """Send ONE channel of an approved or scheduled post right now, past the publisher's 45-minute lateness rule (Wan, 11 Nov
    2026: "send it now"): for a post whose slot passed while Threads was refusing it. The channel must be empty, the post must
    pass the same blocker checks as the dry run, and the record is written as the publisher would write it. Returns a line."""
    from . import compliance, preflight
    now = now or datetime.now(UTC)
    settings = publisher.load_settings(store)
    rows = store.table(db.POSTS).select("*").eq("id", post_id).limit(1).execute().data or []
    if not rows:
        return f"no post {post_id}"
    post = rows[0]
    published = dict(post.get("published") or {})
    if post.get("status") not in ("approved", "scheduled"):
        return f"not sent: the post is {post.get('status')}"
    if published.get(channel):
        return f"not sent: {channel} already has a record ({published[channel].get('status')})"
    zacc = publisher.zernio_accounts((settings.get("channels") or {}).get("zernio") or {}).get(channel)
    if not zacc or zernio is None:
        return f"not sent: Zernio does not carry {channel} here"
    media = publisher.media_for(store, list(post.get("media_ids") or []))
    blockers = [f"{f['channel']}: {f['message']}" for f in preflight.check_post(post, media, settings)
                if f["level"] == "block" and f["channel"] in (channel, "*")]
    scan_post = {**post, "media": [publisher.scan_entry(m) for m in media if m.get("status") == "done"]}
    blockers += [f"{f['where']}: {f['msg']}" for f in compliance.scan(scan_post) if f["hard"]]
    if blockers:
        return "not sent: " + "; ".join(blockers)[:300]
    pictures = [u for m in media for u in publisher.pictures_of(m)]
    video = next((v for v in (publisher.video_of(m) for m in media) if v), None)
    alt = " ".join(str((m.get("meta") or {}).get("alt") or "") for m in media).strip()
    text = compliance.text_of(post, channel, compliance.lang_of(post))
    rec = publisher._send_buffer(zernio, _NoView(), zacc["id"], channel, text, pictures, alt, now, now, video, post["id"],
                                 route="zernio")
    published[channel] = rec
    errors = {k: v for k, v in (post.get("errors") or {}).items() if k != channel}
    patch: dict[str, Any] = {"published": published, "errors": errors}
    chans = publisher.post_channels(settings, post, has_video=bool(video))
    if chans and all(published.get(c) for c in chans):
        patch["status"] = "posted" if all(published[c].get("status") == "sent" for c in chans) else "scheduled"
    store.table(db.POSTS).update(patch).eq("id", post["id"]).execute()
    db.log_event(store, "info", "publish", "publish.sent_now", f"{channel} dihantar sekarang (slot sudah lepas): {post_id[:8]}",
                 ref_table=db.POSTS, ref_id=post["id"], detail={"channel": channel, "status": rec.get("status")})
    return f"{channel} sent now: {rec.get('status')} {rec.get('url') or ''}".strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--requests", action="store_true", help="do the Redraw buttons' pending requests (supabase/093)")
    ap.add_argument("--send-now", default="", help="send ONE channel of this post now, past the lateness rule")
    ap.add_argument("--channel", default="threads")
    ap.add_argument("--threads", action="store_true", help="queue the Threads posts that have a line of hashtags alone again")
    ap.add_argument("--canva", action="store_true", help="draw every draft's carousel and single card again in Canva only")
    ap.add_argument("--enrich", action="store_true", help="add the missing heatmap, flow chart and comic page to draft carousels")
    ap.add_argument("--posters", action="store_true", help="draw the --only posts' posters in the house design")
    ap.add_argument("--comics", action="store_true", help="the --only posts' comics: new drawing or new frame")
    ap.add_argument("--covers", action="store_true", help="waiting posts' first pictures inside Instagram's 3:4 profile grid")
    ap.add_argument("--tables", action="store_true", help="the --only posts' table pages: a must in amber, a key that fits")
    ap.add_argument("--terms", action="store_true", help="technical terms of written posts in English (terms_en.json)")
    ap.add_argument("--drafts", action="store_true", help="with --terms: drafts only")
    ap.add_argument("--words", action="store_true", help="the --only posts' stored wording fixes (word_fix.py)")
    ap.add_argument("--plain", action="store_true", help="rewrite draft carousels' captions and pages in plain words")
    args = ap.parse_args()
    store = db.client(SupabaseSettings.load())
    if args.plain:
        from . import enrich
        res = enrich.run_plain(store, dry=args.dry, only={x.strip() for x in args.only.split(",") if x.strip()} or None)
        print(f"candidates {res['candidates']}, rewritten {res['done']}, not changed {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 0
    if args.enrich:
        from . import enrich
        res = enrich.run(store, dry=args.dry, only={x.strip() for x in args.only.split(",") if x.strip()} or None)
        print(f"candidates {res['candidates']}, given new pages {res['done']}, not changed {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 0
    if args.canva:
        res = run_canva(store, dry=args.dry, only={x.strip() for x in args.only.split(",") if x.strip()} or None)
        print(f"candidates {res['candidates']}, drawn in Canva {res['done']}, kept {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 0
    if args.tables and not args.dry and not args.only.strip():
        print("--tables needs --only: name the posts")
        return 1
    if args.covers or args.tables:
        res = run_covers(store, {x.strip() for x in args.only.split(",") if x.strip()} or None, dry=args.dry, tables=args.tables)
        print(f"candidates {res['candidates']}, new {'table pages' if args.tables else 'covers'} {res['done']}, "
              f"kept {res['failed']}, left {res['left']}")
        for line in res["lines"]:
            print(" ", line)
        return 1 if res["failed"] else 0
    if args.requests:
        res = run_requests(store)
        print(f"redraw requests: {res}")
        print(f"format retries: {retry_missed(store)}")
        return 0
    if args.send_now:
        clients = publisher.make_clients(publisher.load_settings(store))
        line = send_now(store, clients.get("zernio"), args.send_now, args.channel)
        print(line)
        return 0 if " sent now" in line else 1
    if args.threads:
        clients = publisher.make_clients(publisher.load_settings(store)) if not args.dry else {}
        res = requeue_threads(store, clients.get("zernio"), dry=args.dry)
        print(f"candidates {res['candidates']}, queued again {res['done']}, kept {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 1 if res["failed"] else 0
    only = {x.strip() for x in args.only.split(",") if x.strip()} or None
    if args.terms:
        res = run_terms(store, dry=args.dry, only=only, drafts=args.drafts)
        print(f"candidates {res['candidates']}, done {res['done']}, kept {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 0
    if (args.posters or args.comics or args.words) and not only:
        print("--posters, --comics and --words need --only: name the posts")
        return 1
    if args.words:
        from . import word_fix
        res = word_fix.run(store, only or set(), dry=args.dry)
        print(f"candidates {res['candidates']}, fixed {res['done']}, not fixed {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 1 if res["failed"] else 0
    if args.comics:
        from . import ai_config
        from .config import LLMSettings
        from .llm import LLM
        llm = None if args.dry else LLM(ai_config.llm_for(store, LLMSettings.load(), job="ideas"))
        res = run_comics(store, only or set(), dry=args.dry, llm=llm)
        print(f"candidates {res['candidates']}, given the new drawing {res['done']}, kept {res['failed']}")
        for line in res["lines"]:
            print(" ", line)
        return 1 if res["failed"] else 0
    res = run(store, dry=args.dry, only=only, posters=args.posters)
    print(f"candidates {res['candidates']}, redrawn {res['done']}, kept {res['failed']}")
    for line in res["lines"]:
        print(" ", line)
    return 1 if res["failed"] and not args.dry else 0

if __name__ == "__main__":
    sys.exit(main())
