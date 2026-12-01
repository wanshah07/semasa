"""Valorith's Instagram, from a saved Wangian design (Wan, 1 Dec 2026: "buatkan untuk wangian"; voice: "Bahasa Malaysia
santai"; when: "Wan pilih tarikh dan masa semasa Approve").

THE FLOW. Wan keeps a design in the Wangian tab (fragrance.py) and presses "Hantar ke Valorith": a `semasa_valorith_posts`
row is born `writing` (supabase/100). `write_captions` (the worker, which holds the writer) turns it into a `draft` with a
caption in Bahasa Malaysia santai. Wan edits it, picks the moment and Approves; the DATABASE stamps who approved it and
sends an approved row that is later edited back to draft. `run` (the publisher's clock) then hands an approved row whose
moment has come to Zernio's Valorith Instagram account (`channels.zernio.extra.valorith_instagram`, login 4) and records
`scheduled`, `posted` or `failed`.

WHAT IT NEVER DOES. It never approves (only a person's click can, and the database enforces it). It never retries a failed
send on its own: a send that errored may still have created the post, and a second one would be a duplicate on a brand's
feed, so a failed row waits for Wan, who writes it again. It never sends while the publishing switch is shut or `paused`. It
claims nothing the perfume's own claims list does not carry (a fragrance is a cosmetic: "tahan lama" needs its evidence),
and it posts a PICTURE only: Zernio's TikTok takes a film, so TikTok is not offered here. Never raises: one bad row leaves
the others and the rest of the run alone."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import compliance, db, fragrance, publisher
from .log import get_logger

log = get_logger("semasa.valorith")

TABLE = "semasa_valorith_posts"
ACCOUNT = "valorith_instagram"          # settings.channels.zernio.extra
CAPTION_MAX = 1500                      # Instagram allows 2200; a perfume caption is a few lines
BATCH = 3                               # captions written a run

SYSTEM = """You write the caption of an Instagram post for Valorith (valorith.my), a Malaysian perfume brand. The post is ONE
picture: an ad design for a perfume, made with our own bottle in it. Wan reads and edits the caption
before anything is posted.

VOICE (Wan, 1 Dec 2026: "Bahasa Malaysia santai"): casual and warm Bahasa Malaysia, the way a friend who loves perfume
talks, short lines, a few English words where Malaysians really say them (notes, scent, extrait). MALAYSIAN Malay
only, never Bahasa Indonesia: boleh not bisa, syarikat not perusahaan, kualiti not kualitas. No stiff or corporate
phrasing, no hype, no capital letters shouting.

WHAT YOU MAY SAY. Only what is given below: the name, the concentration, the size, the scent notes (top, heart, base)
and the mood. Paint the scent and the feeling with them in two to four short lines, one sense at a time. Do NOT add a
note that is not listed. Do NOT say how long it lasts, that it is "tahan lama", "premium", "terbaik" or "No. 1", that
it is unisex, halal, alcohol-free, natural or safe, or anything about the skin or health, UNLESS it is in the APPROVED
CLAIMS list. A claim marked with an asterisk carries its footnote on its own line. No price, no discount, no offer, no
link, no "beli sekarang" and no way to order: Wan adds those himself if he wants them. Never compare with another
brand or perfume, and never name one.

