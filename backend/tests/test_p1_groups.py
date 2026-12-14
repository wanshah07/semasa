"""14 Dec 2026 (Wan: "yes switch on P1 groups"): an official KKM or NPRA statement passes the blocked topics (recalls were
blocked to stop foreign food recalls, not Malaysia's own "Kes sebenar"), and Wan's FAQ answers rank with his own questions."""
from __future__ import annotations

from semasa import autofill

BLOCKED = ("recall", "recalls", "tarik balik")


def _row(url, title):
    return {"url": url, "title": title, "summary": ""}


def test_a_kkm_or_npra_statement_is_exempt_from_the_blocked_topics_and_a_foreign_recall_is_not():
    npra = _row("https://www.npra.gov.my/index.php/ms/kenyataan-media/123", "Produk kosmetik ditarik balik dari pasaran")
    fsq = _row("https://hq.moh.gov.my/fsq/kenyataan", "KKM arah tarik balik produk makanan")
    uk = _row("https://alerts.food.gov.uk/news-alerts/alert/fsa-aa-59-2026", "COOK recalls Bolognese Sauce")
    lookalike = _row("https://npra.gov.my.example.com/x", "Recall")
    assert autofill.exempt_host(npra["url"], autofill.BLOCK_EXEMPT_HOSTS)
    assert autofill.exempt_host(fsq["url"], autofill.BLOCK_EXEMPT_HOSTS)
    assert not autofill.exempt_host(uk["url"], autofill.BLOCK_EXEMPT_HOSTS)
    assert not autofill.exempt_host(lookalike["url"], autofill.BLOCK_EXEMPT_HOSTS), "a look-alike host is not official"
    keep = [r for r in (npra, fsq, uk) if autofill.exempt_host(r["url"], autofill.BLOCK_EXEMPT_HOSTS)
            or not autofill.blocked_by(r, BLOCKED)]
    assert keep == [npra, fsq]


def test_the_exempt_hosts_come_from_settings_and_an_empty_list_exempts_nothing():
    assert autofill.config({"autofill": {}})["blocked_exempt"] == autofill.BLOCK_EXEMPT_HOSTS
    assert autofill.config({"autofill": {"blocked_exempt_hosts": []}})["blocked_exempt"] == ()


def test_a_faq_answer_ranks_with_the_owners_own_questions_after_the_regulator_items():
    folder = {"section": "folder"}
    faq = {"section": "faq"}
    reg = {"section": "regulatory", "title": "Notis", "summary": ""}
    assert autofill.tier(faq) == autofill.tier(folder)
    assert autofill.tier(reg) < autofill.tier(faq)
