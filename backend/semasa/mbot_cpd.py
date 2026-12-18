"""MBOT's CPD sessions, read from its Facebook page for Wan (18 Dec 2026).

Wan, a registered technologist (Ts.), wants every MBOT webinar or session that gives CPD points on his calendar. MBOT (Malaysia
Board of Technologists, facebook.com/LembagaTeknologisMalaysia) announces them on Facebook and LinkedIn, not on its website.
A logged-out browser sees only Facebook's login page or the newest post, so this reads the page with a saved throwaway Facebook
login: its own secret PW_STORAGE_STATE_FB_B64 when set (`python ops/instagram_login.py facebook`), else the sweep's
PW_STORAGE_STATE_B64 (social_web.storage_state_path; ops/SOCIAL-LOGIN.md). On 18 Dec 2026 the sweep's secret held no signed-in
Facebook session, so the reader saw one post: that is why it has a secret of its own.

It reports to Wan, NOT to Semasa (Wan, 18 Dec 2026: "you will report to me not semasa"): nothing here writes to the database,
the feed, the AI brain, Telegram or any post. It writes one JSON file (`--out`); the workflow mbot-cpd.yml commits that file to
the branch `data/mbot-cpd`, where Wan's own daily check reads it and does the rest (his calendar, his message). It never
registers, RSVPs, likes or comments: the page is only read.

Each post carries two flags, not a verdict: `cpd` (the word CPD appears in the post or in the text Facebook reads off its
picture) and `session` (it looks like a session: webinar, seminar, workshop, talk, programme...). The reader that
gets the file decides what is an upcoming CPD session.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import social_web
from .log import get_logger

log = get_logger("semasa.mbot_cpd")

HANDLE = "LembagaTeknologisMalaysia"
SCROLLS = 8                       # about the page's last two to three weeks of posts
TEXT_CAP = 4000                   # a whole announcement, every "See more" opened
ALT_CAP = 1500                    # the text Facebook reads off a poster

CPD = re.compile(r"\bCPD\b|\bCEU\b|continuing professional development|pembangunan profesional berterusan", re.I)
SESSION = re.compile(
    r"\b(webinar|webinars|seminar|workshop|bengkel|kursus|course|talk|ceramah|forum|wacana|sesi|session|programme|program|"
    r"conference|persidangan|symposium|simposium|training|latihan|masterclass|briefing|taklimat|daftar|register|registration|"
    r"pendaftaran)\b", re.I)

# runs in the page: each post's own block, its permalink, its time label, its words with their line breaks, and the alt text
# of its pictures ("May be an image of text that says ..."), which is where a poster's date and CPD points usually are
_EXTRACT = r"""
() => [...document.querySelectorAll('[role="article"]')].map((a) => {
  const text = (a.innerText || '').replace(/\s+/g, ' ').trim();
  const msg = a.querySelector('[data-ad-preview="message"], [data-ad-comet-preview="message"]');
  const link = [...a.querySelectorAll('a[href]')].find((x) =>
    /\/(posts|videos|reel)\/|story_fbid|multi_permalinks|\/permalink/.test(x.getAttribute('href') || ''));
  const alts = [...a.querySelectorAll('img[alt]')].map((i) => (i.getAttribute('alt') || '').trim())
    .filter((s) => s.length > 20);
  return {text: text.slice(0, 700), message: msg ? (msg.innerText || '').replace(/\s+/g, ' ').trim() : '',
          lines: msg ? (msg.innerText || '').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim() : '',
          href: link ? link.href : '', when: link ? link.getAttribute('aria-label') || '' : '', alts};
}).filter((p) => p.href && p.text)
"""


def classify(text: str, alt: str) -> dict[str, bool]:
    both = f"{text}\n{alt}"
    return {"cpd": bool(CPD.search(both)), "session": bool(SESSION.search(both))}


def to_post(raw: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """One post as Wan's check reads it, or None for a block that is not a post (no link, no time, no words)."""
    got = social_web.facebook_post(raw, now, TEXT_CAP, keep_lines=True)
    alt = " | ".join(dict.fromkeys(str(s) for s in (raw.get("alts") or []) if s))[:ALT_CAP]
    if got is None:
        # a poster with a one-line caption is still worth keeping when the picture's text says what it is
        if not alt or not raw.get("href"):
            return None
        got = social_web.facebook_post({**raw, "message": alt, "lines": alt}, now, TEXT_CAP, keep_lines=True)
        if got is None:
            return None
        got["text"] = str(raw.get("lines") or raw.get("message") or "").strip()
    return {"id": got["id"], "permalink": got["permalink"], "posted_at": got["timestamp"], "text": got["text"],
            "image_text": alt, **classify(got["text"], alt)}


