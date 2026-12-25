"""This repo is public: anyone reads a card ending or an account number written in it (migrations 028 and 030 once had them)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLACES = ("supabase/**/*.sql", "supabase/functions/**/*.js", "supabase/functions/**/*.ts", "ops/**/*.md", "ops/**/*.py", "*.md",
          "backend/semasa/**/*.py", "backend/tests/*.py", "web/src/**/*.js", "web/src/**/*.jsx", "web/*.mjs")
MADE_UP = {"1234", "1234567890"}
CARD = re.compile(r"(?:card|kad|visa|mastercard)\s*(?:\.{2,}|\*{2,}|x{2,}|ending(?: in)?|berakhir)\s*(\d{4})\b", re.I)
ACCOUNT = re.compile(r"account_(?:no|ref)[\"']?\s*[:=,]\s*[\"'](\d[\d -]{6,})[\"']", re.I)


def found(text):
    return [m for rx in (CARD, ACCOUNT) for m in rx.findall(text) if m not in MADE_UP]


def test_the_check_sees_what_it_is_for():
    assert found("'card ...' ") == [] and found("Visa ...1234") == []
    assert found("Visa ..." + "9876") == ["9876"] and found("'account_no', '" + "98765432" + "'") == ["98765432"]
    assert found('account_no: "' + "98765432" + '"') == ["98765432"]


def test_no_card_ending_or_account_number_is_written_in_the_repo():
    files = {p for g in PLACES for p in ROOT.glob(g) if "node_modules" not in p.parts}
    assert len(files) > 200
    bad = sorted(str(p.relative_to(ROOT)) for p in files if found(p.read_text(encoding="utf-8", errors="ignore")))
    assert bad == [], "private details in a public repo (the value is not printed: the CI log is public too)"
