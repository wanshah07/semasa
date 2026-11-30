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
    assert z.last_analytics == {"posts": 2, "external": 1, "access": True, "platforms": {"facebook": 1, "instagram": 1},
                                "shapes": {"isExternal=False latePostId=yes postId=yes source=None": 1,
                                           "isExternal=True latePostId=no postId=yes source=None": 1}}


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
    assert store.tables[db.LOG][-1]["detail"]["reconcile"] == {"merged": 0, "outside": 1}
    assert "1 posts outside Semasa" in store.tables[db.LOG][-1]["title"]


def test_an_outside_post_on_an_account_semasa_does_not_hold_is_left_out_and_counted():
    store = _store()
    hub = HeldHub([_outside("h2", "instagram", "acc-someone-else", "https://www.instagram.com/p/Zz9/")])
    metrics.run(store, NOW, FakeBuffer([]), hub)
    assert store.tables[db.POST_METRICS] == []
    assert store.tables[db.LOG][-1]["detail"]["zernio"]["other_accounts"] == 1


def test_a_profile_address_never_makes_two_posts_the_same():
    assert metrics.post_key("threads", "https://www.threads.com/@ws.regulab") == ""
    assert metrics.post_key("facebook", "https://www.facebook.com/wsregulab") == ""
    assert metrics.post_key("instagram", "https://www.instagram.com/p/AbC/?utm=x") == "instagram:AbC"
    assert metrics.post_key("instagram", "https://instagram.com/p/AbC") == metrics.post_key("instagram", "https://www.instagram.com/p/AbC/")
    assert metrics.post_key("instagram", "https://www.instagram.com/p/abc/") != metrics.post_key("instagram", "https://www.instagram.com/p/AbC/")
    assert metrics.post_key("facebook", "https://www.facebook.com/permalink.php?story_fbid=123&id=9") == "facebook:123"
    assert metrics.post_key("facebook", "https://www.facebook.com/100_200") == "facebook:100_200"
    assert metrics.post_key("threads", "") == ""


def _echo_store(buffer_rows, zernio_rows_):
    return FakeStore(**{db.SETTINGS: [CHANNELS, {"key": "metrics", "value": {"days_back": 30}}], db.POSTS: [],
                        db.POST_METRICS: [*buffer_rows, *zernio_rows_], db.LOG: []})


def _mrow(i, source, channel, url, words, at, post_id=None):
    return {"id": i, "source": source, "channel": channel, "url": url, "text_head": words, "sent_at": at, "post_id": post_id}


START = "2026-11-01T00:00:00+00:00"


def test_a_zernio_post_buffer_also_lists_keeps_the_row_that_names_the_semasa_post():
    """30 Nov 2026, measured: Buffer lists the page's own posts, so a post Zernio published sat twice, and the Buffer copy (no
    link) read as a post from outside Semasa. The address differs by host and page id; the post id at its end does not."""
    store = _echo_store(
        [_mrow("b1", "buffer", "facebook", "https://www.facebook.com/111/posts/9001", "Cerita satu", "2026-11-29T11:01:28Z")],
        [_mrow("z1", "zernio", "facebook", "https://www.facebook.com/222/posts/9001", "Cerita satu",
               "2026-11-29T11:01:28Z", "p1")])
    assert metrics.reconcile(store, START) == {"merged": 1, "outside": 0}
    assert [r["id"] for r in store.tables[db.POST_METRICS]] == ["z1"]


def test_a_buffer_post_zernio_lists_as_outside_keeps_the_buffer_row_that_is_linked():
    store = _echo_store(
        [_mrow("b2", "buffer", "threads", "https://www.threads.net/@ws.regulab/post/CODE9", "Lama",
               "2026-11-01T04:00:00Z", "p2")],
        [_mrow("z2", "zernio", "threads", "https://www.threads.com/@ws.regulab/post/CODE9", "Lama", "2026-11-01T04:00:00Z")])
    assert metrics.reconcile(store, START) == {"merged": 1, "outside": 0}
    assert [r["id"] for r in store.tables[db.POST_METRICS]] == ["b2"]


def test_with_no_link_on_either_the_zernio_row_is_kept_and_it_is_an_outside_post():
    store = _echo_store(
        [_mrow("b3", "buffer", "instagram", "https://www.instagram.com/p/AbC/", "Hermes", "2026-11-20T04:00:00Z")],
        [_mrow("z3", "zernio", "instagram", "https://instagram.com/p/AbC", "Hermes", "2026-11-20T04:00:00Z")])
    assert metrics.reconcile(store, START) == {"merged": 1, "outside": 1}
    assert [r["id"] for r in store.tables[db.POST_METRICS]] == ["z3"]


