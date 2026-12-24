"""The three Studio duties that read Wan's own sources, run from one place (sources.yml): Reddit and YouTube
(community.py), the OneDrive reference folders (folders.py) and MYRA's daily sheet (myra.py). Brought over 30 Sep 2026
("port all three before Friday"), before ws.regulab Studio's Routines are switched off on Fri 2 Oct.

What they produce is FEED ROWS in `semasa_watch` (sections `reddit`, `youtube`, `threads`, `folder`, `myra`), never
ideas, never drafts, never anything approved: Wan reads them in the page and clicks "Jadikan idea", or autofill (which
is off until Fri 2 Oct 20:00 MYT) writes an idea for an empty slot from them, and either way the result is a draft that
waits for his Approve. That is Studio's own rule 9 ("the sweep writes only to ideas, never to drafts"), kept.

This is a duplicate READ of what Studio's Routines still read until Friday 19:45 MYT, not a duplicate SCHEDULE: nothing
here posts, and nothing here is approved.

    python -m semasa.intake            # write the rows
    SOURCES_DRY=1 python -m semasa.intake   # read and judge, write nothing (no SQL needed)
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from . import (
    api_status,
    community,
    db,
    experts,
    folders,
    leads,
    myra,
    reddit_web,
    social_pace,
    social_web,
    threads_api,
    threads_web,
    watch,
)
from .log import get_logger

log = get_logger("semasa.intake")

WATCH = "semasa_watch"
KEY = "sources"                     # semasa_settings row: Wan's overrides, and the last run's report
# what is loud now is kept 72 hours (Wan, 12 Nov 2026); the folder bank is not pruned
# Facebook and Instagram are read by hashtag, and a hashtag page shows its TOP posts, which are rarely younger than three days:
# a 72-hour window kept none of the three Instagram posts Wan's own check read (14 Nov 2026), so these two keep 14 days
KEEP_HOURS = {"reddit": 72, "youtube": 72, "threads": 72, "facebook": 14 * 24, "instagram": 14 * 24, "myra": 45 * 24,
              "expert": 45 * 24, "website": 45 * 24, "linkedin": 45 * 24}

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "community": {
        "enabled": True, "subreddit": "malaysia", "window": "week", "limit": 15, "keep": 10, "hours": 72,
        # 19 terms, measured live on 30 Sep 2026: seven found 1 thread a week, these find 3 and 20 of 22 a month.
        # Past about 20 terms Reddit stops matching and hands back the subreddit's general top, so community.py caps it.
        "terms": ["halal", "kosmetik", "skincare", "sunscreen", "NPRA", "supplement", "label",
                  "KKM", "BKKM", "JAKIM", "makanan", "ubat", "racun", "kulit", "haram", "recall", "serum", "vitamin",
                  "cosmetic"],
        "youtube": {"enabled": True, "hours": 72, "max_results": 8,
                    "queries": ["sunscreen skincare Malaysia", "halal certification Malaysia", "kosmetik NPRA"]},
        # "accounts": handles to read in full (no @), a watchlist like the KKM scraper's Targets;
        # "web": false turns the browser read off
        # Wan's own accounts and pages: a post of theirs is never "what people are arguing about" (Threads, Facebook, Instagram)
        "own_accounts": ["wsregulab", "ws.regulab", "valorith", "facerinna"],
        # Facebook and Instagram are read by hashtag: "queries" are turned into #tags (no spaces). Instagram needs a saved login.
        "facebook": {"enabled": True, "hours": 14 * 24, "accounts": [],
                     "queries": ["halal", "kosmetik", "cosmetic"]},
        # accounts are the dependable route on Instagram (a hashtag page shows its top posts, mostly old); Wan, 24 Nov 2026
        "instagram": {"enabled": True, "hours": 14 * 24, "accounts": ["labmuffinbeautyscience", "moskinlab"],
                      "queries": ["halal", "kosmetik", "cosmetic"]},
        "threads": {"enabled": True, "hours": 72, "max_results": 8, "accounts": [],
                    "queries": ["halal kosmetik", "sunscreen", "sijil halal"]},
    },
    "folders": {
        "enabled": True, "use_writer": True, "root": "/40. HERMES", "account": "Muhammad-Ridzuan",
        "domains": {"kosmetik": "Cosmetic", "kajian_kes": "Cosmetic Case Studies", "halal_my": "Halal", "fatwa": "Fatwa",
                    "farmaseutikal": "Farmaseutikal", "makanan": "Food"},
        "urgent": "urgent post", "angles_per_file": 8, "files_per_run": 3, "matrix_pool": 8,
    },
    # Expert Content: the handles and categories live in their own settings row (experts.py); this is only the switch
    "experts": {"enabled": True},
    # Wan's own lists for LinkedIn ideas (own_links.py, 16 Nov 2026): pages that list what is new, LinkedIn posts he pasted,
    # and LinkedIn company pages to watch (only posts with at least `min_reactions`, from the last `days`, are shown)
    "websites": {"enabled": True, "sites": [], "max_new": 20},
    "linkedin": {"enabled": True, "posts": [], "pages": [], "min_reactions": 50, "days": 30},
    "myra": {
        "enabled": True, "spreadsheet_id": "15GMFlA5IXSc453oV3CRwLS7HJcUaGILBD1t-IwKhMaI",
        "account": "googlesheets_serau-tucker", "range": "Sheet1!A1:G500", "days": 10, "per_run": 8,
    },
}


class NeedsMigration(RuntimeError):
    pass


def merged(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        return {**{k: merged(base[k], over[k]) if k in over else base[k] for k in base},
                **{k: v for k, v in over.items() if k not in base}}
    return base if over is None else over


def load_config(store: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = store.table(db.SETTINGS).select("value").eq("key", KEY).execute().data or []
    stored = (rows[0].get("value") if rows else None) or {}
    over = {k: v for k, v in stored.items() if k in DEFAULTS}
    return merged(DEFAULTS, over), stored


def have(store: Any, urls: list[str]) -> set[str]:
    out: set[str] = set()
    for chunk in db._in_filter_chunks(urls):
        out |= {r["url"] for r in (store.table(WATCH).select("url").in_("url", chunk).execute().data or [])}
    return out


def used(store: Any, urls: list[str]) -> set[str]:
    """Addresses an idea already carries: the feed's own test for 'this one has been used'."""
    out: set[str] = set()
    for chunk in db._in_filter_chunks(urls):
        rows = store.table(db.IDEAS).select("source_url").in_("source_url", chunk).execute().data or []
        out |= {r["source_url"] for r in rows}
    return out


