"""Valorith's TikTok and Instagram on Zernio (Wan, 1 Dec 2026: "connectkan zernio ke tiktok and instagram valorith.my", then the
two account ids and "kunci baharu (4)"). They are `extra` accounts under their own login (ZERNIO_API_KEY_4) and carry a `brand`:
Hermes can hand a film to them by name, but their posts never enter ws.regulab's Prestasi figures."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_metrics import NOW, FakeBuffer, FakeHub, _outside, _store  # noqa: E402

from semasa import db, metrics, publisher  # noqa: E402

ZCFG = {"enabled": True,
        "accounts": {"instagram": {"id": "acc-instagram", "key": "1"}, "tiktok": {"id": "acc-tiktok", "key": "3"}},
        "extra": {"tiktok_cats": {"id": "acc-cats", "key": "3", "platform": "tiktok", "label": "Cat series"},
                  "valorith_tiktok": {"id": "6b0ee6ac1c27b5fcaca38570", "key": "4", "platform": "tiktok",
                                      "label": "Valorith (valorith.my)", "brand": "valorith"},
                  "valorith_instagram": {"id": "6b0ee7d5a2e0a996365143e3", "key": "4", "platform": "instagram",
                                         "label": "Valorith (valorith.my)", "brand": "valorith"}}}


def test_the_valorith_accounts_are_extras_with_their_brand_and_the_cat_series_has_none():
    extra = publisher.zernio_extra_accounts(ZCFG)
    assert extra["valorith_tiktok"] == {"id": "6b0ee6ac1c27b5fcaca38570", "key": "4", "platform": "tiktok",
                                        "label": "Valorith (valorith.my)", "brand": "valorith"}
    assert extra["valorith_instagram"]["platform"] == "instagram" and extra["valorith_instagram"]["key"] == "4"
    assert extra["tiktok_cats"]["brand"] == ""
    assert "valorith_tiktok" not in publisher.zernio_accounts(ZCFG), "never a ws.regulab platform: the queue cap reads these"


def test_the_hub_holds_the_valorith_accounts_only_with_their_own_key_and_sets_them_apart(monkeypatch):
    for n in "123":
        monkeypatch.setenv(f"ZERNIO_API_KEY_{n}", f"secret-{n}")
    monkeypatch.delenv("ZERNIO_API_KEY_4", raising=False)
    hub = publisher.zernio_hub(ZCFG)
    assert "6b0ee6ac1c27b5fcaca38570" not in hub.by_account, "no key 4 yet: the accounts are inert, nothing is sent to them"
    assert hub.apart == set()
    monkeypatch.setenv("ZERNIO_API_KEY_4", "secret-4")
    hub = publisher.zernio_hub(ZCFG)
    assert {"6b0ee6ac1c27b5fcaca38570", "6b0ee7d5a2e0a996365143e3"} <= set(hub.by_account)
    assert hub.apart == {"6b0ee6ac1c27b5fcaca38570", "6b0ee7d5a2e0a996365143e3"}
    assert hub.by_account["6b0ee6ac1c27b5fcaca38570"] is hub.by_account["6b0ee7d5a2e0a996365143e3"], "one login, one client"
    assert hub.by_account["acc-cats"] is hub.by_account["acc-tiktok"] and hub.by_account["acc-cats"] is not hub.by_account[
        "6b0ee7d5a2e0a996365143e3"]


class ApartHub(FakeHub):
    by_account = {"acc-instagram": object(), "acc-valorith-ig": object()}
    apart = {"acc-valorith-ig"}


def test_a_post_on_valorith_instagram_never_enters_ws_regulabs_figures():
    store = _store()
    hub = ApartHub([_outside("h1", "instagram", "acc-instagram", "https://www.instagram.com/p/AbC12/"),
                    _outside("v1", "instagram", "acc-valorith-ig", "https://www.instagram.com/p/ValOr1/")])
    metrics.run(store, NOW, FakeBuffer([]), hub)
    ids = {r["external_id"] for r in store.tables[db.POST_METRICS]}
    assert ids == {"h1:instagram"}, "ws.regulab's own Instagram post is kept; Valorith's is not counted beside it"
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["other_accounts"] == 1


def test_a_hub_with_no_apart_account_counts_as_before():
    class Plain(FakeHub):
        by_account = {"acc-instagram": object()}
    store = _store()
    metrics.run(store, NOW, FakeBuffer([]), Plain([_outside("h1", "instagram", "acc-instagram", "https://www.instagram.com/p/AbC12/")]))
    assert {r["external_id"] for r in store.tables[db.POST_METRICS]} == {"h1:instagram"}
