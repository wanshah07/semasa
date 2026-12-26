"""The daily backup to Google Drive (Wan, 26 Dec 2026). Made-up rows only."""

import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from fakestore import FakeStore

from semasa import backup, receipts

NOW = datetime(2027, 1, 9, 20, 35, tzinfo=UTC)  # 04:35 MYT on 10 Jan


class Drive:
    def __init__(self, fail=None):
        self.sent, self.binned, self.fail = [], [], fail

    def file(self, **kw):
        if self.fail:
            raise self.fail
        self.sent.append(kw)
        return {"file_id": f"f{len(self.sent)}", "url": "https://drive.google.com/x"}

    def bin(self, file_id):
        self.binned.append(file_id)


def _store(**extra):
    tables = {t: [] for t in backup.TABLES}
    tables.update(
        semasa_posts=[{"id": "p1", "hook": "Hai"}],
        semasa_log=[],
        semasa_ai_secrets=[{"slot": "1", "api_key": "sk-nope"}],
        semasa_planner=[
            {"key": "goals", "value": {"list": []}},
            {"key": "feed", "value": {"token": "feedtoken"}},
            {"key": "digest", "value": {"key": "digestkey"}},
        ],
        semasa_settings=[
            {"key": "x", "value": {"api_key": "sk-nope", "deep": [{"refresh_token": "nope", "name": "ok"}], "tokens": 5}}
        ],
    )
    tables.update(extra)
    return FakeStore(**tables)


def _value(store):
    return next(r["value"] for r in store.tables["semasa_settings"] if r["key"] == "backup")


def test_one_private_zip_reaches_drive_and_leaves_nothing_staged():
    store, drive = _store(), Drive()
    out = backup.run(store, drive, NOW)
    assert out["done"] and out["tables"] == len(backup.TABLES)
    sent = drive.sent[0]
    assert sent["name"] == "semasa-2027-01-10.zip" and sent["segments"] == ["Semasa", "Sandaran", "2027", "01"]
    assert "/sign/semasa-private/" in sent["url"], "a signed link of the private bucket, never a public one"
    path, blob = next(iter(store.uploaded.items()))
    assert store.removed == [("semasa-private", [path])]
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        about = json.loads(z.read("_about.json"))
        assert about["tables"]["semasa_posts"] == 1 and json.loads(z.read("semasa_posts.json"))[0]["hook"] == "Hai"
        everything = "".join(z.read(n).decode() for n in z.namelist())
    assert not any(x in everything for x in ("nope", "feedtoken", "digestkey")), (
        "no key, token or private link is in the file"
    )
    kept = _value(store)
    assert kept["day"] == "2027-01-10" and kept["files"] == [{"id": "f1", "day": "2027-01-10"}] and "error" not in kept


def test_a_day_is_backed_up_once():
    store, drive = _store(), Drive()
    backup.run(store, drive, NOW)
    assert not backup.run(store, drive, NOW)["done"] and len(drive.sent) == 1
    assert backup.run(store, drive, NOW, force=True)["done"]


def test_a_failed_try_keeps_the_last_good_one_says_why_and_never_writes_the_link():
    store = _store()
    backup.run(store, Drive(), datetime(2027, 1, 8, 20, 35, tzinfo=UTC))
    out = backup.run(store, Drive(RuntimeError("could not read https://x.supabase.co/sign/a?token=secret")), NOW)
    kept = _value(store)
    assert (
        out["failed"]
        and kept["day"] == "2027-01-09"
        and "token=secret" not in json.dumps(kept) + json.dumps(store.tables["semasa_log"])
    )
    assert len(store.removed) == 2, "the staged zip goes even when the copy failed"


def test_an_empty_read_never_replaces_a_backup():
    store, drive = _store(semasa_posts=[]), Drive()
    assert backup.run(store, drive, NOW)["failed"] and drive.sent == []


def test_it_never_falls_back_to_whichever_drive_is_the_default(monkeypatch):
    monkeypatch.setattr(receipts, "make_drive", lambda cfg: (_ for _ in ()).throw(AssertionError("asked for a drive")))
    out = backup.run(_store(), None, NOW)
    assert out["failed"] and "drive_account" in out["why"]


def test_old_files_go_but_the_first_of_each_month_stays():
    files = [
        {"id": "a", "day": "2026-11-01"},
        {"id": "b", "day": "2026-11-20"},
        {"id": "c", "day": "2026-12-01"},
        {"id": "d", "day": "2027-01-09"},
    ]
    assert [f["id"] for f in backup.stale(files, "2027-01-10")] == ["b"]
    store, drive = _store(), Drive()
    store.tables["semasa_settings"].append({"key": "backup", "value": {"day": "2027-01-09", "files": files}})
    backup.run(store, drive, NOW)
    assert drive.binned == ["b"] and "b" not in [f["id"] for f in _value(store)["files"]]


def test_no_table_of_keys_is_on_the_list_and_every_other_table_was_thought_about():
    never = {
        "semasa_ai_secrets",
        "semasa_ai_provider_secrets",
        "semasa_chatgpt_auth",
        "semasa_chatgpt_accounts",
        "semasa_chatgpt_device",
        "semasa_gemini_keys",
        "semasa_canva_auth",
        "semasa_canva_oauth",
        "semasa_canva_start",
        "semasa_threads_auth",
        "semasa_import_tokens",
        "semasa_telegram_codes",
        "semasa_telegram_link",
        "semasa_credit_accounts",
        "semasa_uploaders",
    }
    assert not never & set(backup.TABLES)
    root = Path(__file__).resolve().parents[2]
    assert (
        "backup_due" in (root / ".github/workflows/backup.yml").read_text()
        and "backup_due" in (root / "supabase/114_planner.sql").read_text()
    )
    sql = (root / "supabase/114_planner.sql").read_text()
    assert (
        "'semasa-private', false" in sql and "enable row level security" in sql and "revoke all on public.%I from anon" in sql
    )
