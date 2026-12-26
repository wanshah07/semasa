"""The daily backup of Semasa's own data to Wan's Google Drive (Wan, 26 Dec 2026: "Build stages 1 and 2", the planner's stage 2).

Once a day (backup.yml, 04:35 MYT, woken by the database clock of supabase/114): every table in TABLES is read whole, written
as one JSON file a table in one zip, put for a minute in the private bucket `semasa-private`, and copied from a signed link
into Drive under Semasa/Sandaran/<YYYY>/<MM> through the connection the receipts already use (receipts.Drive). The zip is then
removed from the bucket.

TABLES is a list of what goes in, not of what stays out: a table somebody adds later that holds a key can never slip into a
file. Never in it: the tables of keys, sign-ins and tokens, the private calendar link, and what the scrapers can read again
(headlines, the regulatory feed, the logs and the API usage). SECRET takes any key-like field out of the settings.

A day already backed up is not done twice. Files this job uploaded itself, older than KEEP_DAYS and not the first of their
month, are moved to Drive's bin; it touches no other file. settings.backup says when, how big and, when a try failed, why (the
planner's last line).

How to put it back: ops/RESTORE.md. The public log prints counts only."""

from __future__ import annotations

import io
import json
import os
import re
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

from . import db, receipts
from .log import get_logger

log = get_logger("semasa.backup")
MYT = timedelta(hours=8)
KEY = "backup"
BUCKET = "semasa-private"
ROOT = "Semasa/Sandaran"
KEEP_DAYS = 31
LINK_SECONDS = 900
# table → the column it is read in order of (paging needs one that is unique)
TABLES: dict[str, str] = {
    **dict.fromkeys(
        (
            "semasa_posts",
            "semasa_ideas",
            "media_generations",
            "semasa_faqs",
            "semasa_motions",
            "semasa_videos",
            "semasa_fragrances",
            "semasa_valorith_posts",
            "semasa_prompts",
            "semasa_hook_styles",
            "semasa_writing_styles",
            "semasa_canvas",
            "semasa_brain_entries",
            "semasa_brain_inbox",
            "semasa_brain_docs",
            "semasa_brain_asks",
            "semasa_doc_templates",
            "memories",
            "semasa_clients",
            "semasa_projects",
            "semasa_billing_docs",
            "semasa_billing_events",
            "semasa_crm_contacts",
            "semasa_crm_activities",
            "semasa_crm_campaigns",
            "semasa_crm_outbox",
            "semasa_businesses",
            "semasa_subscriptions",
            "semasa_receipts",
            "semasa_transactions",
            "semasa_plans",
            "semasa_renewals",
            "semasa_suppliers",
            "semasa_supplier_docs",
            "semasa_leads",
            "semasa_post_metrics",
            "semasa_publish_log",
            "semasa_tech_items",
            "semasa_chat_threads",
            "semasa_chat_messages",
        ),
        "id",
    ),
    "semasa_billing_counters": "prefix",
    "semasa_tax_years": "year",
    "semasa_planner": "key",
    "semasa_settings": "key",
}
PRIVATE_ROWS = {"semasa_planner": {"feed", "digest"}}  # the calendar link and the worker's key
SECRET = re.compile(r"(secret|token|api_?key|password|refresh|credential|cookie|authorization)", re.I)


def scrub(value: Any) -> Any:
    """The same settings value without anything named like a key."""
    if isinstance(value, dict):
        return {k: "[dibuang]" if SECRET.search(str(k)) and isinstance(v, str) and v else scrub(v) for k, v in value.items()}
    return [scrub(v) for v in value] if isinstance(value, list) else value


def read_all(store: Any) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """({table: rows}, [tables that could not be read])."""
    out: dict[str, list[dict[str, Any]]] = {}
    bad: list[str] = []
    for table, order in TABLES.items():
        try:
            rows = db.fetch_all(lambda table=table, order=order: store.table(table).select("*").order(order))
        except Exception as exc:  # noqa: BLE001 - one table must not cost the others their backup
            log.warning("%s was not read (%s)", table, type(exc).__name__)
            bad.append(table)
            continue
        rows = [r for r in rows if r.get("key") not in PRIVATE_ROWS.get(table, ())]
        out[table] = [scrub(r) for r in rows] if table == "semasa_settings" else rows
    return out, bad


