"""Prestasi: Buffer's per-post figures → semasa_post_metrics rows, joined to the Semasa post that sent them."""
from datetime import UTC, datetime

import pytest
from fakestore import FakeStore

from semasa import db, metrics
from semasa.senders import SendError

NOW = datetime(2026, 10, 9, 5, 10, tzinfo=UTC)
CHANNELS = {"key": "channels",
            "value": {"buffer": {"organizationId": "org1", "facebook": "fb1", "instagram": "ig1", "threads": "th1"}}}


def _node(**kw):
    base = {"id": "b1", "status": "sent", "channelId": "th1", "channelService": "threads", "dueAt": "2026-10-08T13:00:00.000Z",
            "sentAt": "2026-10-08T13:04:20.192Z", "text": "Kod macam LM10 bukan bukti lemak babi. " * 10,
            "externalLink": "https://www.threads.com/@ws.regulab/post/x", "metricsUpdatedAt": "2026-10-09T01:29:13.026Z",
            "metrics": [{"type": "reactions", "value": 10, "unit": "count"}, {"type": "comments", "value": 0, "unit": "count"},
                        {"type": "engagementRate", "value": 5.11, "unit": "percentage"},
                        {"type": "views", "value": 274, "unit": "count"}, {"type": "quotes", "value": 0, "unit": "count"},
                        {"type": "reposts", "value": 4, "unit": "count"}]}
    base.update(kw)
    return base


class FakeBuffer:
    def __init__(self, nodes):
        self.nodes, self.asked = nodes, []

    def sent_with_metrics(self, channel_ids, start, end):
        self.asked.append((channel_ids, start, end))
        return self.nodes


def _store(posts=()):
    return FakeStore(**{db.SETTINGS: [CHANNELS, {"key": "metrics", "value": {"days_back": 30}}], db.POSTS: list(posts),
                        db.POST_METRICS: [], db.LOG: []})


def test_normalise_maps_each_network_and_leaves_the_rest_null():
    th = metrics.normalise(_node()["metrics"])
    assert th["views"] == 274 and th["reactions"] == 10 and th["reposts"] == 4 and th["engagement"] == 5.11
    assert th["reach"] is None and th["impressions"] is None
    fb = metrics.normalise([{"type": "impressions", "value": 34.0}, {"type": "clicks", "value": 1},
                            {"type": "unknownThing", "value": 9}])
    assert fb["impressions"] == 34 and fb["clicks"] == 1 and fb["views"] is None
    assert metrics.normalise(None)["views"] is None


def test_rows_are_written_linked_to_the_semasa_post_and_asked_in_the_window():
    posts = [{"id": "p1", "status": "posted", "published": {"threads": {"id": "b1", "status": "sent"}, "facebook": {"id": "b2"}}},
             {"id": "p2", "status": "draft", "published": {}}]
    store = _store(posts)
    buf = FakeBuffer([_node(), _node(id="b9", channelId="fb1", channelService="facebook", metrics=[]),
                      _node(id="li", channelService="linkedin")])
    counts = metrics.run(store, NOW, buf)
    assert counts == {"read": 2, "written": 2, "linked": 1, "no_figures": 1}
    rows = {r["external_id"]: r for r in store.tables[db.POST_METRICS]}
    assert rows["b1"]["post_id"] == "p1" and rows["b1"]["views"] == 274 and rows["b1"]["channel"] == "threads"
    assert rows["b1"]["sent_at"] == "2026-10-08T13:04:20.192Z" and len(rows["b1"]["text_head"]) == 200
    assert rows["b9"]["post_id"] is None and rows["b9"]["views"] is None and rows["b9"]["metrics"] == []
    assert buf.asked[0][0] == ["fb1", "ig1", "th1"] and buf.asked[0][1].startswith("2026-09-09")
    assert store.tables[db.LOG][-1]["event"] == "metrics.read"
    # a second run updates the same rows rather than adding
    buf.nodes[0]["metrics"][3]["value"] = 300
    metrics.run(store, NOW, buf)
    assert len(store.tables[db.POST_METRICS]) == 2
    assert {r["external_id"]: r for r in store.tables[db.POST_METRICS]}["b1"]["views"] == 300


