"""A story an outside agent sent (supabase/functions/semasa-import-post) is written like any of Semasa's own."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from semasa import ideas

LOGIC = Path(__file__).resolve().parents[2] / "supabase" / "functions" / "semasa-import-post" / "logic.js"


def _row(fmt: str) -> dict:
    """The row the function really writes, built by its own code."""
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    story = {"title": "NPRA batalkan notifikasi satu produk", "issuer": "NPRA", "source_url": "https://www.npra.gov.my/n1",
             "facts": "Fakta daripada notis rasmi. " * 10, "domain": "kosmetik", "idempotency_key": "k1", "format": fmt}
    code = (f"const m = await import({json.dumps(LOGIC.as_uri())}); const p = m.parsePost({json.dumps(story)}); "
            "console.log(JSON.stringify(m.ideaRow('i1', p.post, {id: 't1', label: 'hermes'}, 'f')))")
    done = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


@pytest.mark.parametrize("fmt", ["carousel", "poster"])
def test_an_imported_story_is_drawn_in_the_house_format(fmt):
    row = _row(fmt)
    assert ideas.format_of(row) == fmt and ideas.house_only(row) and ideas.look_of(row) == ideas.DEFAULT_LOOK
    assert row["domain"] in ideas.DOMAINS and row["status"] == "new"


def test_an_imported_comic_is_a_comic():
    assert ideas.format_of(_row("comic")) == "comic"
