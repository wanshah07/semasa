"""The two shortcuts that save Actions minutes may only ever skip work GitHub proves was done (.github/scripts/skip_repeat.py)."""
import importlib.util
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("skip_repeat", ROOT / ".github" / "scripts" / "skip_repeat.py")
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)

NOW = datetime(2026, 12, 26, 14, 51, tzinfo=UTC)


def ci_api(**change):
    run = {"head_sha": "head", "event": "pull_request", "run_started_at": "2026-12-26T10:00:00Z", "status": "completed",
           "conclusion": "success", "html_url": "u", **change.pop("run", {})}
    answers = {"commits/new/pulls": [{"number": 7, "merged_at": "x", "merge_commit_sha": "new", "head": {"sha": "head"},
                                      **change.pop("pr", {})}],
               "git/commits/new": {"tree": {"sha": "T"}}, "git/commits/head": {"tree": {"sha": change.pop("tree", "T")}},
               "actions/workflows/ci.yml/runs?head_sha=head&per_page=100": {"workflow_runs": [run, *change.pop("more", [])]}}
    return answers.__getitem__


def passes(get):
    return sr.tests(get, "new", sleep=lambda s: None)[0]


def test_main_is_not_tested_again_on_the_files_its_pull_request_passed_with():
    assert passes(ci_api())


@pytest.mark.parametrize("change", [
    {"tree": "other"},                                             # main moved on: these files were never tested together
    {"pr": {"merged_at": None}}, {"pr": {"merge_commit_sha": "x"}},  # not the merge of this pull request
    {"run": {"conclusion": "failure"}}, {"run": {"conclusion": "cancelled"}},
    {"run": {"status": "in_progress", "conclusion": None}},
    {"run": {"event": "push"}}, {"run": {"head_sha": "older"}},
    {"more": [{"head_sha": "head", "event": "pull_request", "run_started_at": "2026-12-26T11:00:00Z", "status": "completed",
               "conclusion": "failure", "html_url": "u"}]},        # passed once, then failed
])
def test_any_doubt_tests_main_in_full(change):
    assert not passes(ci_api(**change))


def spare(runs, hours=8.5):
    return sr.spare(lambda path: {"workflow_runs": runs}, "scrape.yml", hours, NOW)[0]


def run(hours_ago, event="repository_dispatch", conclusion="success"):
    return {"event": event, "conclusion": conclusion, "html_url": "u",
            "created_at": (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def test_the_spare_rests_when_the_clock_did_the_work():
    assert spare([run(7.5)])


@pytest.mark.parametrize("runs", [[], [run(15.5)], [run(1, conclusion="failure")], [run(1, event="schedule")],
                                  [run(1, event="workflow_dispatch")]])
def test_the_spare_works_when_the_clock_did_not(runs):
    assert not spare(runs)


def test_an_error_means_the_work_runs(monkeypatch, tmp_path):
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_SHA", "new")
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", "o/r/.github/workflows/scrape.yml@refs/heads/main")

    def broken(path):
        raise OSError("HTTP 502")

    for argv in (["tests"], ["spare", "8.5"], []):
        assert sr.main(argv, broken) == 0
    assert out.read_text(encoding="utf-8") == "skip=false\n" * 3


def jobs(name):
    """{job: its text} of one workflow. Read as text: PyYAML is not among the test requirements."""
    text = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
    head, body = text.split("\njobs:\n", 1)
    parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
    return head, dict(zip(parts[1::2], parts[2::2], strict=True))


@pytest.mark.parametrize("name", ["scrape", "sources", "leads"])
def test_only_a_scheduled_run_can_be_the_spare(name):
    _, j = jobs(name)
    assert "    if: github.event_name == 'schedule'" in j["spare"]
    assert re.search(r"skip_repeat\.py spare [\d.]+\n", j["spare"])
    assert "    needs: spare\n" in j[name]
    assert "!cancelled()" in j[name] and "needs.spare.outputs.skip != 'true'" in j[name]


def test_ci_tests_every_pull_request_and_main_unless_already_tested():
    head, j = jobs("ci")
    assert "  push:\n    branches: [main]\n  pull_request:\n" in head
    assert "    if: github.event_name == 'push'\n" in j["already-tested"]
    for job in ("backend", "web"):
        assert "    needs: already-tested\n" in j[job]
        assert "!cancelled()" in j[job] and "needs.already-tested.outputs.skip != 'true'" in j[job]