def test_no_channel_ids_is_a_refusal_that_is_logged():
    store = FakeStore(**{db.SETTINGS: [{"key": "channels", "value": {}}], db.POSTS: [], db.POST_METRICS: [], db.LOG: []})
    with pytest.raises(SendError):
        metrics.run(store, NOW, FakeBuffer([]))
    assert store.tables[db.LOG][-1]["event"] == "metrics.failed"


def test_no_key_skips_with_a_warning(monkeypatch):
    monkeypatch.delenv("BUFFER_API_KEY", raising=False)
    store = _store()
    assert metrics.run(store, NOW)["written"] == 0
    assert store.tables[db.LOG][-1]["event"] == "metrics.skipped"


# --- Zernio (Wan, 11 Nov 2026: "linkedn no analysis, add for tiktok") ------------------------------------------------

class FakeHub:
    def __init__(self, posts):
        self.posts, self.asked = posts, None

    def analytics(self, start, end):
        self.asked = (start, end)
        return self.posts


def _zpost(late, platforms, **kw):
    return {"postId": "ext-" + late, "latePostId": late, "content": "Notifikasi bukan kelulusan",
            "publishedAt": "2026-11-10T02:30:00Z",
            "platformAnalytics": [{"platform": p, "status": "published", "accountId": "acc-" + p, "platformPostUrl": f"https://x/{p}",
                                   "analytics": {"views": 120, "likes": 7, "comments": 2, "shares": 1, "impressions": 150,
                                                 "engagementRate": 6.67, "lastUpdated": "2026-11-11T01:00:00Z"}}
                                  for p in platforms], **kw}


def test_zernio_post_is_one_row_per_platform_with_tiktok_and_linkedin():
    rows = metrics.zernio_rows(_zpost("z1", ["tiktok", "linkedin", "instagram"]), {"z1": "post-1"}, NOW)
    assert [r["channel"] for r in rows] == ["tiktok", "linkedin", "instagram"]
    r = rows[0]
    assert (r["source"], r["external_id"], r["post_id"], r["channel_id"]) == ("zernio", "z1:tiktok", "post-1", "acc-tiktok")
    got = (r["views"], r["reactions"], r["comments"], r["shares"], r["impressions"], r["engagement"])
    assert got == (120, 7, 2, 1, 150, 6.67)
    assert r["quotes"] is None and r["url"] == "https://x/tiktok"


def test_zernio_failed_platform_and_unknown_platform_have_no_row():
    post = _zpost("z2", ["threads", "youtube"])
    post["platformAnalytics"].append({"platform": "facebook", "status": "failed", "analytics": {}})
    assert [r["channel"] for r in metrics.zernio_rows(post, {}, NOW)] == ["threads"]


def test_zernio_pass_writes_beside_buffer_and_links_the_post():
    posts = [{"id": "post-9", "status": "posted", "published": {"linkedin": {"id": "z9", "route": "zernio"}}}]
    store = _store(posts)
    hub = FakeHub([_zpost("z9", ["linkedin"]), _zpost("z9", ["linkedin"])])       # the same post twice is one row
    counts = metrics.run(store, NOW, FakeBuffer([]), hub)
    written = [r for r in store.tables[db.POST_METRICS] if r["source"] == "zernio"]
    assert len(written) == 1 and written[0]["post_id"] == "post-9" and counts["written"] == 1
    assert hub.asked[0][:10] == "2026-10-12" or hub.asked[0] < NOW.isoformat()