FB_SESSION = ("c_user", "xs")      # a signed-in Facebook session's two cookies: their NAMES are read, never the values


def signed_in(cookies: list[dict[str, Any]]) -> bool:
    """Whether the browser holds a signed-in Facebook session. Without one Facebook shows a page's newest post or two and no
    more (social_web's note of 13 Nov 2026), so a report read that way is marked incomplete."""
    names = {str(c.get("name")) for c in cookies if "facebook.com" in str(c.get("domain") or "")}
    return all(n in names for n in FB_SESSION)


def read(page: Any, now: datetime) -> tuple[list[dict[str, Any]], str]:
    """MBOT's newest posts, newest first, or ([], why) when Facebook would not show them."""
    try:
        page.goto(f"{social_web.FB_BASE}/{HANDLE}", wait_until="domcontentloaded", timeout=45_000)
        page.wait_for_timeout(social_web.SETTLE_MS)
        if any(p in str(getattr(page, "url", "")) for p in social_web._WALL_PARTS):
            return [], "Facebook asked for a login (the saved login in PW_STORAGE_STATE_B64 has expired or was refused)"
        for _ in range(SCROLLS):
            page.mouse.wheel(0, 2500)
            page.wait_for_timeout(social_web.SCROLL_MS)
        try:
            page.evaluate(social_web._FB_EXPAND)
            page.wait_for_timeout(1500)
        except Exception as exc:  # noqa: BLE001 - a post left cut is still a post
            log.info("posts not expanded: %s", str(exc)[:100])
        rows = page.evaluate(_EXTRACT) or []
    except Exception as exc:  # noqa: BLE001 - the file says what went wrong; the run still writes it
        return [], f"{type(exc).__name__}: {str(exc)[:200]}"
    posts: dict[str, dict[str, Any]] = {}
    for r in rows:
        p = to_post(r, now)
        if p and p["id"] not in posts:
            posts[p["id"]] = p
    log.info("%d post block(s), %d usable", len(rows), len(posts))
    return sorted(posts.values(), key=lambda p: p["posted_at"], reverse=True), ""


OWN_SECRET = "PW_STORAGE_STATE_FB_B64"


def state_path() -> str | None:
    """A Playwright storage-state file: the reader's own Facebook login when its secret holds one, else the sweep's."""
    own, how = social_web._read_secret(OWN_SECRET)
    cookies = [c for c in (own or {}).get("cookies") or [] if "facebook.com" in str(c.get("domain") or "")]
    if not cookies:
        log.info("%s: %s; using the sweep's saved login", OWN_SECRET, how if own is None else "no facebook cookie")
        return social_web.storage_state_path()
    log.info("%s: %d facebook cookie(s), session %s", OWN_SECRET, len(cookies), "present" if signed_in(cookies) else "MISSING")
    fd, path = tempfile.mkstemp(suffix=".json", prefix="pwstate-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"cookies": cookies, "origins": []}, fh)
    return path


def run(now: datetime) -> dict[str, Any]:
    state = state_path()
    report: dict[str, Any] = {"source": f"{social_web.FB_BASE}/{HANDLE}", "read_at": now.isoformat(), "ok": False,
                              "error": "", "complete": False, "posts": []}
    if not state:
        report["error"] = "no saved login (neither PW_STORAGE_STATE_FB_B64 nor PW_STORAGE_STATE_B64 is set; ops/SOCIAL-LOGIN.md)"
        return report
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report["error"] = "Playwright is not installed"
        return report
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                ctx = browser.new_context(storage_state=state, locale="en-MY", timezone_id="UTC",
                                          viewport={"width": 1280, "height": 2400})
                session = signed_in(ctx.cookies())
                posts, why = read(ctx.new_page(), now)
            finally:
                browser.close()
    finally:
        try:
            os.unlink(state)
        except OSError:
            pass
    report.update(ok=not why, error=why, posts=posts, complete=session and not why)
    if not session and not why:
        report["warning"] = ("the saved login holds no signed-in Facebook session (c_user/xs), so Facebook showed only the "
                             "page's newest post(s); save a throwaway Facebook login as PW_STORAGE_STATE_FB_B64 "
                             "(python ops/instagram_login.py facebook)")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read MBOT's Facebook page for CPD sessions (for Wan; writes one JSON file).")
    ap.add_argument("--out", required=True, help="where to write the JSON report")
    args = ap.parse_args(argv)
    report = run(datetime.now(UTC))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    flagged = sum(1 for p in report["posts"] if p["cpd"])
    log.info("MBOT: %d post(s), %d mention CPD; ok=%s complete=%s %s", len(report["posts"]), flagged, report["ok"],
             report["complete"], report["error"] or report.get("warning", ""))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