def write(store: Any, rows: list[dict[str, Any]], dry: bool) -> int:
    if not rows or dry:
        return len(rows)
    written = 0
    try:
        for i in range(0, len(rows), 50):
            res = store.table(WATCH).upsert(rows[i:i + 50], on_conflict="url", ignore_duplicates=True).execute()
            written += len(res.data or [])
    except Exception as exc:  # noqa: BLE001
        if "section_check" in str(exc) or "check constraint" in str(exc).lower():
            raise NeedsMigration("supabase/024_sources.sql has not been run in the SQL editor yet") from exc
        raise
    return written


# --- the three duties -------------------------------------------------------------------------------------------------

def without_expert_accounts(store: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    """The community config minus the Facebook and Instagram accounts the EXPERT sweep reads (Expert Content, experts.py). An
    account read by both opened its page twice a sweep (a second use of the saved login), and the community sweep, which runs
    first, claimed its posts under the Instagram section, so the expert's category stayed empty (26 Nov 2026). Never raises: no
    experts row means nothing is taken out."""
    try:
        cats = experts.categories(experts.load(store))
    except Exception as exc:  # noqa: BLE001 - the sweep goes on with every account it was given
        log.info("expert accounts not read (%s)", str(exc)[:100])
        return cfg
    out = dict(cfg)
    for platform in ("facebook", "instagram"):
        mine = {experts.account_of(h, platform).lower() for c in cats for h in c["handles"] if platform in h["platforms"]}
        opts = cfg.get(platform)
        if mine and isinstance(opts, dict) and opts.get("accounts"):
            out[platform] = {**opts, "accounts": [a for a in opts["accounts"] if str(a).strip().lstrip("@").lower() not in mine]}
    return out


def do_community(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    forced = bool(cfg.get("_forced"))                  # "Sweep now" on the page waives the rest between reads (social_pace.py)
    resting: dict[str, str] = {}                       # platform -> why it was not read this sweep
    # Reddit: Wan's own saved login first (reddit_web.py, 24 Nov 2026: the shared Composio app answers 429 every run); the shared
    # app is asked only when no login is saved or the login read gave nothing, and a failed login read is reported by name
    own, own_why = reddit_web.fetch(cfg, now)
    raw = community.fetch(client, cfg, reddit=not own)
    if own:
        raw["posts"], raw["reddit_error"], raw["reddit_via"] = own, "", "login"
    elif own_why:
        shared = raw.get("reddit_error") or ""
        raw["reddit_error"] = f"own login: {own_why}" + (f"; shared app: {shared}" if shared else "")
        raw["reddit_via"] = "shared app" if raw.get("posts") else ""
    else:
        raw["reddit_via"] = "shared app"
    if (cfg.get("threads") or {}).get("enabled") is not False and not raw.get("threads"):
        # Composio's shared Threads app has no keyword-search permission; Wan's own app (supabase/080) is asked next
        own, why = threads_api.fetch(store, cfg, now)
        if own:
            raw["threads"], raw["threads_error"] = own, ""
        elif why:
            raw["threads_error"] = why
        if not raw.get("threads"):
            # no search permission anywhere: read the public pages in a browser, as the KKM complaint scraper does, unless the
            # saved login is resting (social_pace.py: a minimum gap between sweeps keeps it alive; "Sweep now" overrides)
            until = social_pace.next_read(store, cfg, "threads", now, forced)
            if until:
                resting["threads"] = social_pace.rest_note("threads", until)
            else:
                seen, why = threads_web.fetch(cfg, now)
                if not dry:
                    social_pace.mark(store, "threads", now)
                if seen:
                    raw["threads"], raw["threads_error"] = seen, ""
                elif why and not raw.get("threads_error"):
                    raw["threads_error"] = why
    cfg = without_expert_accounts(store, cfg)
    for platform in ("facebook", "instagram"):
        # read in a browser (social_web.py); each says so by name when the platform shows a login wall
        if (cfg.get(platform) or {}).get("enabled") is not False:
            until = social_pace.next_read(store, cfg, platform, now, forced) if platform == "instagram" else None
            if until:
                raw[platform], raw[f"{platform}_error"] = [], ""
                resting[platform] = social_pace.rest_note(platform, until)
                continue
            got, why = social_web.fetch(platform, cfg, now)
            if platform == "instagram" and not dry:
                social_pace.mark(store, platform, now)
            raw[platform], raw[f"{platform}_error"] = got, why
    window = int(cfg.get("hours") or community.WINDOW_HOURS)
    cands = community.candidates(raw, now, window)
    cands += community.thread_candidates(raw, now, window)
    cands += community.facebook_candidates(raw, now, int((cfg.get("facebook") or {}).get("hours") or window))
    cands += community.instagram_candidates(raw, now, int((cfg.get("instagram") or {}).get("hours") or window))
    if not dry:
        try:                                           # somebody may be asking for our own service: leads.py
            leads.offer(store, cands, now)
        except Exception as exc:  # noqa: BLE001 - the feed does not depend on it
            log.warning("posts not handed to the lead finder: %s", type(exc).__name__)
    known = have(store, [c["url"] for c in cands])
    fresh = [c for c in cands if c["url"] not in known]
    by: dict[str, list[dict[str, Any]]] = {"reddit": [], "youtube": [], "threads": [], "facebook": [], "instagram": []}
    for c in fresh:
        by[c["platform"]].append(c)
    keep = int(cfg.get("keep") or 10)
    batch = [c for name in by for c in by[name][:keep]]
    kept, rejected = community.annotate(llm, batch)
    rows = [community.to_row(r) for r in kept] + [community.tombstone(r) for r in rejected]
    write(store, rows, dry)
    rep = {"read": {"reddit": len(raw.get("posts") or []), "youtube": len(raw.get("videos") or []),
                    "threads": len(raw.get("threads") or []), "facebook": len(raw.get("facebook") or []),
                    "instagram": len(raw.get("instagram") or [])},
           "new": len(fresh),
           "shown": {p: sum(1 for r in kept if r["platform"] == p) for p in by},
           "hidden": len(rejected), "reddit_error": raw.get("reddit_error") or None,
           "reddit_via": raw.get("reddit_via") or None,
           "youtube_error": raw.get("youtube_error") or None, "threads_error": raw.get("threads_error") or None,
           "facebook_error": raw.get("facebook_error") or None, "instagram_error": raw.get("instagram_error") or None,
           # what each browser read saw (found, too old, the page it landed on): why a source read nothing, in the report
           "facebook_stats": social_web.stats_text("facebook") or None,
           "instagram_stats": social_web.stats_text("instagram") or None}
    for name, note in resting.items():                 # a resting platform keeps what its last real sweep read: its light stays
        rep["read"][name] = social_pace.carried_read(store, name)
        rep[f"{name}_stats"] = note
    if resting:
        rep["resting"] = resting
        log.info("resting: %s", "; ".join(resting.values()))
    if raw.get("youtube_error"):
        log.warning("YouTube: %s (Reddit carries on)", raw["youtube_error"])
    if raw.get("reddit_error"):
        log.warning("Reddit: %s (YouTube and the rest carry on)", raw["reddit_error"])
    for name in ("threads", "facebook", "instagram"):
        if raw.get(f"{name}_error"):
            log.warning("%s: %s (the other sources carry on)", name.title(), raw[f"{name}_error"])
    return rep


def known_folder_rows(store: Any) -> dict[str, Any]:
    rows = store.table(WATCH).select("url,raw,dismissed").eq("section", "folder").limit(3000).execute().data or []
    mined: set[str] = set()
    matrix_files: set[str] = set()
    matrix_rows: dict[str, set[int]] = {}
    matrix_urls: list[str] = []
    for r in rows:
        fid = folders.file_id_of(r["url"])
        if not fid:
            continue
        mined.add(fid)
        raw = r.get("raw") or {}
        if raw.get("matrix"):
            matrix_files.add(fid)
            matrix_rows.setdefault(fid, set()).add(int(raw.get("row") or 0))
            if not r.get("dismissed"):
                matrix_urls.append(r["url"])
    return {"mined": mined, "matrix_files": matrix_files, "matrix_rows": matrix_rows, "matrix_urls": matrix_urls}


def do_folders(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    listing = folders.list_files(client, cfg, now)
    files = {f["id"]: f for f in listing.get("files") or []}
    known = known_folder_rows(store)
    pool_left = len(known["matrix_urls"]) - len(used(store, known["matrix_urls"]))
    want = max(0, int(cfg.get("matrix_pool") or 8) - pool_left)
    todo, matrix_files = folders.plan(list(files.values()), known, int(cfg.get("files_per_run") or 3))
    refill = [f for f in matrix_files if want > 0]
    skip = sorted({n for rows in known["matrix_rows"].values() for n in rows})
    rep: dict[str, Any] = {"listed": len(files), "mined": 0, "angles": 0, "matrix_rows": 0, "errors": listing.get("errors") or [],
                           "waiting": max(0, len([f for f in files.values() if f["id"] not in known["mined"]]) - len(todo))}
    if not todo and not refill:
        return rep
    per_file = int(cfg.get("angles_per_file") or 8)
    docs = folders.read_files(client, cfg, todo + refill, {"skip": skip, "want": max(want, 1)})
    for d in docs.get("docs") or []:
        f = files.get(d.get("id"))
        if not f:
            continue
        if d.get("error"):
            rep["errors"].append(f"{f.get('folder')}: {d['error']}")
            if d["error"].startswith(("too big", "type ")):          # will never work: mark it so it is not retried
                write(store, folders.angle_rows(f, {"kind": "?"}, []), dry)
            continue
        if d.get("kind") == "matrix":
            rows = folders.matrix_rows(f, d)[:max(want, 1)]         # the pool is topped up to matrix_pool, not past it
            rep["matrix_rows"] += write(store, rows, dry)
            rep["mined"] += 0 if f["id"] in known["matrix_files"] else 1
            continue
        if cfg.get("use_writer") is False:
            continue
        angles = folders.mine(llm, d, f, per_file)
        if angles is None:
            rep["errors"].append(f"{f.get('folder')}: the writer gave no answer, will retry")
            continue
        rep["angles"] += write(store, folders.angle_rows(f, d, angles), dry) if angles else 0
        if not angles:
            write(store, folders.angle_rows(f, d, []), dry)
        rep["mined"] += 1
    return rep


def do_myra(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    raw = myra.fetch(client, cfg, now)             # a quota answer has already been read again (myra.RETRY_WAITS)
    tries = int(raw.get("tries") or 1)
    if raw.get("error"):
        raise RuntimeError(f"the sheet could not be read{f' in {tries} tries' if tries > 1 else ''}: {raw['error']}")
    today = (now + timedelta(hours=8)).date()
    # a row now yields a finding per reference (a dozen a day), so the window must be wide enough that the findings already
    # written do not crowd the new ones out of it
    per_run = int(cfg.get("per_run") or 8)
    rows = myra.findings(raw.get("rows") or [], today, int(cfg.get("days") or 10), limit=max(60, per_run * 6))
    known = have(store, [r["url"] for r in rows])
    fresh = [r for r in rows if r["url"] not in known][:per_run]
    watch.annotate(llm, fresh)
    write(store, [watch.to_row(r) for r in fresh], dry)
    return {"read": len(raw.get("rows") or []), "new": len(fresh), "hidden": sum(1 for r in fresh if r.get("relevant") is False),
            **({"tries": tries} if tries > 1 else {})}


def do_experts(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    """Expert Content (experts.py): the registered handles' newest posts, analysed, written to the feed and, for a category
    with the brain switch on, filed in the AI brain as references. Nothing is opened when no handle is registered."""
    ecfg = experts.load(store)
    if ecfg.get("enabled") is False:
        return {"off": True}
    own = (load_config(store)[0].get("community") or {}).get("own_accounts") or []

    def go(pages: dict[str, Any]) -> dict[str, Any]:
        return experts.sweep(store, llm, ecfg, own, now, dry, have, write, pages)
    cats = experts.categories(ecfg)
    # a browser is opened only when there is a page to read: a registered handle, or the daily search for accounts to suggest
    need = any(c["handles"] for c in cats) or (any(c["keywords"] for c in cats)
                                               and experts.discovery_due(store, now, ecfg.get("discover_request")))
    try:
        return experts.browse(go) if need else go({})
    except NeedsMigration as exc:
        raise RuntimeError("supabase/082_expert_content.sql has not been run in the SQL editor yet") from exc


def do_websites(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    from . import own_links
    return own_links.do_websites(store, llm, client, cfg, now, dry)


def do_linkedin(store: Any, llm: Any, client: Any, cfg: dict[str, Any], now: datetime, dry: bool) -> dict[str, Any]:
    from . import own_links
    return own_links.do_linkedin(store, llm, client, cfg, now, dry)


PARTS = (("community", do_community), ("folders", do_folders), ("myra", do_myra), ("experts", do_experts),
         ("websites", do_websites), ("linkedin", do_linkedin))


def prune(store: Any, now: datetime) -> None:
    for section, hours in KEEP_HOURS.items():
        try:
            cutoff = (now - timedelta(hours=hours)).isoformat()
            store.table(WATCH).delete().eq("section", section).lt("created_at", cutoff).execute()
        except Exception as exc:  # noqa: BLE001 - retention never fails a sweep
            log.info("could not prune %s: %s", section, str(exc)[:100])


def forced_only(stored: dict[str, Any], only: list[str] | None) -> list[str] | None:
    """The one part a refresh button asked for (Wan, 26 Nov 2026): `force_part` rides on the same save as `force`, and counts only
    while `force` is set and the workflow was not told which parts to run itself. An unknown part means every part."""
    part = str(stored.get("force_part") or "")
    if only or not stored.get("force") or part not in {name for name, _fn in PARTS}:
        return only
    return [part]


def run(store: Any, llm: Any, client: Any, now: datetime | None = None, only: list[str] | None = None,
        dry: bool = False) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    cfg, stored = load_config(store)
    only = forced_only(stored, only)
    report: dict[str, Any] = {}
    if cfg.get("enabled") is False:
        return {"off": True}
    for name, fn in PARTS:
        if (only and name not in only) or cfg[name].get("enabled") is False:
            continue
        try:
            report[name] = {"ok": True, **fn(store, llm, client, {**cfg[name], "_forced": bool(stored.get("force"))}, now, dry),
                            "at": now.isoformat()}
        except NeedsMigration:
            raise
        except Exception as exc:  # noqa: BLE001 - one dead source must not stop the other two
            report[name] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}", "at": now.isoformat()}
            log.warning("%s failed: %s", name, exc)
    if not dry:
        prune(store, now)
        # a sweep of one part (only=myra, or a part switched off) keeps what the OTHER parts last said, each with its own
        # time: writing only this run's parts made every other source read "waiting for its first sweep" (14 Nov 2026)
        before = stored.get("report") if isinstance(stored.get("report"), dict) else {}
        kept = {k: v for k, v in before.items() if k not in report and isinstance(v, dict)}
        for v in kept.values():
            v.setdefault("at", stored.get("last_run"))
        value = {**stored, "last_run": now.isoformat(), "report": {**kept, **report}, "force": False,
                 "force_part": None}   # "Sweep now" is answered
        store.table(db.SETTINGS).upsert({"key": KEY, "value": value,
                                         "updated_at": now.isoformat()}, on_conflict="key").execute()
        shown = sum(int((v.get("shown") or {}).get("reddit", 0)) + int((v.get("shown") or {}).get("youtube", 0))
                    + int((v.get("shown") or {}).get("threads", 0))
                    for v in report.values() if isinstance(v, dict) and isinstance(v.get("shown"), dict))
        from . import source_lights  # the watchdog light of each source, worked out from this report (Wan, 14 Nov 2026)
        source_lights.update(store, now, from_sweep="community" in report)   # only a community sweep counts a zero-read streak
        db.log_event(store, "info", "idea", "sources.sweep",
                     f"Sumber saya disapu: {shown} hujah, {(report.get('folders') or {}).get('angles', 0)} sudut folder, "
                     f"{(report.get('myra') or {}).get('new', 0)} penemuan MYRA, "
                     f"{(report.get('experts') or {}).get('shown', 0)} kandungan pakar",
                     detail={k: {a: b for a, b in v.items() if a != "errors"} for k, v in report.items()})
    return report


def main() -> int:
    from . import ai_config
    from .config import SupabaseSettings
    from .foryou import ForYou
    from .llm import LLM

    key = os.environ.get("COMPOSIO_CONSUMER_KEY")
    if not key:
        print("COMPOSIO_CONSUMER_KEY is not set: the For You key that reaches Reddit, YouTube, OneDrive and Google Sheets")
        return 1
    dry = os.environ.get("SOURCES_DRY", "").lower() in ("1", "true", "yes")
    only = [p for p in os.environ.get("SOURCES_ONLY", "").replace(",", " ").split() if p] or None
    store = db.client(SupabaseSettings.load())
    api_status.attach(store, "idea")
    llm = LLM(ai_config.llm_for(store))
    try:
        report = run(store, llm, ForYou(key), only=only, dry=dry)
    except NeedsMigration as exc:
        print(f"::error::{exc}")
        return 1
    lines = [f"## Sources ({'DRY RUN, nothing written' if dry else 'written'})", ""]
    failed = 0
    for name, rep in report.items():
        if not isinstance(rep, dict):
            continue
        if rep.get("ok") is False:
            failed += 1
        lines.append(f"- **{name}**: " + ", ".join(f"{k}={v}" for k, v in rep.items() if k != "ok" and v not in (None, [], {})))
    text = "\n".join(lines)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 1 if report and failed == len([r for r in report.values() if isinstance(r, dict)]) else 0


if __name__ == "__main__":
    sys.exit(main())