def test_table_refusing_zernio_is_a_warning_not_a_failure():
    class Refusing(FakeHub):
        def analytics(self, start, end):
            raise RuntimeError('violates check constraint "semasa_post_metrics_source_check"')
    store = _store([])
    assert metrics.run(store, NOW, FakeBuffer([]), Refusing([]))["written"] == 0
    assert any(r["event"] == "metrics.zernio_blocked" for r in store.tables[db.LOG])


def test_a_login_that_answers_nothing_is_named_in_the_log():
    hub = FakeHub([_zpost("z3", ["threads"])])
    hub.last_analytics = [{"accounts": ["acc-fb", "acc-li"], "posts": 0, "access": False, "platforms": {}},
                          {"accounts": ["acc-th"], "posts": 1, "access": True, "platforms": {"threads": 1}}]
    store = _store([])
    metrics.run(store, NOW, FakeBuffer([]), hub)
    warned = [r for r in store.tables[db.LOG] if r["event"] == "metrics.zernio_empty"]
    assert len(warned) == 1 and "acc-fb, acc-li" in warned[0]["title"] and "no analytics access" in warned[0]["title"]


def test_zernio_login_reads_its_own_posts_and_the_ones_published_outside_it():
    """Wan, 29 Nov 2026: posts by Hermes and posts not through Semasa count. The filtered read (Zernio's own) and the unfiltered
    one are unioned, so an outside post is kept and nothing the first read held is lost."""
    from semasa.senders import Zernio

    class Http:
        def __init__(self):
            self.asked = []

        def request(self, method, url, **kw):
            self.asked.append(kw["params"].get("source"))
            posts = [{"postId": "e1", "latePostId": "z1", "isExternal": False, "platformAnalytics": [{"platform": "facebook"}]}]
            if kw["params"].get("source") != "late":
                posts += [posts[0], {"postId": "e2", "latePostId": None, "isExternal": True,
                                     "platformAnalytics": [{"platform": "instagram"}]}]

            class R:
                status_code = 200

                @staticmethod
                def json():
                    return {"posts": posts, "hasAnalyticsAccess": True}
            return R()

    http = Http()
    z = Zernio("k", session=http, sleep=lambda s: None)
    rows = z.analytics("2026-10-01", "2026-11-12")
    assert [r["postId"] for r in rows] == ["e1", "e2"] and http.asked == ["late", None]       # the shared post is read once
    assert z.last_analytics == {"posts": 2, "external": 1, "access": True, "platforms": {"facebook": 1, "instagram": 1}}


def _outside(pid, platform, account, url, words="Satu cerita yang Hermes siarkan sendiri", at="2026-11-27T04:00:00Z"):
    return {"postId": pid, "latePostId": None, "isExternal": True, "content": words, "publishedAt": at,
            "platformAnalytics": [{"platform": platform, "status": "published", "accountId": account, "platformPostUrl": url,
                                   "analytics": {"views": 300, "likes": 12, "comments": 3, "engagementRate": 5.0}}]}


class HeldHub(FakeHub):
    by_account = {"acc-instagram": object(), "acc-threads": object(), "acc-linkedin": object()}


def test_a_post_published_outside_zernio_is_kept_unlinked_and_counted():
    store = _store([{"id": "p1", "status": "posted", "published": {"linkedin": {"id": "z1"}}}])
    hub = HeldHub([_zpost("z1", ["linkedin"]), _outside("h1", "instagram", "acc-instagram", "https://www.instagram.com/p/AbC12/")])
    counts = metrics.run(store, NOW, FakeBuffer([]), hub)
    rows = {r["external_id"]: r for r in store.tables[db.POST_METRICS]}
    assert set(rows) == {"z1:linkedin", "h1:instagram"} and counts["written"] == 2
    assert rows["h1:instagram"]["post_id"] is None and rows["h1:instagram"]["views"] == 300       # not through Semasa
    assert rows["z1:linkedin"]["post_id"] == "p1"
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["outside"] == 1
    assert "1 posted outside Semasa" in store.tables[db.LOG][-1]["title"]


