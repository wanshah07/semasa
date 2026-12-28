"""Health report (Wan, 7 Nov 2026: "check if can send notification email for any update or problem but you must fix them
automatically and send the report"). `python -m semasa.health`, every 6 hours (health.yml).

Each run looks at the whole system, puts right what is safe to put right by itself, and e-mails Wan a short watchdog note
from WS REGULAB's Gmail (info@, billing.GmailMCP via Composio), one line a problem (Wan, 7 Nov 2026, like the Halal
Practitioners Hub watchdog):

  * "Semasa watchdog: needs attention" with PROBLEM: lines when a problem starts,
  * "Semasa watchdog: all working again" with FIXED: lines (and when it started) when it clears, or FIXED BY SEMASA: for
    what it put right itself, and
  * a daily check at the morning run (SUMMARY_HOUR_UTC), problems or not, so silence never means "the watchdog broke".

WHAT IT FIXES BY ITSELF (only what cannot do harm):
  * a publisher error left by a bug that is fixed in the code (KNOWN_FIXED): the channel's error is cleared so the publisher
    tries again. The publisher's own rules still hold: an approved post only, never before its slot, and a slot long past is
    "overdue" for Wan to move, never sent late;
  * an idea that failed because the writer did not answer (a time-out or a gateway hiccup, TRANSIENT_IDEA), at most
    MAX_IDEA_RETRIES a run, written in the last IDEA_RETRY_DAYS and tried fewer than 3 times: back to `new`, so the worker writes
    it again. An idea the writer judged no fit is a decision, never retried.

WHAT IT ONLY REPORTS (it needs Wan, or an account outside Semasa): a workflow that failed, an AI gateway that is down or refusing
its key, Gemini keys that all fail, the ChatGPT login about to expire or failing, a LinkedIn account LinkedIn has restricted,
the Gmail connection itself, a business whose own Gmail is not connected yet, a billing e-mail that failed, the
Telegram bot's webhook and messages it left unanswered. The alerts go to Telegram too once the bot is linked.

It writes settings.health_state (the last report, for the page) and one semasa_log line a run. It never sends anything but the
report, and the report goes only to Wan's own address.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from . import api_credit, billing, db, publisher, source_lights
from .log import get_logger

log = get_logger("semasa.health")

STATE_KEY = "health_state"
SUMMARY_HOUR_UTC = 0                 # the run between 00:00 and 05:59 UTC (08:00-13:59 MYT) sends the daily summary
LOOKBACK_HOURS = 24
IDEA_RETRY_DAYS = 3
MAX_IDEA_RETRIES = 10
KNOWN_FIXED = [
    # (what Buffer or LinkedIn said, the fix): an error that a code change has removed the cause of
    (re.compile(r"thumbnailUrl is not supported", re.I), "Buffer refused the film's cover picture; the cover is no longer sent"),
]
TRANSIENT_IDEA = re.compile(r"did not answer|timed? ?out|temporarily|try again|\b50[234]\b|connection (reset|error|aborted)",
                            re.I)
RESTRICTED = re.compile(r"RESTRICTED_MEMBER|AUTHENTICATION_FAILED|Member is restricted", re.I)
URL = re.compile(r"https?://\S+")              # a run's address changes every run: the fingerprint ignores it


def _parse(stamp: Any) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _rows(store: Any, table: str, build: Any) -> list[dict[str, Any]]:
    try:
        return build(store.table(table)).execute().data or []
    except Exception as exc:  # noqa: BLE001 - one unreadable table is a finding, never a crash
        log.info("%s not read (%s)", table, str(exc)[:120])
        return []


def live_posts(store: Any) -> list[dict[str, Any]]:
    """Approved and scheduled posts: the only ones the publisher still sends."""
    return _rows(store, db.POSTS, lambda q: q.select("id,date,slot,stream,status,errors,published")
                 .in_("status", ["approved", "scheduled"]))


def problem(area: str, what: str, todo: str = "") -> dict[str, str]:
    return {"area": area, "what": " ".join(str(what).split())[:400], "todo": todo}


# ---- the fixes ------------------------------------------------------------------------------------------------------------

def fix_known_publisher_errors(store: Any) -> list[str]:
    """Clears a channel error whose cause is fixed in the code, so the publisher tries that channel again. Returns lines."""
    done = []
    rows = live_posts(store)
    for p in rows:
        errors = dict(p.get("errors") or {})
        cleared = []
        for ch, err in list(errors.items()):
            if not isinstance(err, dict):
                continue
            for pattern, why in KNOWN_FIXED:
                if pattern.search(str(err.get("message") or "")):
                    errors.pop(ch)
                    cleared.append((ch, why))
                    break
        if not cleared:
            continue
        if "at" in errors and not any(isinstance(v, dict) for k, v in errors.items() if k not in ("at", "scan")):
            errors.pop("at")
        try:
            store.table(db.POSTS).update({"errors": errors}).eq("id", p["id"]).execute()
        except Exception as exc:  # noqa: BLE001
            log.warning("post %s: error not cleared (%s)", p["id"], str(exc)[:120])
            continue
        for ch, why in cleared:
            done.append(f"Post {p.get('date') or ''} {p.get('slot') or ''} ({ch}): {why}; it will be tried again at its slot")
    return done


def drop_spent_ideas(store: Any, now: datetime) -> list[str]:
    """An AUTO-FILL idea that failed only because the writer did not answer, and will not be tried again (three tries used, or
    older than IDEA_RETRY_DAYS), is deleted, so its source goes back to auto-fill (14 Dec 2026). Kept, it held the source for
    good: auto-fill counts any idea with that address as "used", and 43 of them emptied the pool on 12 Dec. Wan's own ideas are
    never deleted here. Never raises."""
    old = (now - timedelta(days=IDEA_RETRY_DAYS)).isoformat()
    rows = _rows(store, db.IDEAS, lambda q: q.select("id,source_title,error,attempts,updated_at,brief").eq("status", "error")
                 .order("updated_at").limit(500))
    out = []
    for r in rows:
        brief = r.get("brief") if isinstance(r.get("brief"), dict) else {}
        if brief.get("auto") is not True or not TRANSIENT_IDEA.search(str(r.get("error") or "")):
            continue
        if int(r.get("attempts") or 0) < 3 and str(r.get("updated_at") or "") >= old:
            continue
        try:
            hit = store.table(db.IDEAS).delete().eq("id", r["id"]).eq("status", "error").execute().data
        except Exception as exc:  # noqa: BLE001
            log.warning("idea %s not cleared (%s)", r["id"], str(exc)[:120])
            continue
        if hit:
            out.append(f"Idea \"{str(r.get('source_title') or '')[:70]}\" was cleared after its tries: its source is free for "
                       "auto-fill again")
    return out


def retry_transient_ideas(store: Any, now: datetime) -> list[str]:
    """Ideas that failed only because the writer did not answer go back to the queue (at most MAX_IDEA_RETRIES a run)."""
    from . import credit_alert
    done = drop_spent_ideas(store, now)
    alive = credit_alert.alive_writers(store)
    if alive == []:
        # NO WRITER ANSWERS (14 Dec 2026): a retry now fails again and spends one of the idea's three tries. On 12 Dec every
        # writer was out and the retries burnt them; the ideas sat in error and kept their sources out of auto-fill for good.
        log.info("no idea put back to write: no AI writer answers at the moment")
        return done
    since = (now - timedelta(days=IDEA_RETRY_DAYS)).isoformat()
    rows = _rows(store, db.IDEAS, lambda q: q.select("id,source_title,error,attempts,updated_at").eq("status", "error")
                 .gte("updated_at", since).order("updated_at", desc=True).limit(200))
    for r in rows:
        if len(done) >= MAX_IDEA_RETRIES:
            break
        if not TRANSIENT_IDEA.search(str(r.get("error") or "")) or int(r.get("attempts") or 0) >= 3:
            continue
        try:
            hit = (store.table(db.IDEAS).update({"status": "new", "error": None}).eq("id", r["id"]).eq("status", "error")
                   .execute().data)
        except Exception as exc:  # noqa: BLE001
            log.warning("idea %s not requeued (%s)", r["id"], str(exc)[:120])
            continue
        if hit:
            done.append(f"Idea \"{str(r.get('source_title') or '')[:70]}\" was written again (the writer had not answered)")
    return done


# ---- what it reports ------------------------------------------------------------------------------------------------------

WORKFLOW_FAILED = ("failure", "timed_out", "startup_failure")
WORKFLOW_PAGES = 3                    # per status, 100 runs a page: far more failures than a day ever has
DEFAULT_BRANCH = "main"               # what is live; a pull request's own CI is the pull request's business, not production's
# Runs that test the code as it stands (a push, the schedule): a newer green run of the same workflow on main means it is fixed.
# A dispatched run (a film handed over, a picture asked for) is about its own input, so a later green run of a different input
# proves nothing about it and its failure is still reported for the day.
RECOVERS = ("push", "schedule")


def check_workflows(now: datetime, session: Any = None) -> list[dict[str, str]]:
    """Workflow runs on main that failed in the last LOOKBACK_HOURS and are still failing (GitHub's API, the run's GITHUB_TOKEN).

    Asked for the failed runs only (`status` = each failed conclusion), page by page: the newest 100 runs of every kind covered
    about 3.5 hours of this repository's day, not the 24 hours this claims.

    Wan, 30 Nov 2026 ("CI: 20 run(s) failed in 24 h ... HELP FIX IT"): CI had been green on main for six hours, and the report
    still said 20 failures, because every failure of the day counted until it aged out, and half of them were pull requests'
    own CI. Now only main is read, and a push or scheduled failure followed by a newer green run of the same workflow is
    recovered (see RECOVERS); a lookup that cannot be read keeps the failure, never hides it."""
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not repo or not token:
        return []
    since = (now - timedelta(hours=LOOKBACK_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    s = session or requests
    runs: dict[str, dict[str, Any]] = {}
    try:
        for status in WORKFLOW_FAILED:
            for page in range(1, WORKFLOW_PAGES + 1):
                r = s.get(f"https://api.github.com/repos/{repo}/actions/runs",
                          params={"created": f">={since}", "status": status, "branch": DEFAULT_BRANCH, "per_page": 100,
                                  "page": page},
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}, timeout=30)
                got = ((r.json() or {}).get("workflow_runs") or []) if r.status_code == 200 else []
                for run in got:
                    runs.setdefault(str(run.get("id") or run.get("html_url") or len(runs)), run)
                if len(got) < 100:
                    break
    except Exception as exc:  # noqa: BLE001
        return [problem("GitHub", f"the workflow runs could not be read ({type(exc).__name__})")]
    failed = [r for r in runs.values() if r.get("conclusion") in WORKFLOW_FAILED and str(r.get("created_at") or since) >= since]
    green = {wid: _last_green(s, repo, token, wid) for wid in {str(r.get("workflow_id")) for r in failed
                                                               if r.get("event") in RECOVERS and r.get("workflow_id")}}
    bad: dict[str, list[str]] = {}
    for run in sorted(failed, key=lambda r: str(r.get("created_at") or ""), reverse=True):
        after = green.get(str(run.get("workflow_id")))
        if run.get("event") in RECOVERS and after and after > str(run.get("created_at") or ""):
            continue                                   # fixed: a newer run of the same workflow on main went green
        bad.setdefault(str(run.get("name") or "?"), []).append(str(run.get("html_url") or ""))
    return [problem("GitHub", f"{name}: {len(urls)} run(s) failed in 24 h. Latest: {urls[0]}",
                    "Open the run's log; a code fix is needed if it fails again.") for name, urls in sorted(bad.items())]


def _last_green(s: Any, repo: str, token: str, workflow_id: str) -> str:
    """When this workflow last succeeded on main (its created_at), or "" when that cannot be read."""
    try:
        r = s.get(f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_id}/runs",
                  params={"branch": DEFAULT_BRANCH, "status": "success", "per_page": 1},
                  headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}, timeout=30)
        got = ((r.json() or {}).get("workflow_runs") or []) if r.status_code == 200 else []
    except Exception:  # noqa: BLE001 - not knowing is never "fixed"
        return ""
    return str(got[0].get("created_at") or "") if got else ""


def check_gateways(store: Any) -> list[dict[str, str]]:
    from . import ai_team
    out, off = [], ai_team.read_off(store)
    for r in _rows(store, db.API_STATUS, lambda q: q.select("*")):
        if r.get("slug") in off:                # Wan switched it off or removed it: its silence is not a problem
            continue
        name = r.get("name") or r.get("slug")
        if r.get("key_set") is False:
            continue
        if r.get("key_ok") is False:
            out.append(problem("AI", f"{name}: the key was refused", "Renew the key in Tetapan AI (Technology → API)."))
        elif not r.get("reachable"):
            out.append(problem("AI", f"{name}: not reachable ({str(r.get('error') or '')[:160]})"))
        elif r.get("role") not in ("image",) and r.get("chat_ok") is False:
            out.append(problem("AI", f"{name}: listed its models but its model {r.get('model')} did not answer "
                                     f"({str(r.get('error') or '')[:160]})", "The AI team uses the next robot meanwhile."))
    return out


def check_credit(store: Any, now: datetime | None = None) -> list[dict[str, str]]:
    """Mireld, rootsys and KiosAPI: the credit left and its validity (api_credit.py, read every 15 minutes). A problem when one is
    LOW (under 15% left, or under 7 days to run) or EXPIRED. A gateway whose balance cannot be read yet is not a problem: that
    is on the Credit page, and naming it here every six hours would be noise until its endpoint is found."""
    from . import ai_team
    now = now or datetime.now(UTC)
    out, off = [], ai_team.read_off(store)
    for r in _rows(store, db.API_STATUS, lambda q: q.select("slug,name,key_set,balance")):
        c = (r.get("balance") or {}).get("credit") if isinstance(r.get("balance"), dict) else None
        if r.get("slug") not in api_credit.CREDIT_SLUGS or r.get("key_set") is False or not isinstance(c, dict) \
                or r["slug"] in off:
            continue
        status = api_credit.status_of(c, now)
        if status not in ("low", "expired"):
            continue
        scale = c.get("display_scale") or 1
        parts = []
        if c.get("remaining") is not None:
            parts.append(f"{c['remaining'] * scale / 1e6:.2f}M left" if scale == 1_000_000 else f"{c['remaining']:g} left")
        if c.get("percent_left") is not None:
            parts.append(f"{c['percent_left']:g}% of the plan")
        if c.get("expires_at"):
            parts.append(f"valid until {str(c['expires_at'])[:10]}")
        what = "its credit has expired" if status == "expired" else "its credit is running low"
        out.append(problem("AI", f"{r.get('name') or r['slug']}: {what}" + (f" ({', '.join(parts)})" if parts else ""),
                           "Top up or renew the plan; the API credit page shows the figure and the date."))
    return out


def check_gemini(store: Any) -> list[dict[str, str]]:
    rows = _rows(store, "semasa_gemini_keys", lambda q: q.select("label,enabled,status,last_error"))
    keys = [k for k in rows if k.get("enabled")]
    if keys and all(k.get("status") in ("bad", "limited") for k in keys):
        return [problem("AI", f"every Gemini key is refused or used up ({', '.join(str(k.get('label')) for k in keys)})",
                        "Add a new Google AI Studio key on the API page.")]
    return []


def check_chatgpt(store: Any, now: datetime) -> list[dict[str, str]]:
    rows = _rows(store, "semasa_chatgpt_auth", lambda q: q.select("enabled,access_expires_at,last_error,last_error_at"))
    out = []
    for r in rows:
        if not r.get("enabled"):
            continue
        end = _parse(r.get("access_expires_at"))
        if end and end - now < timedelta(days=2):
            out.append(problem("AI", f"the ChatGPT login ends {end.date().isoformat()}", "Log in again from the Motion card."))
        err_at = _parse(r.get("last_error_at"))
        if r.get("last_error") and err_at and now - err_at < timedelta(hours=LOOKBACK_HOURS):
            out.append(problem("AI", f"ChatGPT login: {str(r['last_error'])[:200]}"))
    return out


ZERNIO_FAILING = 2            # posts refused by Zernio before the report suggests waking Buffer


RUNS_MYT = ", ".join(publisher.PUBLISH_RUNS_MYT)


def publish_advice(post: dict[str, Any], ch: str, err: dict[str, Any], now: datetime) -> tuple[str, str] | None:
    """(what went wrong, what to do) for one channel error of a live post, true for the state the post is in, or None when
    there is nothing to do yet. The advice used to be one sentence for every case ("Edit the post or move it to a new slot
    to send it again") while a half-sent post could be neither edited nor moved (16 Nov 2026)."""
    msg = str(err.get("message") or "")
    records = {c: r for c, r in (post.get("published") or {}).items() if isinstance(r, dict)}
    queued = sorted(c for c, r in records.items() if r.get("status") not in ("sent", "error"))
    rec = records.get(ch)
    if rec is not None and rec.get("status") == "error":
        if ch in publisher.resend_due(post):
            # the post was moved after this failure: the publisher sends the channel again at the new slot
            due = publisher.due_utc(post["date"], post["slot"])
            if due >= now - publisher.LATE_GRACE:
                return None
            return ("was to be sent again at this slot, but the slot passed before the publisher handed it over",
                    f"Move the post to a later slot. The publisher hands posts over at {RUNS_MYT} MYT, so pick a slot "
                    "after its next run.")
        if queued:
            return (msg, f"{', '.join(queued)} of this post is still in the queue. Once it has gone out, move the post to a "
                         "new slot: only the failed channel is sent again.")
        return (msg, "Fix what the message names if it names something, then move the post to a new slot (its editor, or "
                     "drag it on the schedule). Only the failed channel is sent again; a channel that went out is never "
                     f"sent twice. The publisher hands it over at its next run ({RUNS_MYT} MYT).")
    if err.get("retry"):
        return (msg, "Nothing to do yet: Semasa tries this channel again at the next publish run, up to "
                     f"{publisher.TRANSIENT_GIVE_UP} runs in a row.")
    if queued:
        return (msg, "Fix what the message names in this channel's caption and approve the post again. Its date and slot "
                     f"cannot change while {', '.join(queued)} is still in the queue.")
    return (msg, "Fix what the message names in the post and approve it again; if its slot has passed, give it a new slot "
                 "first.")


def check_publisher(store: Any, now: datetime | None = None) -> list[dict[str, str]]:
    now = now or datetime.now(UTC)
    rows = live_posts(store)
    linkedin_locked, out = 0, []
    zernio_posts: set[str] = set()
    for p in rows:
        for ch, err in (p.get("errors") or {}).items():
            if not isinstance(err, dict):
                continue
            msg = str(err.get("message") or "")
            if RESTRICTED.search(msg):
                linkedin_locked += 1
                continue
            advice = publish_advice(p, ch, err, now)
            if advice is None:
                continue
            lost = ((p.get("published") or {}).get(ch) or {}).get("lost")       # taken out of Zernio's queue, not refused by it
            if "zernio" in msg.lower() and not lost:
                zernio_posts.add(str(p.get("id")))
            where = f"{p.get('date') or ''} {p.get('slot') or ''} on {ch}"
            out.append(problem("Publishing", f"{where}: {advice[0][:220]}", advice[1]))
    if linkedin_locked:
        out.insert(0, problem("Publishing", f"LinkedIn refuses {linkedin_locked} post(s): the account is restricted or its "
                                            "login failed (LinkedIn's own answer, not Semasa's)",
                              "Check your LinkedIn account, then reconnect LinkedIn in Composio."))
    if len(zernio_posts) >= ZERNIO_FAILING:
        # Wan, 10 Nov 2026: Buffer is the idle backup; "if anything happen suggest to me to make it alive again". Only a
        # suggestion: nothing switches routes by itself.
        out.insert(0, problem("Publishing", f"Zernio failed on {len(zernio_posts)} post(s) that are still waiting",
                              "Buffer is resting as the backup. To make it alive again, tell Claude \"hidupkan Buffer\" "
                              "(it switches Zernio off in settings; Instagram, Facebook and Threads then go through Buffer)."))
    return out[:15]


def check_billing(store: Any, now: datetime) -> list[dict[str, str]]:
    since = (now - timedelta(hours=LOOKBACK_HOURS)).isoformat()
    out = [problem("Billing", f"an e-mail to {r.get('to_email')} failed: {str(r.get('error') or '')[:200]}",
                   "Open the document in Bil and press Send again once the cause is fixed.")
           for r in _rows(store, "semasa_billing_outbox", lambda q: q.select("to_email,error,status,updated_at")
                          .eq("status", "error").gte("updated_at", since))]
    return out


def check_gmail(sender: Any) -> list[dict[str, str]]:
    """The one Gmail connection every business sends from: listed, never used to send here (except the report itself)."""
    if sender is None:
        return [problem("Billing", "no Gmail route: COMPOSIO_CONSUMER_KEY is not set in the repository secrets")]
    try:
        sender.account()
        return []
    except Exception as exc:  # noqa: BLE001
        return [problem("Billing", f"the Gmail connection did not answer: {str(getattr(exc, 'message', exc))[:200]}",
                        "Reconnect Gmail in Composio; quotations and invoices cannot be e-mailed until then.")]


def check_business_gmail(businesses: dict[str, dict[str, Any]], ws_email: str, sender_for: Any) -> list[dict[str, str]]:
    """A business with an address of its own (Valorith: muhammad.ridzuan22222@gmail.com) sends from that Gmail once it is
    connected in Composio, and from WS REGULAB's inbox until then. Only listed here, never used to send."""
    if sender_for is None:
        return []
    out = []
    for bid, cfg in sorted((businesses or {}).items()):
        co = (cfg or {}).get("company") or {}
        email, name = str(co.get("email") or "").strip(), str(co.get("name") or bid)
        if not email or email.lower() == ws_email.strip().lower():
            continue
        try:
            got = str(sender_for(email).mailbox() or "")
        except Exception as exc:  # noqa: BLE001
            out.append(problem("Billing", f"{name}'s Gmail could not be checked: {str(getattr(exc, 'message', exc))[:160]}"))
            continue
        if got.lower() != email.lower():
            out.append(problem("Billing", f"{name}'s Gmail ({email}) is not connected in Composio: its quotations and invoices "
                                          f"go out from {got or 'the WS REGULAB inbox'}",
                               f"Connect {email} in Composio (Gmail) so {name}'s mail goes from its own address."))
    return out


def check_scrape_sources(store: Any, now: datetime) -> list[dict[str, str]]:
    """Every scrape source's light (Threads, Facebook, Instagram, Reddit, YouTube, Regulatory, Publications, OneDrive, MYRA):
    red and orange are problems, a source Wan switched off is not. The lights are refreshed here too, which is what turns a sweep
    that stopped running red (source_lights.py)."""
    return source_lights.problems(source_lights.update(store, now))


def check_telegram(store: Any, now: datetime) -> list[dict[str, str]]:
    """The Telegram bot (telegram_bot.py, supabase/069): Telegram's own word on the webhook, and messages from Wan that no
    run has answered. Silent until the bot has been connected once (settings.telegram_bot)."""
    rows = _rows(store, db.SETTINGS, lambda q: q.select("value").eq("key", "telegram_bot"))
    state = (rows[0].get("value") or {}) if rows else {}
    if not state:
        return []
    out = []
    if not state.get("webhook") and state.get("transport") != "hermes":
        out.append(problem("Telegram", "the bot is not connected to Semasa's webhook",
                           "Run the Telegram workflow (Actions → Telegram → Run workflow); check TELEGRAM_BOT_TOKEN."))
    err_at = state.get("last_error_at")
    # Telegram keeps the LAST error in getWebhookInfo for ever, even once deliveries work again (7 Nov 2026: a 404 from 11:06
    # was still reported at 21:18 after ten messages had been answered). A message handled after the error is proof it cleared.
    if state.get("last_error") and isinstance(err_at, (int, float)):
        after = datetime.fromtimestamp(err_at, UTC).isoformat()
        healed = _rows(store, "semasa_telegram_inbox", lambda q: q.select("id").eq("status", "done").gt("created_at", after)
                       .limit(1))
        if healed:
            err_at = None
    redeploy = ("Re-run the \"Deploy functions\" workflow (Actions → Deploy functions → Run workflow): it sets the function's "
                "TELEGRAM_WEBHOOK_SECRET from the current bot token and deploys semasa-telegram.")
    if state.get("last_error") and isinstance(err_at, (int, float)) and now.timestamp() - err_at < LOOKBACK_HOURS * 3600:
        refused = re.search(r"\b40[13]\b|forbidden|unauthori", str(state["last_error"]), re.I)
        out.append(problem("Telegram", f"Telegram could not deliver to Semasa: {state['last_error']}",
                           ("The webhook's secret does not match (the bot token changed?). " if refused else "") + redeploy))
    since = (now - timedelta(minutes=30)).isoformat()
    stuck = _rows(store, "semasa_telegram_inbox", lambda q: q.select("id").in_("kind", ["private", "callback"])
                  .in_("status", ["new", "working"]).lt("created_at", since))
    if stuck:
        out.append(problem("Telegram", f"{len(stuck)} message(s) from Wan not answered for 30 minutes",
                           "The Telegram workflow was not woken: check the vault dispatch token and Actions."))
    return out


def as_text(body: str) -> str:
    """The e-mail's lines as plain text, for Telegram."""
    return html.unescape(re.sub(r"<[^>]+>", "", body.replace("</p>", "\n"))).strip()


# ---- the report -----------------------------------------------------------------------------------------------------------

def key_of(p: dict[str, str]) -> str:
    """One problem's identity across runs: a run's address changes every run, so it is left out."""
    return p["area"] + "|" + URL.sub("", p["what"])[:120]


def fingerprint(problems: list[dict[str, str]]) -> str:
    keys = sorted(key_of(p) for p in problems)
    return hashlib.sha256(json.dumps(keys).encode()).hexdigest()[:16]


def stamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def changes(problems: list[dict[str, str]], state: dict[str, Any], now: datetime) -> tuple[list, list, dict[str, Any]]:
    """(new problems, cleared problems, the open set to keep). A problem keeps the moment it was first seen ("since")."""
    was = state.get("open") or {}
    now_open: dict[str, Any] = {}
    new = []
    for p in problems:
        k = key_of(p)
        if k in now_open:
            continue
        since = (was.get(k) or {}).get("since") or stamp(now)
        now_open[k] = {"area": p["area"], "what": p["what"], "todo": p.get("todo", ""), "since": since}
        if k not in was:
            new.append({**p, "since": since})
    cleared = [{**v, "key": k} for k, v in was.items() if k not in now_open]
    return new, cleared, now_open


def should_send(problems: list[dict[str, str]], fixed: list[str], state: dict[str, Any], now: datetime) -> str:
    """"" (no e-mail), "attention" (a new problem), "fixed" (a problem cleared, or Semasa fixed something itself) or
    "summary" (the daily one, so silence never means the watchdog broke)."""
    new, cleared, _open = changes(problems, state, now)
    if new:
        return "attention"
    if cleared or fixed:
        return "fixed"
    last = _parse(state.get("summary_at"))
    if now.hour // 6 == SUMMARY_HOUR_UTC // 6 and (last is None or last.date() < now.date()):
        return "summary"
    return ""


def _sentence(*bits: str) -> str:
    return " ".join(b.strip().rstrip(".") + "." for b in bits if b and b.strip())


def render(problems: list[dict[str, str]], fixed: list[str], now: datetime, kind: str,
           state: dict[str, Any] | None = None) -> tuple[str, str]:
    """Short and plain, like a watchdog (Wan, 7 Nov 2026, showing the Halal Practitioners Hub's): one line a problem,
    PROBLEM when it starts, FIXED when it clears with the moment it started."""
    new, cleared, now_open = changes(problems, state or {}, now)
    left = len(now_open)
    if kind == "attention":
        subject = "Semasa watchdog: needs attention"
    elif kind == "fixed":
        subject = "Semasa watchdog: " + (f"fixed, {left} still need attention" if left else "all working again")
    else:
        subject = "Semasa watchdog: daily check, " + (f"{left} need attention" if left else "all working")
    esc = html.escape
    lines = []
    shown = new if kind == "attention" else (list(now_open.values()) if kind == "summary" else [])
    for p in shown:
        head = "PROBLEM" if kind == "attention" else f"PROBLEM (since {p['since']})"
        lines.append(f"{head}: " + _sentence(f"{p['area']}: {p['what']}", p.get("todo", "")))
    for c in cleared:
        lines.append(f"FIXED: {c['area']} is working again (problem started {c['since']}). It was: " + _sentence(c["what"]))
    for x in fixed:
        lines.append("FIXED BY SEMASA: " + _sentence(x))
    if kind == "attention" and left > len(new):
        lines.append(f"Still open from before: {left - len(new)}.")
    if kind == "summary" and not left:
        lines.append("All working: workflows, AI gateways, Gemini, ChatGPT, publisher, billing and Gmail.")
    lines.append("Semasa → Log shows every check.")
    return subject, "\n".join(f"<p>{esc(x)}</p>" for x in lines)


def recipient(settings: dict[str, Any]) -> str:
    return (os.environ.get("HEALTH_EMAIL") or str((settings.get("company") or {}).get("email") or "")).strip()


def load_state(store: Any) -> dict[str, Any]:
    rows = _rows(store, db.SETTINGS, lambda q: q.select("value").eq("key", STATE_KEY))
    return (rows[0].get("value") or {}) if rows else {}


def save_state(store: Any, state: dict[str, Any]) -> None:
    try:
        store.table(db.SETTINGS).upsert({"key": STATE_KEY, "value": state}, on_conflict="key").execute()
    except Exception as exc:  # noqa: BLE001
        log.warning("health state not saved (%s)", str(exc)[:120])


def run(store: Any, now: datetime | None = None, sender: Any = None, session: Any = None, fix: bool = True,
        sender_for: Any = None, notify_telegram: bool = True) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    businesses = billing.load_businesses(store)
    settings = billing.settings_for({"business_id": "wsregulab"}, businesses, billing.load_settings(store))
    if sender is None:
        sender, sender_for = billing.make_senders(settings)
    ws_email = str((settings.get("company") or {}).get("email") or "")
    fixed = (fix_known_publisher_errors(store) + retry_transient_ideas(store, now)) if fix else []
    problems = (check_workflows(now, session) + check_gateways(store) + check_credit(store, now) + check_gemini(store)
                + check_chatgpt(store, now) + check_publisher(store, now) + check_billing(store, now) + check_gmail(sender)
                + check_business_gmail(businesses, ws_email, sender_for) + check_telegram(store, now)
                + check_scrape_sources(store, now))
    state = load_state(store)
    kind = should_send(problems, fixed, state, now)
    sent = ""
    to = recipient(settings)
    _new, _cleared, now_open = changes(problems, state, now)
    # rendered ONCE, against the open set as it was before this run, so the e-mail and Telegram carry the same new and
    # cleared lines (rendering Telegram's copy after state["open"] moved on left it with nothing new and nothing cleared)
    subject, body = render(problems, fixed, now, kind, state) if kind else ("", "")
    mail_error = ""
    if kind and sender is not None and to:
        try:
            sender.send(to=to, cc=[], subject=subject, html=body, attachment=None)
            sent = to
        except Exception as exc:  # noqa: BLE001 - the report is still kept below and shown on the page
            mail_error = str(exc)[:160]
            log.warning("the health report was not e-mailed (%s)", str(getattr(exc, "message", exc))[:200])
            problems.append(problem("Billing", f"the health report itself could not be e-mailed: {mail_error}"))
    told = False
    if kind in ("attention", "fixed") and notify_telegram:
        from . import telegram_bot  # the same lines on Telegram, when the bot is linked (quietly nothing otherwise)
        extra = ("\n\nThe e-mail copy could not be sent: " + mail_error) if mail_error else (
            "" if sent else "\n\n(No e-mail copy: no sender or no address.)")
        told = bool(telegram_bot.notify(store, f"🩺 {subject}\n\n" + as_text(body) + extra))
    if sent or told:                             # only once Wan has been told, by either: if neither went, say it again
        state["open"] = now_open
    if sent:
        state["emailed_fingerprint"] = fingerprint(problems)
        if kind == "summary":
            state["summary_at"] = now.isoformat()
    if not kind:
        state["open"] = now_open
    state.update({"at": now.isoformat(), "problems": problems, "fixed": fixed, "emailed": sent, "kind": kind})
    save_state(store, state)
    try:
        db.log_event(store, "warn" if problems else "info", "system", "health_report",
                     f"Laporan kesihatan: {len(problems)} masalah, {len(fixed)} dibaiki" + (f", e-mel ke {sent}" if sent else ""),
                     detail={"problems": problems[:20], "fixed": fixed[:20]})
    except Exception as exc:  # noqa: BLE001
        log.info("log line not written (%s)", str(exc)[:120])
    return {"problems": len(problems), "fixed": len(fixed), "emailed": bool(sent), "kind": kind}


def main() -> int:
    out = run(db.client())
    print(f"Health: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