def test_same_words_within_half_an_hour_merge_when_the_addresses_do_not_match():
    store = _echo_store(
        [_mrow("b4", "buffer", "instagram", "https://www.instagram.com/p/AAA/", "Teks yang sama persis", "2026-11-20T05:00:00Z"),
         _mrow("b5", "buffer", "instagram", "https://www.instagram.com/p/BBB/", "Teks yang sama persis", "2026-11-20T09:00:00Z")],
        [_mrow("z4", "zernio", "instagram", "https://www.instagram.com/reel/ZZZ/", "Teks yang sama persis",
               "2026-11-20T05:10:00Z")])
    assert metrics.reconcile(store, START) == {"merged": 1, "outside": 2}        # z4 and the 09:00 post, which is another post
    assert {r["id"] for r in store.tables[db.POST_METRICS]} == {"z4", "b5"}


def test_the_same_words_hours_apart_are_two_posts():
    store = _echo_store(
        [_mrow("b8", "buffer", "instagram", "https://www.instagram.com/p/AAA/", "Teks yang sama persis", "2026-11-20T01:00:00Z")],
        [_mrow("z8", "zernio", "instagram", "https://www.instagram.com/reel/ZZZ/", "Teks yang sama persis",
               "2026-11-20T05:00:00Z")])
    assert metrics.reconcile(store, START) == {"merged": 0, "outside": 2}


def test_two_rows_that_name_different_semasa_posts_are_never_merged():
    store = _echo_store(
        [_mrow("b6", "buffer", "facebook", "https://www.facebook.com/1/posts/77", "Sama", "2026-11-20T05:00:00Z", "pA")],
        [_mrow("z6", "zernio", "facebook", "https://www.facebook.com/2/posts/77", "Sama", "2026-11-20T05:00:00Z", "pB")])
    assert metrics.reconcile(store, START) == {"merged": 0, "outside": 0}
    assert len(store.tables[db.POST_METRICS]) == 2


def test_a_post_with_no_partner_and_a_profile_address_is_left_alone():
    store = _echo_store(
        [_mrow("b7", "buffer", "threads", "https://www.threads.com/@ws.regulab", "Satu", "2026-11-20T05:00:00Z")],
        [_mrow("z7", "zernio", "threads", "https://www.threads.com/@ws.regulab", "Lain sama sekali", "2026-11-20T05:00:00Z")])
    assert metrics.reconcile(store, START) == {"merged": 0, "outside": 2}


def test_the_whole_run_keeps_one_row_for_a_zernio_post_buffer_also_lists_and_does_it_again_next_run():
    posts = [{"id": "p1", "status": "posted", "published": {"facebook": {"id": "z1"}}}]
    store = _store(posts)
    buf = FakeBuffer([_node(id="b1", channelId="fb1", channelService="facebook",
                            externalLink="https://www.facebook.com/111/posts/9001", text="Cerita satu",
                            sentAt="2026-10-08T13:04:20Z")])
    zp = _zpost("z1", ["facebook"])
    zp["platformAnalytics"][0].update({"platformPostUrl": "https://www.facebook.com/222/posts/9001"})
    zp.update({"publishedAt": "2026-10-08T13:04:20Z", "content": "Cerita satu"})
    hub = HeldHub([zp])
    hub.by_account = {"acc-facebook": object()}
    for _ in range(2):                         # the passes write both rows again each day; the merge removes the copy again
        metrics.run(store, NOW, buf, hub)
        kept = [(r["source"], r["external_id"], r["post_id"]) for r in store.tables[db.POST_METRICS]]
        assert kept == [("zernio", "z1:facebook", "p1")]
    last = store.tables[db.LOG][-1]
    assert last["detail"]["reconcile"] == {"merged": 1, "outside": 0} and "1 duplicate rows merged" in last["title"]


def test_a_failed_merge_is_a_warning_and_the_figures_are_still_written(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("table locked")
    monkeypatch.setattr(metrics, "reconcile", boom)
    store = _store()
    assert metrics.run(store, NOW, FakeBuffer([_node()]))["written"] == 1
    assert any(r["event"] == "metrics.reconcile_failed" for r in store.tables[db.LOG])
    assert store.tables[db.LOG][-1]["event"] == "metrics.read"


def test_zero_views_beside_impressions_is_not_reported():
    post = _zpost("z5", ["linkedin"])
    post["platformAnalytics"][0]["analytics"].update({"views": 0, "impressions": 94})
    row = metrics.zernio_rows(post, {}, NOW)[0]
    assert row["views"] is None and row["impressions"] == 94