def test_an_outside_post_on_an_account_semasa_does_not_hold_is_left_out_and_counted():
    store = _store()
    hub = HeldHub([_outside("h2", "instagram", "acc-someone-else", "https://www.instagram.com/p/Zz9/")])
    metrics.run(store, NOW, FakeBuffer([]), hub)
    assert store.tables[db.POST_METRICS] == []
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["other_accounts"] == 1


def test_an_outside_post_that_buffer_sent_is_one_post_not_two():
    """Zernio lists a Buffer post as an outside post. Matched by its address under another host spelling, and by its words and
    minute when the address does not match."""
    store = _store()
    buf = FakeBuffer([_node(id="b1", externalLink="https://www.threads.net/@ws.regulab/post/CODE9", text="Cerita Buffer satu",
                            sentAt="2026-11-27T04:00:00Z"),
                      _node(id="b2", channelId="ig1", channelService="instagram", externalLink="https://www.instagram.com/p/OTHER/",
                            text="Teks yang sama persis di Instagram", sentAt="2026-11-27T05:00:00Z", metrics=[])])
    hub = HeldHub([_outside("o1", "threads", "acc-threads", "https://www.threads.com/@ws.regulab/post/CODE9", words="lain"),
                   _outside("o2", "instagram", "acc-instagram", "https://instagram.com/reel/NOMATCH/",
                            words="Teks yang sama persis di Instagram", at="2026-11-27T05:10:00Z"),
                   _outside("o3", "instagram", "acc-instagram", "https://www.instagram.com/p/Fresh1/", words="Hermes sahaja",
                            at="2026-11-27T05:10:00Z")])
    counts = metrics.run(store, NOW, buf, hub)
    ids = {r["external_id"] for r in store.tables[db.POST_METRICS]}
    assert ids == {"b1", "b2", "o3:instagram"} and counts["written"] == 3
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["buffer_copies"] == 2


def test_a_profile_address_never_makes_two_posts_the_same():
    assert metrics.post_key("threads", "https://www.threads.com/@ws.regulab") == ""
    assert metrics.post_key("facebook", "https://www.facebook.com/wsregulab") == ""
    assert metrics.post_key("instagram", "https://www.instagram.com/p/AbC/?utm=x") == "instagram:AbC"
    assert metrics.post_key("instagram", "https://instagram.com/p/AbC") == metrics.post_key("instagram", "https://www.instagram.com/p/AbC/")
    assert metrics.post_key("instagram", "https://www.instagram.com/p/abc/") != metrics.post_key("instagram", "https://www.instagram.com/p/AbC/")
    assert metrics.post_key("facebook", "https://www.facebook.com/permalink.php?story_fbid=123&id=9") == "facebook:123"
    assert metrics.post_key("facebook", "https://www.facebook.com/100_200") == "facebook:100_200"
    assert metrics.post_key("threads", "") == ""


def test_when_buffer_failed_an_outside_post_on_a_buffer_channel_waits_for_the_next_run():
    class Down(FakeBuffer):
        def sent_with_metrics(self, *a):
            raise SendError("timeout", "Buffer is not answering")
    store = _store()
    hub = HeldHub([_outside("h3", "instagram", "acc-instagram", "https://www.instagram.com/p/New/"),
                   _outside("h4", "linkedin", "acc-linkedin", "https://www.linkedin.com/feed/update/urn:li:share:1")])
    metrics.run(store, NOW, Down([]), hub)
    # LinkedIn has no Buffer copy to be mistaken for, so it is kept
    assert {r["external_id"] for r in store.tables[db.POST_METRICS]} == {"h4:linkedin"}
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["held_back"] == 1


def test_zero_views_beside_impressions_is_not_reported():
    post = _zpost("z5", ["linkedin"])
    post["platformAnalytics"][0]["analytics"].update({"views": 0, "impressions": 94})
    row = metrics.zernio_rows(post, {}, NOW)[0]
    assert row["views"] is None and row["impressions"] == 94