SHAPE. One short opening line that makes someone stop (a scent image, not a question template). Then the lines above.
Then one closing line. Then 3 to 5 hashtags on the last line (#valorith first, then #wangian or #perfume and the
perfume's own name). One to three emoji at most, never as bullets. At most 900 characters in all.

Answer with ONE JSON object: {"caption": "..."}"""


def prompt(p: dict[str, Any]) -> str:
    """What the writer is told about the perfume: only the fields Wan filled in."""
    claims = [str(c).strip() for c in (p.get("claims") or []) if str(c).strip()]
    rows = [("BRAND", p.get("brand") or "Valorith"), ("NAME", p.get("name")), ("CONCENTRATION", p.get("concentration")),
            ("SIZE", p.get("size")), ("SCENT NOTES", p.get("notes")), ("MOOD", p.get("mood")),
            ("APPROVED CLAIMS", "; ".join(claims) if claims else "none: make no claim at all"), ("FOOTNOTE", p.get("footnote"))]
    return "\n".join(f"{k}: {v}" for k, v in rows if str(v or "").strip())


def clean(raw: Any, perfume: dict[str, Any]) -> str:
    """The caption, or "" when it cannot be used: empty, over the length, or Indonesian. A caption that leaves a hashtag line is
    kept; nothing else is changed here."""
    text = str((raw or {}).get("caption") if isinstance(raw, dict) else "").strip()
    if not text or len(text) > CAPTION_MAX:
        return ""
    if compliance.indo_hits(text, []):
        return ""
    return text


def write_captions(store: Any, llm: Any, limit: int = BATCH) -> int:
    """Write the caption of every `writing` row (oldest first). A failure leaves the row a draft with an empty caption and the
    reason, so Wan can press the rewrite or write it himself. Returns how many captions were written."""
    try:
        rows = (store.table(TABLE).select("*").eq("status", "writing").order("created_at").limit(limit).execute().data or [])
    except Exception as exc:  # noqa: BLE001 - the table is not there yet (100 not run): nothing to write
        log.info("valorith captions skipped: %s", str(exc)[:100])
        return 0
    done = 0
    for r in rows:
        try:
            perfume = fragrance.load_product(store, r["fragrance_id"]) if r.get("fragrance_id") else {}
            out = llm.chat_json(SYSTEM, prompt(perfume), max_tokens=700)
            caption = clean(out, perfume)
            if not caption:
                raise ValueError("the writer gave no usable caption (empty, over the length or in Indonesian)")
            store.table(TABLE).update({"caption": caption, "status": "draft", "error": None}).eq("id", r["id"]).execute()
            done += 1
        except Exception as exc:  # noqa: BLE001
            log.warning("valorith caption %s failed: %s", str(r.get("id"))[:8], str(exc)[:160])
            store.table(TABLE).update({"status": "draft", "error": f"kapsyen tidak dapat ditulis: {str(exc)[:200]}"}).eq(
                "id", r["id"]).execute()
    if done:
        db.log_event(store, "info", "valorith", "valorith.caption", f"Valorith: {done} kapsyen ditulis; menunggu semakan anda")
    return done


def _due(row: dict[str, Any], now: datetime) -> bool:
    try:
        at = datetime.fromisoformat(str(row.get("due_at")).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return False
    return at.tzinfo is not None and at <= now


def _outcome(post: dict[str, Any]) -> tuple[str, str]:
    """(status, error) of what Zernio answered: sent is posted, an error is failed with its words, anything else is handed
    over."""
    st = str(post.get("status") or "").lower()
    if st in ("sent", "published", "posted"):
        return "posted", ""
    if st in ("error", "failed"):
        return "failed", str(post.get("error") or post.get("message") or "Zernio refused the post")[:300]
    return "scheduled", ""


def run(store: Any, settings: dict[str, Any] | None = None, now: datetime | None = None, hub: Any = None) -> dict[str, int]:
    """Send the approved rows whose moment has come, and settle the ones handed over. Never raises."""
    now = now or datetime.now(UTC)
    counts = {"sent": 0, "settled": 0, "failed": 0, "held": 0}
    try:
        settings = settings if settings is not None else publisher.load_settings(store)
        if not publisher.publishing_on(settings, now):
            return counts                                   # the switch is shut or paused: nothing is sent, nothing moves
        zcfg = ((settings.get("channels") or {}).get("zernio")) or {}
        acc = publisher.zernio_extra_accounts(zcfg).get(ACCOUNT)
        if not acc:
            return counts
        hub = hub if hub is not None else publisher.zernio_hub(zcfg)
        if hub is None or acc["id"] not in hub.by_account:
            return counts                                   # no key 4 in this run's environment: inert, as designed
        rows = (store.table(TABLE).select("*").in_("status", ["approved", "scheduled"]).execute().data or [])
    except Exception as exc:  # noqa: BLE001
        log.info("valorith run skipped: %s", str(exc)[:120])
        return counts
    for r in rows:
        try:
            if r["status"] == "scheduled":
                post = hub.get(str(r["zernio_id"]), acc["id"])
                status, err = _outcome(post)
                if status != "scheduled":
                    store.table(TABLE).update({"status": status, "error": err or None,
                                               "published": {**(r.get("published") or {}), "status": status,
                                                             "at": now.isoformat()}}).eq("id", r["id"]).execute()
                    counts["settled"] += 1
                continue
            if not _due(r, now):
                counts["held"] += 1
                continue
            if r.get("zernio_id"):
                # it already reached Zernio once (a failure settled after the send, then "Cuba lagi"): never a second send
                why = f"Sudah dihantar ke Zernio ({r['zernio_id']}): semak Instagram Valorith dahulu. Tidak dihantar lagi."
                store.table(TABLE).update({"status": "failed", "error": why}).eq("id", r["id"]).execute()
                counts["failed"] += 1
                continue
            fresh = (store.table(TABLE).select("status").eq("id", r["id"]).limit(1).execute().data or [{}])[0]
            if fresh.get("status") != "approved":
                continue                                    # taken back since the read: never sent
            post = hub.create(acc["id"], "instagram", str(r["caption"]), [str(r["picture_url"])], str(r.get("alt") or ""), None)
            pid = str(post.get("id") or "")
            if not pid:
                raise RuntimeError("Zernio answered with no post id")
            # write the id FIRST: a crash after the send must never lead to a second send
            store.table(TABLE).update({"zernio_id": pid, "status": "scheduled",
                                       "published": {"id": pid, "at": now.isoformat()}}).eq("id", r["id"]).execute()
            counts["sent"] += 1
            try:
                post = hub.confirm(pid, account_id=acc["id"])
            except Exception as exc:  # noqa: BLE001 - unconfirmed: the next run settles it
                log.info("valorith %s not confirmed yet: %s", str(r["id"])[:8], str(exc)[:100])
                continue
            status, err = _outcome(post)
            if status != "scheduled":
                store.table(TABLE).update({"status": status, "error": err or None}).eq("id", r["id"]).execute()
                counts["settled"] += 1
        except Exception as exc:  # noqa: BLE001 - one row's failure never stops the others; it waits for Wan
            counts["failed"] += 1
            log.warning("valorith post %s failed: %s", str(r.get("id"))[:8], str(exc)[:160])
            try:
                store.table(TABLE).update({"status": "failed", "error": str(exc)[:300]}).eq("id", r["id"]).execute()
            except Exception:  # noqa: BLE001
                pass
    if counts["sent"] or counts["failed"] or counts["settled"]:
        db.log_event(store, "info" if not counts["failed"] else "warn", "valorith", "valorith.run",
                     f"Valorith Instagram: {counts['sent']} dihantar, {counts['settled']} disahkan, {counts['failed']} gagal")
    return counts