def pack(data: dict[str, list[dict[str, Any]]], now: datetime, bad: list[str] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        about = {
            "made": now.isoformat(),
            "tables": {k: len(v) for k, v in data.items()},
            "not_read": bad or [],
            "restore": "ops/RESTORE.md in the Semasa repo",
        }
        z.writestr("_about.json", json.dumps(about, ensure_ascii=False, indent=2))
        for table, rows in data.items():
            z.writestr(f"{table}.json", json.dumps(rows, ensure_ascii=False, default=str))
    return buf.getvalue()


def stale(files: list[dict[str, Any]], today: str) -> list[dict[str, Any]]:
    """The files old enough to go: past KEEP_DAYS, and not the first one of their month (that one is kept)."""
    first: dict[str, str] = {}
    for f in sorted(files, key=lambda f: f["day"]):
        first.setdefault(f["day"][:7], f["id"])
    limit = (datetime.fromisoformat(today) - timedelta(days=KEEP_DAYS)).date().isoformat()
    return [f for f in files if f["day"] < limit and first[f["day"][:7]] != f["id"]]


def _setting(store: Any) -> dict[str, Any]:
    rows = store.table(db.SETTINGS).select("value").eq("key", KEY).execute().data or []
    return rows[0]["value"] if rows and isinstance(rows[0].get("value"), dict) else {}


def run(store: Any, drive: Any = None, now: datetime | None = None, force: bool = False) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    here = now + MYT
    day = here.date().isoformat()
    was = _setting(store)
    if was.get("day") == day and not force:
        return {"done": False, "why": "today is backed up"}

    def say(value: dict[str, Any]) -> None:
        store.table(db.SETTINGS).upsert({"key": KEY, "value": value}, on_conflict="key").execute()

    path = f"backup/semasa-{day}-{here:%H%M%S}.zip"
    bucket = store.storage.from_(BUCKET)
    try:
        if drive is None:
            cfg = receipts.load_settings(store)
            if not cfg.get("drive_account"):  # more than one Drive is connected: never the default one by accident
                raise RuntimeError("settings.receipts.drive_account does not say whose Google Drive")
            if (drive := receipts.make_drive(cfg)) is None:
                raise RuntimeError("no Google Drive: COMPOSIO_CONSUMER_KEY is missing")
        data, bad = read_all(store)
        if not data.get("semasa_posts") or not data.get("semasa_settings"):
            raise RuntimeError("the database gave no posts or no settings: nothing was saved over a good backup")
        blob = pack(data, now, bad)
        bucket.upload(path, blob, {"content-type": "application/zip"})
        link = bucket.create_signed_url(path, LINK_SECONDS)
        out = drive.file(
            url=link.get("signedURL") or link.get("signedUrl"),
            name=f"semasa-{day}.zip",
            segments=[*ROOT.split("/"), day[:4], day[5:7]],
            types=["application/zip", "application/octet-stream"],
        )
    except Exception as exc:  # noqa: BLE001 - say it on the page, keep the last good one
        why = re.sub(r"https?://\S+", "[pautan]", f"{type(exc).__name__}: {str(exc)}")[
            :200
        ]  # a signed link is never written down
        say({**was, "error": why, "tried": now.isoformat()})
        db.log_event(store, "warn", "system", "backup.failed", f"Sandaran ke Google Drive gagal: {why}")
        return {"done": False, "why": why, "failed": True}
    finally:
        try:
            bucket.remove([path])
        except Exception as exc:  # noqa: BLE001 - it was never uploaded, or the next line of housekeeping is by hand
            log.info("the staged zip was not removed (%s)", type(exc).__name__)
    files = [*(f for f in was.get("files") or [] if f.get("day") != day or force), {"id": out["file_id"], "day": day}]
    for f in stale(files, day):
        try:
            drive.bin(f["id"])
            files.remove(f)
        except Exception as exc:  # noqa: BLE001 - tried again tomorrow
            log.info("an old backup was not moved to the bin (%s)", type(exc).__name__)
    rows = sum(len(v) for v in data.values())
    say(
        {
            "day": day,
            "at": now.isoformat(),
            "url": out.get("url") or "",
            "bytes": len(blob),
            "tables": len(data),
            "rows": rows,
            "not_read": bad,
            "files": files,
            **({"error": f"tidak dibaca: {', '.join(bad)}"} if bad else {}),
        }
    )
    db.log_event(
        store,
        "info",
        "system",
        "backup.done",
        f"Sandaran ke Google Drive: {len(data)} jadual, {rows} baris, {len(blob) / 1e6:.1f} MB",
    )
    return {"done": True, "tables": len(data), "rows": rows, "bytes": len(blob), "not_read": len(bad)}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = run(db.client(), force="--force" in argv)
    print(json.dumps({k: v for k, v in out.items() if k != "why"}))
    if out.get("failed"):
        print(f"::error::backup: {out['why']}")
    return 1 if out.get("failed") else 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    sys.exit(main())
