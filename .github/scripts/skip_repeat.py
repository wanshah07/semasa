"""Is this run a repeat of work that has just been done? (26 Dec 2026: Semasa used about 840 Actions minutes a day.)

`tests`          main only: CI already passed on exactly these files, on the pull request that was merged.
`spare <hours>`  a scheduled run only: the database's clock already ran this workflow, with success, within <hours>.

Both write `skip=true` only when GitHub's own answers prove it. Any doubt, an error included, is `skip=false`: the work runs.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

Get = Callable[[str], Any]
WAIT = (0, 3, 6)  # seconds: GitHub can take a moment to link a new commit to its pull request


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def tests(get: Get, sha: str, sleep: Callable[[float], None] = time.sleep) -> tuple[bool, str]:
    pr = None
    for seconds in WAIT:
        sleep(seconds)
        pr = next((p for p in get(f"commits/{sha}/pulls") if p.get("merged_at") and p.get("merge_commit_sha") == sha), None)
        if pr:
            break
    if not pr:
        return False, "this commit is not the merge of a pull request"
    name, head = f"pull request #{pr['number']}", pr["head"]["sha"]
    if get(f"git/commits/{sha}")["tree"]["sha"] != get(f"git/commits/{head}")["tree"]["sha"]:
        return False, f"main now holds other files than {name} was checked with"
    runs = [r for r in get(f"actions/workflows/ci.yml/runs?head_sha={head}&per_page=100")["workflow_runs"]
            if r["head_sha"] == head and r["event"] in ("pull_request", "workflow_dispatch")]
    if not runs:
        return False, f"no CI run found for {name}"
    last = max(runs, key=lambda r: when(r["run_started_at"]))
    if last["status"] != "completed" or last["conclusion"] != "success":
        return False, f"the newest CI run of {name} is {last['conclusion'] or last['status']}"
    return True, f"{name} passed CI with exactly these files: {last['html_url']}"


def spare(get: Get, workflow: str, hours: float, now: datetime | None = None) -> tuple[bool, str]:
    """Only a run the database woke counts: a scheduled run that skipped is green too, and a run by hand may be a dry one."""
    since = (now or datetime.now(UTC)) - timedelta(hours=hours)
    runs = get(f"actions/workflows/{workflow}/runs?event=repository_dispatch&status=success&per_page=20")["workflow_runs"]
    for r in runs:
        if r["event"] == "repository_dispatch" and r["conclusion"] == "success" and when(r["created_at"]) >= since:
            return True, f"the database's clock ran it at {r['created_at']}: {r['html_url']}"
    return False, f"the database's clock has not run it in the last {hours:g} hours"


def github(path: str) -> Any:
    env = os.environ
    req = urllib.request.Request(f"{env.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{env['GITHUB_REPOSITORY']}/{path}",
                                 headers={"Authorization": f"Bearer {env['GH_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def main(argv: list[str], get: Get = github) -> int:
    try:
        if argv[0] == "tests":
            skip, why = tests(get, os.environ["GITHUB_SHA"])
        else:
            # owner/repo/.github/workflows/scrape.yml@refs/heads/main
            workflow = os.environ["GITHUB_WORKFLOW_REF"].split("@")[0].rsplit("/", 1)[1]
            skip, why = spare(get, workflow, float(argv[1]))
    except Exception as exc:  # noqa: BLE001 - when unsure, do the work
        skip, why = False, f"GitHub could not be asked ({type(exc).__name__})"
    line = f"{'Not repeated' if skip else 'Runs in full'}: {why}"
    print(line)
    for name, text in (("GITHUB_STEP_SUMMARY", line), ("GITHUB_OUTPUT", f"skip={'true' if skip else 'false'}")):
        if os.environ.get(name):
            with open(os.environ[name], "a", encoding="utf-8") as f:
                f.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
