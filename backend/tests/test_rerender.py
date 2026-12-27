"""Redraw approved artwork in place and keep the approval (Wan, 11 Nov 2026)."""

import shutil
import subprocess
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fakestore import FakeStore

from semasa import db, media_generator, rerender

NOW = datetime(2026, 11, 11, 1, 30, tzinfo=UTC)          # 09:30 MYT
BASE = "https://x.supabase.co/storage/v1/object/public/semasa-generated/"


class Zernio:
    def __init__(self, fail_on=None):
        self.deleted, self.fail_on = [], fail_on

    def delete(self, post_id, account_id=""):
        if post_id == self.fail_on:
            from semasa.senders import SendError
            raise SendError("refused", "Zernio refused (500)")
        self.deleted.append((post_id, account_id))
        return {}


def _rec(i, status="scheduled", route="zernio"):
    return {"id": f"z{i}", "route": route, "status": status, "account": f"a{i}"}


def _post(pid="p1", date="2026-11-12", slot="13:00", status="scheduled", media=("m1",), stream="regulab", published=None):
    return {"id": pid, "stream": stream, "status": status, "date": date, "slot": slot, "media_ids": list(media),
            "published": published if published is not None else {"instagram": _rec(1), "threads": _rec(2)},
            "errors": {}}


def _slides(mid="m1", **meta):
    return {"id": mid, "mode": "slides", "type": "image", "status": "done", "generated_media_url": BASE + "old1.jpg",
            "meta": {"slides": [{"title": "T", "points": []}], "slide_urls": [BASE + "old1.jpg", BASE + "old2.jpg"],
                     "slide_paths": ["old1.jpg", "old2.jpg"], "stream": "regulab", **meta}}


def _store(posts, media):
    return FakeStore(semasa_posts=posts, media_generations=media, semasa_motions=[], semasa_log=[])


CURRENT = rerender.carousel.COVER_VERSION


def test_who_is_redrawn_and_who_is_left_alone():
    # Wan, 22 Nov 2026: "make sure all using new cover": a carousel whose cover is the old design (no cover_v) is redrawn too, a
    # draft included (nothing is held at a sender); one already on the current cover (a short title + a cut-out, 23 Nov 2026,
    # COVER_VERSION 3) is left alone, and one on the earlier white cover (cover_v 2) is redrawn too
    posts = [_post("ok"), _post("soon", date="2026-11-11", slot="10:30"), _post("linkedin", stream="linkedin"),
             _post("sent", published={"instagram": _rec(1, "sent")}), _post("old", media=("mc",)),
             _post("new", media=("mn",)), _post("design", media=("md",)),
             _post("draft", status="draft", media=("mc",), published={}), _post("undated", date=None, slot=None)]
    media = [_slides("m1"), _slides("mc", cover=True), _slides("mn", cover=True, cover_v=CURRENT), _slides("md", design="poster")]
    got = rerender.candidates(_store(posts, media), NOW)
    assert [(c["post"]["id"], c["kind"]) for c in got] == [("ok", "carousel"), ("old", "carousel"), ("draft", "carousel")]
    assert rerender.candidates(_store(posts, media), NOW, only={"nope"}) == []


def test_a_draft_is_redrawn_without_touching_any_sender(monkeypatch):
    post = _post("d", status="draft", media=("mc",), published={})
    store, z = _store([post], [_slides("mc", cover=True)]), Zernio()
    monkeypatch.setattr(rerender, "redraw_carousel", lambda st, m, s: "done")
    out = rerender.run(store, NOW, clients={"zernio": z}, settings=object())
    assert out["done"] == 1 and z.deleted == []
    assert store.tables["semasa_posts"][0]["status"] == "draft", "a draft stays a draft"


def test_a_dry_run_changes_nothing():
    store = _store([_post()], [_slides()])
    out = rerender.run(store, NOW, dry=True)
    assert out["candidates"] == 1 and "carousel" in out["lines"][0]
    assert store.tables["semasa_posts"][0]["published"] and store.tables["media_generations"][0]["status"] == "done"


def test_a_carousel_is_drawn_again_its_zernio_copy_deleted_and_the_approval_kept(monkeypatch):
    seen = {}

    def fake_slides(store, row, settings, llm=None):
        seen["status_during"] = store.tables["media_generations"][0]["status"]
        seen["post_during"] = dict(store.tables["semasa_posts"][0])
        meta = {**row["meta"], "cover": True, "closing_logo": True, "slide_urls": [BASE + "n1.jpg", BASE + "n2.jpg"]}
        db_row = store.tables["media_generations"][0]
        db_row.update(status="done", generated_media_url=BASE + "n1.jpg", meta=meta)
        return True
    monkeypatch.setattr(media_generator, "process_slides", fake_slides)
    store, z = _store([_post()], [_slides()]), Zernio()
    out = rerender.run(store, NOW, clients={"zernio": z}, settings=SimpleNamespace())
    assert out["done"] == 1 and out["failed"] == 0
    assert z.deleted == [("z1", "a1"), ("z2", "a2")]
    post = store.tables["semasa_posts"][0]
    assert post["status"] == "approved" and post["published"] == {} and post["date"] == "2026-11-12" and post["slot"] == "13:00"
    assert seen["status_during"] == "processing"                 # held back from the publisher while it is redrawn
    assert seen["post_during"]["published"] == {}                # the Zernio copy was gone BEFORE the old files could be
    m = store.tables["media_generations"][0]
    assert m["status"] == "done" and m["meta"]["cover"] is True
    assert [r["event"] for r in store.tables["semasa_log"]] == ["post.rerendered"]


def test_a_redraw_that_fails_puts_the_old_artwork_back_and_the_post_is_queued_again(monkeypatch):
    def boom(store, row, settings, llm=None):
        store.tables["media_generations"][0].update(status="error", generated_media_url=None, error="no")
        raise RuntimeError("renderer down")
    monkeypatch.setattr(media_generator, "process_slides", boom)
    store = _store([_post()], [_slides()])
    out = rerender.run(store, NOW, clients={"zernio": Zernio()}, settings=SimpleNamespace())
    assert out["done"] == 0 and out["failed"] == 1
    m = store.tables["media_generations"][0]
    assert m["status"] == "done" and m["generated_media_url"] == BASE + "old1.jpg" and not m["meta"].get("cover")
    assert store.tables["semasa_posts"][0]["status"] == "approved"      # the publisher queues it again with what it had


def test_a_copy_zernio_will_not_delete_leaves_the_post_exactly_as_it_was():
    post = _post(published={"instagram": _rec(1), "threads": _rec(2)})
    store = _store([post], [_slides()])
    out = rerender.run(store, NOW, clients={"zernio": Zernio(fail_on="z1")}, settings=SimpleNamespace())
    assert out["failed"] == 1 and "NOT touched" in out["lines"][0]
    kept = store.tables["semasa_posts"][0]
    assert kept["published"] == post["published"] and kept["status"] == "scheduled"
    assert store.tables["media_generations"][0]["status"] == "done"


def test_the_channels_already_deleted_are_cleared_when_a_later_one_fails():
    store = _store([_post()], [_slides()])
    out = rerender.run(store, NOW, clients={"zernio": Zernio(fail_on="z2")}, settings=SimpleNamespace())
    post = store.tables["semasa_posts"][0]
    assert out["failed"] == 1 and list(post["published"]) == ["threads"] and post["status"] == "approved"


def test_a_post_held_by_buffer_is_never_touched():
    store = _store([_post(published={"instagram": _rec(1, route="buffer")})], [_slides()])
    z = Zernio()
    out = rerender.run(store, NOW, clients={"zernio": z}, settings=SimpleNamespace())
    assert out["failed"] == 1 and z.deleted == [] and store.tables["semasa_posts"][0]["published"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_film_gets_its_cover_in_place(tmp_path, monkeypatch):
    film = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xaa3333:s=270x480:r=30:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(film)], check=True)
    monkeypatch.setattr(rerender.requests, "get", lambda url, timeout=0: SimpleNamespace(
        content=film.read_bytes(), raise_for_status=lambda: None))
    uploads = []
    monkeypatch.setattr(db, "upload_generated", lambda store, path, data, ct: uploads.append(path) or BASE + path)
    media = {"id": "mf", "type": "video", "status": "done", "generated_media_url": BASE + "motion/f1-social.mp4",
             "reference_url": BASE + "motion/f1.mp4", "meta": {"flow": "motion", "motion_id": "f1", "seconds": 2}}
    store = FakeStore(semasa_posts=[_post(media=("mf",))], media_generations=[media], semasa_log=[],
                      semasa_motions=[{"id": "f1", "title": "Satu", "video_path": "motion/f1.mp4",
                                       "video_url": BASE + "motion/f1.mp4",
                                       "social_url": BASE + "motion/f1-social.mp4", "poster_url": BASE + "motion/f1.jpg",
                                       "script": [{"heading": "Kesan sampingan ni akan hilang sendiri?", "kicker": "Kosmetik"}],
                                       "check_report": {}}])
    out = rerender.run(store, NOW, clients={"zernio": Zernio()}, settings=SimpleNamespace())
    assert out["done"] == 1, out["lines"]
    f = store.tables["semasa_motions"][0]
    assert f["video_url"] != BASE + "motion/f1.mp4" and f["duration_s"] > 2.8 and f["check_report"]["cover"]
    m = store.tables["media_generations"][0]
    assert m["status"] == "done" and m["meta"]["cover_added_at"] and m["generated_media_url"] == f["social_url"]
    assert store.removed and set(store.removed[0][1]) == {"motion/f1.mp4", "motion/f1-social.mp4", "motion/f1.jpg"}
    assert rerender.candidates(store, NOW) == []                        # once only


def test_threads_posts_with_a_line_of_tags_alone_are_queued_again_and_the_rest_left():
    def with_text(pid, text, status="scheduled"):
        p = _post(pid, status=status)
        p["lang"], p["text"] = "bm", {"bm": {"threads": text}}
        return p
    posts = [with_text("bad", "Ayat.\n\n#Tag"), with_text("fine", "Ayat.\n\nLagi ayat."),
             _post("no_threads", published={"instagram": _rec(1)})]
    store = _store(posts, [])
    z = Zernio()
    res = rerender.requeue_threads(store, z, NOW)
    assert (res["candidates"], res["done"], res["failed"]) == (1, 1, 0)
    assert z.deleted == [("z2", "a2")]
    row = {p["id"]: p for p in store.table(db.POSTS).select("*").execute().data}
    assert "threads" not in row["bad"]["published"] and "instagram" in row["bad"]["published"]      # the other channel stays
    assert row["bad"]["status"] == "approved" and "threads" in row["fine"]["published"]
    dry = rerender.requeue_threads(_store(posts, []), Zernio(), NOW, dry=True)
    assert dry["candidates"] == 1 and dry["done"] == 0


def test_a_refused_delete_leaves_the_threads_post_exactly_as_it_was():
    p = _post("bad")
    p["lang"], p["text"] = "bm", {"bm": {"threads": "Ayat.\n\n#Tag"}}
    store = _store([p], [])
    res = rerender.requeue_threads(store, Zernio(fail_on="z2"), NOW)
    assert (res["done"], res["failed"]) == (0, 1)
    assert store.table(db.POSTS).select("*").execute().data[0]["published"]["threads"]["id"] == "z2"


class _Hub(Zernio):
    def __init__(self):
        super().__init__()
        self.sent = []

    def create(self, channel_id, service, text, pictures, alt, due_at):
        self.sent.append((channel_id, service, text, pictures, due_at))
        return {"id": "znew", "status": "sent", "channelId": channel_id, "dueAt": None,
                "externalLink": "https://www.threads.com/@x/post/1"}

    def create_video(self, channel_id, service, text, video, due_at):
        return self.create(channel_id, service, text, [video["url"]], "", due_at)

    def confirm(self, post_id, **kw):
        return {"id": post_id, "status": "sent", "externalLink": "https://www.threads.com/@x/post/1"}


def _send_setup(monkeypatch, published):
    from semasa import publisher
    post = _post("late", date="2026-11-11", slot="10:30", published=published)
    post["lang"], post["text"], post["channels"] = "bm", {"bm": {"threads": "Ayat satu.\n\n#Tag"}}, ["threads"]
    store = _store([post], [{"id": "m1", "status": "done", "type": "image", "mode": "slides",
                             "generated_media_url": BASE + "a.jpg", "meta": {"slide_urls": [BASE + "a.jpg", BASE + "b.jpg"]}}])
    monkeypatch.setattr(publisher, "load_settings", lambda s: {"channels": {"zernio": {
        "enabled": True, "accounts": {"threads": {"id": "acct-t", "key": "1"}}}}})
    monkeypatch.setattr(publisher, "post_channels", lambda settings, p, has_video=None: ["threads"])
    return store


def test_send_now_sends_the_one_empty_channel_past_the_lateness_rule(monkeypatch):
    store = _send_setup(monkeypatch, {})
    hub = _Hub()
    out = rerender.send_now(store, hub, "late", "threads", datetime(2026, 11, 11, 3, 30, tzinfo=UTC))
    assert out.startswith("threads sent now"), out
    assert hub.sent and hub.sent[0][4] is None                      # no scheduled time: Zernio publishes at once
    row = store.table(db.POSTS).select("*").execute().data[0]
    assert row["published"]["threads"]["status"] == "sent" and row["published"]["threads"]["mode"] == "shareNow"
    assert row["status"] == "posted"


def test_send_now_leaves_a_channel_that_already_has_a_record(monkeypatch):
    store = _send_setup(monkeypatch, {"threads": _rec(9, "scheduled")})
    hub = _Hub()
    assert rerender.send_now(store, hub, "late", "threads", NOW).startswith("not sent: threads already has a record")
    assert hub.sent == []


def test_a_film_made_with_its_cover_is_never_given_a_second_one():
    """Wan, 11 Nov 2026 (Instagram needs the cover): a film whose own report says it opens on the cover is not a candidate."""
    film = {"id": "mf", "mode": "clip", "type": "video", "status": "done", "generated_media_url": BASE + "f.mp4",
            "meta": {"flow": "motion", "motion_id": "f1"}}
    store = FakeStore(semasa_posts=[_post("pf", media=("mf",))], media_generations=[film],
                      semasa_motions=[{"id": "f1", "check_report": {"cover": {"seconds": 1.1}}}], semasa_log=[])
    assert rerender.candidates(store, NOW) == []
    bare = FakeStore(semasa_posts=[_post("pf", media=("mf",))], media_generations=[film],
                     semasa_motions=[{"id": "f1", "check_report": {}}], semasa_log=[])
    assert [c["kind"] for c in rerender.candidates(bare, NOW)] == ["film"]


def _req_store(posts, media, requests):
    return FakeStore(semasa_posts=posts, media_generations=media, semasa_motions=[], semasa_log=[], semasa_post_redraws=requests)


def test_a_redraw_request_redraws_that_one_post_whatever_its_cover(monkeypatch):
    # Wan, 24 Nov 2026: "add redraw in semasa and telegram button": the cover is already current, the button redraws it anyway
    def fake_slides(store, row, settings, llm=None):
        db_row = store.tables["media_generations"][0]
        db_row.update(status="done", generated_media_url=BASE + "n1.jpg", meta={**row["meta"], "slide_urls": [BASE + "n1.jpg"]})
        return True
    monkeypatch.setattr(media_generator, "process_slides", fake_slides)
    reqs = [{"id": "r1", "post_id": "p1", "state": "pending"}, {"id": "r2", "post_id": "li", "state": "pending"},
            {"id": "r3", "post_id": "gone", "state": "pending"}, {"id": "r4", "post_id": "soon", "state": "pending"}]
    store = _req_store([_post("p1"), _post("li", stream="linkedin"), _post("soon", date="2026-11-11", slot="10:30")],
                       [_slides("m1", cover=True, cover_v=CURRENT)], reqs)
    out = rerender.run_requests(store, NOW, clients={"zernio": Zernio()}, settings=SimpleNamespace())
    got = {r["id"]: (r["state"], r["note"]) for r in store.tables["semasa_post_redraws"]}
    assert out == {"done": 1, "refused": 3}
    assert got["r1"][0] == "done" and "approval" in got["r1"][1]
    assert got["r2"][0] == "refused" and "LinkedIn" in got["r2"][1]
    assert got["r3"] == ("refused", "the post no longer exists")
    assert got["r4"][0] == "refused" and "nothing to redraw" in got["r4"][1], "due within two hours: left alone"
    assert store.tables["semasa_posts"][0]["status"] == "approved", "the gate is untouched"



def test_a_rejected_post_is_redrawn_only_when_named_and_stays_rejected(monkeypatch):
    # Wan, 6 Dec 2026: "render all rejected draft": a rejected post is redrawn so he can judge it again, never approved by it
    posts = [_post("rej", status="rejected", media=("mc",), published={}), _post("rej-past", status="rejected", date="2026-11-01",
                                                                                 media=("mc",), published={})]
    store = _store(posts, [_slides("mc", cover=True, cover_v=CURRENT)])
    assert rerender.candidates(store, NOW) == [], "the batch never takes a rejected post"
    named = rerender.candidates(store, NOW, only={"rej", "rej-past"}, force=True)
    assert [c["post"]["id"] for c in named] == ["rej-past", "rej"], "named: redrawn, a past date included (nothing is due)"
    z = Zernio()
    monkeypatch.setattr(rerender, "redraw_carousel", lambda st, m, s: "done")
    out = rerender.run(store, NOW, only={"rej"}, clients={"zernio": z}, settings=object(), force=True)
    assert out["done"] == 1 and z.deleted == []
    assert [p["status"] for p in store.tables["semasa_posts"]] == ["rejected", "rejected"], "never approved by a redraw"


# --- rerender --canva: Wan, 17 Dec 2026, "render semua draft guna canva design" ---------------------------------------------


def _canva_store(*media, status="draft"):
    return _store([_post("pd", status=status, published={}, media=tuple(m["id"] for m in media))], list(media))


def test_canva_redraw_takes_every_draft_carousel_and_single_card_but_not_a_comic_or_threads_set():
    store = FakeStore(
        semasa_posts=[_post("pd", status="draft", published={}, media=("m1", "m2", "m3", "m4")),
                      _post("pa", status="approved", published={}, media=("m5",))],
        media_generations=[_slides("m1", look="journal"), _slides("m2", design="card", look="teal"),
                           _slides("m3", look="threads"), _slides("m4", look="comic"), _slides("m5", look="teal")])
    got = {c["media"]["id"] for c in rerender.canva_candidates(store)}
    assert got == {"m1", "m2"}                                       # an approved post is redrawn only when named
    assert {c["media"]["id"] for c in rerender.canva_candidates(store, {"pa"}, NOW)} == {"m5"}


def test_canva_redraw_keeps_canva_pages_and_turns_a_non_house_look_teal(monkeypatch):
    from semasa import canva_render
    store = _canva_store(_slides("m1", look="journal"))
    monkeypatch.setattr(canva_render, "ready", lambda st: True)
    seen = {}

    def fake_slides(st, row, settings, llm):
        seen.update(look=row["meta"]["look"], only=row["meta"].get("canva_only"), llm=llm)
        st.table(db.MEDIA).update({"status": "done", "meta": {**row["meta"], "canva": {"pages": ["cover", "end"]},
                                                              "slide_urls": [BASE + "new.jpg"]}}).eq("id", row["id"]).execute()
        return True
    monkeypatch.setattr(media_generator, "process_slides", fake_slides)
    res = rerender.run_canva(store, settings=object(), llm="LLM")
    assert res["done"] == 1 and seen == {"look": "teal", "only": True, "llm": "LLM"}
    m = store.tables["media_generations"][0]
    assert m["meta"]["look"] == "teal" and m["meta"]["slide_urls"] == [BASE + "new.jpg"] and "canva_only" not in m["meta"]
    assert store.tables["semasa_posts"][0]["status"] == "draft"


def test_canva_redraw_that_canva_cannot_draw_keeps_the_old_artwork_and_look(monkeypatch):
    from semasa import canva_render, slides
    store = _canva_store(_slides("m1", look="journal"))
    monkeypatch.setattr(canva_render, "ready", lambda st: True)

    def no_canva(st, row, settings, llm):
        raise slides.SlideError("Canva could not draw it: Skip: 5 numbered pages")
    monkeypatch.setattr(media_generator, "process_slides", no_canva)
    res = rerender.run_canva(store, settings=object(), llm=None)
    m = store.tables["media_generations"][0]
    assert res["failed"] == 1 and "5 numbered pages" in res["lines"][0]
    assert m["status"] == "done" and m["meta"]["look"] == "journal" and m["meta"]["slide_urls"][0] == BASE + "old1.jpg"
    assert "canva_only" not in m["meta"]


def test_canva_redraw_touches_nothing_while_canva_is_not_ready(monkeypatch):
    from semasa import canva_render
    store = _canva_store(_slides("m1", look="teal"))
    monkeypatch.setattr(canva_render, "ready", lambda st: False)
    monkeypatch.setattr(media_generator, "process_slides", lambda *a: pytest.fail("drew without Canva"))
    res = rerender.run_canva(store, settings=object(), llm=None)
    assert res["done"] == 0 and "not ready" in res["lines"][0]


def test_canva_redraw_skips_a_set_canva_already_drew_unless_named():
    store = _canva_store(_slides("m1", look="teal", canva={"pages": ["cover", "end"]}), _slides("m2", look="journal"))
    assert [c["media"]["id"] for c in rerender.canva_candidates(store)] == ["m2"]
    assert {c["media"]["id"] for c in rerender.canva_candidates(store, {"pd"})} == {"m1", "m2"}


def test_canva_redraw_reports_why_canva_could_not_draw_it(monkeypatch):
    from semasa import canva_render
    store = _canva_store(_slides("m1", look="journal"))
    monkeypatch.setattr(canva_render, "ready", lambda st: True)

    def refused(st, row, settings, llm):          # process_slides keeps its error on the row, not in meta
        st.table(db.MEDIA).update({"status": "error", "error": "SlideError: Canva could not draw it: Skip: 7 numbered pages"}) \
            .eq("id", row["id"]).execute()
        return False
    monkeypatch.setattr(media_generator, "process_slides", refused)
    res = rerender.run_canva(store, settings=object(), llm=None)
    assert "7 numbered pages" in res["lines"][0] and store.tables["media_generations"][0]["error"] is None


# ---- a scheduled poster in the house design (Wan, 23 Dec 2026)

def _poster_world(monkeypatch, outcome="house"):
    from semasa import media_generator
    media = {"id": "mp", "post_id": "pp", "mode": "slides", "status": "done", "generated_media_url": "old.jpg",
             "meta": {"design": "poster", "look": "hand", "slide_urls": ["old.jpg"],
                      "slides": [{"title": "Lama", "points": ["a"]}],
                      "next_poster": {"slides": [{"title": "Baru", "points": ["a | b"], "layout": "list"}], "look": "green"}}}
    post = {"id": "pp", "stream": "regulab", "status": "scheduled", "date": "2026-12-25", "slot": "08:00", "media_ids": ["mp"],
            "published": {"threads": {"id": "z1", "route": "zernio", "status": "scheduled", "account": "a"}}, "errors": {}}
    store = FakeStore(**{db.POSTS: [post], db.MEDIA: [media]})
    seen = {}

    def draw(st, row, settings, llm):
        seen["meta"] = row["meta"]
        done = {**row["meta"], "slide_urls": ["new.jpg"], **({"house_poster": True} if outcome == "house" else {})}
        now = {"status": "done", "meta": done, "generated_media_url": "new.jpg"}
        st.table(db.MEDIA).update(now).eq("id", row["id"]).execute()

    monkeypatch.setattr(media_generator, "process_slides", draw)

    class Z:
        gone = []

        def delete(self, pid, account):
            self.gone.append(pid)
    z = Z()
    z.gone = []
    return store, seen, z


def _go(store, z, now="2026-12-23T04:00:00+00:00"):
    return rerender.run(store, datetime.fromisoformat(now), only={"pp"}, clients={"zernio": z}, settings=object(), posters=True)


def test_a_scheduled_poster_is_replaced_and_queued_again_with_its_approval(monkeypatch):
    store, seen, z = _poster_world(monkeypatch)
    assert _go(store, z)["done"] == 1 and z.gone == ["z1"]
    post, media = store.tables[db.POSTS][0], store.tables[db.MEDIA][0]
    assert post["status"] == "approved" and post["published"] == {} and (post["date"], post["slot"]) == ("2026-12-25", "08:00")
    assert seen["meta"]["slides"][0]["title"] == "Baru" and seen["meta"]["look"] == "green"
    assert media["generated_media_url"] == "new.jpg" and "next_poster" not in media["meta"]


def test_a_poster_the_house_design_cannot_draw_keeps_its_old_artwork(monkeypatch):
    store, _seen, z = _poster_world(monkeypatch, outcome="canva")
    assert _go(store, z)["failed"] == 1
    media = store.tables[db.MEDIA][0]
    assert media["generated_media_url"] == "old.jpg" and media["status"] == "done"
    assert media["meta"]["slides"][0]["title"] == "Lama"


def test_a_poster_about_to_go_out_is_not_touched(monkeypatch):
    store, _seen, z = _poster_world(monkeypatch)
    assert _go(store, z, "2026-12-24T23:59:00+00:00")["candidates"] == 0 and z.gone == []


# ---- the terms of posts already written (Wan, 23 Dec 2026: "ujian tampal > patch test")

def _terms_world(monkeypatch, status="scheduled", drawn=True, words="Kajian ujian tampal"):
    from semasa import media_generator
    media = {"id": "mp", "post_id": "pp", "mode": "slides", "status": "done", "generated_media_url": "old.jpg",
             "meta": {"design": "poster", "house_poster": True, "look": "green", "slide_urls": ["old.jpg"],
                      "slides": [{"title": words, "points": ["Wanita | 49%"], "layout": "list"}]}}
    post = {"id": "pp", "stream": "regulab", "lang": "bm", "status": status, "date": "2027-01-02", "slot": "13:00", "hook": words,
            "text": {"bm": {"instagram": f"{words}.\n\nSumber: Patch Test"}}, "slides": [], "media_ids": ["mp"], "errors": {},
            "published": {}}
    if status == "scheduled":
        post["published"] = {"threads": {"id": "z1", "route": "zernio", "status": "scheduled", "account": "a"}}
    store = FakeStore(**{db.POSTS: [post], db.MEDIA: [media]})

    def draw(st, row, settings, llm):
        if not drawn:
            raise RuntimeError("no browser")
        meta = {**row["meta"], "slide_urls": ["new.jpg"]}
        now = {"status": "done", "meta": meta, "generated_media_url": "new.jpg"}
        st.table(db.MEDIA).update(now).eq("id", row["id"]).execute()
    monkeypatch.setattr(media_generator, "process_slides", draw)

    class Z:
        def __init__(self):
            self.gone = []

        def delete(self, pid, account):
            self.gone.append(pid)
    return store, Z()


def _terms(store, z, **kw):
    now = datetime.fromisoformat("2026-12-23T08:00:00+00:00")
    return rerender.run_terms(store, now, clients={"zernio": z}, settings=object(), llm=object(), **kw)


def test_a_scheduled_post_gets_its_terms_in_english_and_keeps_its_approval_and_slot(monkeypatch):
    store, z = _terms_world(monkeypatch)
    assert _terms(store, z, dry=True)["lines"] == ["scheduled 2027-01-02 13:00 pp (ujian tampal) + artwork"] and z.gone == []
    assert _terms(store, z)["done"] == 1 and z.gone == ["z1"]
    post, media = store.tables[db.POSTS][0], store.tables[db.MEDIA][0]
    assert post["hook"] == "Kajian patch test" and post["text"]["bm"]["instagram"].startswith("Kajian patch test.")
    assert (post["status"], post["published"], post["slot"]) == ("approved", {}, "13:00")
    assert media["meta"]["slides"][0]["title"] == "Kajian patch test" and media["generated_media_url"] == "new.jpg"
    assert _terms(store, z)["candidates"] == 0


def test_artwork_that_cannot_be_drawn_keeps_the_old_words_everywhere(monkeypatch):
    store, z = _terms_world(monkeypatch, drawn=False)
    assert _terms(store, z)["failed"] == 1
    post, media = store.tables[db.POSTS][0], store.tables[db.MEDIA][0]
    assert post["hook"] == "Kajian ujian tampal" and media["meta"]["slides"][0]["title"] == "Kajian ujian tampal"
    assert media["generated_media_url"] == "old.jpg" and media["status"] == "done"


def test_drafts_only_leaves_an_approved_post_and_a_clean_post_is_no_candidate(monkeypatch):
    store, z = _terms_world(monkeypatch)
    assert _terms(store, z, drafts=True)["candidates"] == 0
    store, z = _terms_world(monkeypatch, status="draft")
    assert _terms(store, z, drafts=True)["done"] == 1 and store.tables[db.POSTS][0]["status"] == "draft"
    store, z = _terms_world(monkeypatch, words="Kajian patch test")
    assert _terms(store, z)["candidates"] == 0


def test_a_carousel_semasa_drew_is_redrawn_in_its_own_design_with_its_own_pictures(monkeypatch):
    from semasa import illustrated
    store, z = _terms_world(monkeypatch)
    old = [{"title": "Kajian ujian tampal"}, {"title": "Hasil", "points": ["Ujian tampal positif"]}]
    media = store.tables[db.MEDIA][0]
    media["meta"] = {"look": "journal", "slide_urls": ["old.jpg"], "slides": old, "cover_title": "Ujian tampal 21,397",
                     "art": {illustrated.key_of(old[1]): {"url": "kept.jpg"}}}
    monkeypatch.setattr(rerender, "redraw_canva", lambda *a: pytest.fail("Wan approved this design: it must not change"))
    assert _terms(store, z)["done"] == 1
    meta = media["meta"]
    assert meta["look"] == "journal" and meta["cover_title"] == "Patch test 21,397" and "kept_art_only" not in meta
    assert meta["art"] == {illustrated.key_of(meta["slides"][1]): {"url": "kept.jpg"}}
    assert meta["slides"][1]["points"] == ["Patch test positif"]


@pytest.mark.parametrize("status", ["scheduled", "draft"])
def test_an_approved_canva_carousel_keeps_the_wording_it_was_shortened_to(monkeypatch, status):
    store, z = _terms_world(monkeypatch, status=status)
    media, seen = store.tables[db.MEDIA][0], []
    media["meta"] = {"look": "teal", "slide_urls": ["old.jpg"], "slides": [{"title": "Kajian ujian tampal"}],
                     "canva": {"pages": ["cover", "p1"], "shortened": {"p1_body": "Ujian tampal positif."}}}
    monkeypatch.setattr(rerender, "redraw_canva", lambda st, m, s, llm: seen.append(m["meta"].get("canva_keep")) or "done")
    assert _terms(store, z)["done"] == 1
    kept = {"pages": ["cover", "p1"], "shortened": {"p1_body": "Patch test positif."}}
    assert seen == [kept if status == "scheduled" else None]


# ---- every carousel in the Lora templates (Wan, 23 Dec 2026: "Use 05 Lora"): an approved post's queued copy is swapped, safely

def _lora_store(**post):
    return _store([_post("pq", date="2026-12-28", slot="13:00", media=("m1",), **post)],
                  [_slides("m1", look="journal", canva={"pages": ["cover", "p1"],
                                                       "shortened": {"p1_title": "Label perlu tepat"}})])


def _canva_draws(monkeypatch, during=None, ok=True):
    from semasa import canva_render
    monkeypatch.setattr(canva_render, "ready", lambda st: True)
    seen = {}

    def draw(st, row, settings, llm):
        seen.update(prefer=row["meta"].get("canva_prefer"), deleted=list(getattr(seen.get("z"), "deleted", [])))
        if during:
            during(st)
        if not ok:
            raise RuntimeError("Canva is busy")
        meta = {k: v for k, v in row["meta"].items() if k != "canva_prefer"}
        st.table(db.MEDIA).update({"status": "done", "meta": {**meta, "canva": {"pages": ["cover", "p1"]},
                                                              "slide_urls": [BASE + "lora.jpg"]}}).eq("id", row["id"]).execute()
        return True
    monkeypatch.setattr(media_generator, "process_slides", draw)
    return seen


NOW23 = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def _run_lora(store, z, now=NOW23):
    return rerender.run_canva(store, only={"pq"}, settings=object(), llm="LLM", now=now, clients={"zernio": z})


def test_a_scheduled_post_is_drawn_first_and_its_queued_copy_swapped_after(monkeypatch):
    store, z = _lora_store(published={"facebook": _rec("f1"), "threads": _rec("t1")}), Zernio()
    seen = _canva_draws(monkeypatch)
    seen["z"] = z
    assert _run_lora(store, z)["done"] == 1
    assert seen["deleted"] == [], "nothing leaves the queue before the new pictures exist"
    assert seen["prefer"]["shortened"] == {"p1_title": "Label perlu tepat"}, "the wording Wan approved is offered first"
    post, media = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert len(z.deleted) == 2 and post["published"] == {} and post["status"] == "approved"
    assert (post["date"], post["slot"]) == ("2026-12-28", "13:00")
    assert media["status"] == "done" and media["meta"]["slide_urls"] == [BASE + "lora.jpg"]


def test_a_drawing_canva_refuses_never_touches_the_queued_copy(monkeypatch):
    store, z = _lora_store(published={"facebook": _rec("f1")}), Zernio()
    _canva_draws(monkeypatch, ok=False)
    assert _run_lora(store, z)["failed"] == 1
    post, media = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert z.deleted == [] and post["status"] == "scheduled" and post["published"]["facebook"]["id"] == "zf1"
    assert media["status"] == "done" and media["meta"]["look"] == "journal" and "canva_prefer" not in media["meta"]


def test_a_queued_copy_that_cannot_be_taken_out_puts_the_old_artwork_back(monkeypatch):
    store, z = _lora_store(published={"facebook": _rec("b1", route="buffer")}), Zernio()
    _canva_draws(monkeypatch)
    res = _run_lora(store, z)
    post, media = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert res["failed"] == 1 and "could not be taken out" in res["lines"][0]
    assert post["status"] == "scheduled" and post["published"]["facebook"]["id"] == "zb1"
    assert media["status"] == "done" and media["meta"]["slide_urls"][0] == BASE + "old1.jpg"


def test_a_post_sent_or_rejected_while_canva_was_drawing_is_never_queued_again(monkeypatch):
    for state, rec in (("posted", _rec("f1", status="sent")), ("rejected", _rec("f1"))):
        store, z = _lora_store(published={"facebook": _rec("f1")}), Zernio()

        def meanwhile(st, state=state, rec=rec):
            st.table(db.POSTS).update({"status": state, "published": {"facebook": rec}}).eq("id", "pq").execute()
        _canva_draws(monkeypatch, during=meanwhile)
        _run_lora(store, z)
        assert z.deleted == [] and store.tables["semasa_posts"][0]["status"] == state
        assert store.tables["media_generations"][0]["status"] == "done"


def test_a_post_due_within_two_hours_is_not_offered(monkeypatch):
    store, z = _lora_store(published={"facebook": _rec("f1")}), Zernio()
    _canva_draws(monkeypatch)
    res = _run_lora(store, z, now=datetime(2026, 12, 28, 3, 30, tzinfo=UTC))        # 11:30 MYT, slot 13:00
    assert res["candidates"] == 0 and z.deleted == []


def test_an_approved_post_not_queued_yet_only_gets_its_new_pictures(monkeypatch):
    store, z = _lora_store(status="approved", published={}), Zernio()
    _canva_draws(monkeypatch)
    assert _run_lora(store, z)["done"] == 1
    assert z.deleted == [] and store.tables["semasa_posts"][0]["status"] == "approved"


# --- one platform still to come (Wan, 27 Dec 2026: "Redraw and repost") ---
SENT_TWO = {"facebook": _rec("f1", status="sent"), "threads": _rec("t1", status="sent")}


def test_a_named_post_one_platform_never_got_is_redrawn_and_the_sent_records_stay(monkeypatch):
    store, z = _lora_store(status="approved", published=dict(SENT_TWO)), Zernio()
    _canva_draws(monkeypatch)
    assert _run_lora(store, z)["done"] == 1
    post = store.tables["semasa_posts"][0]
    assert z.deleted == [] and post["published"] == SENT_TWO, "a cleared record would post it there a second time"
    assert post["status"] == "approved" and store.tables["media_generations"][0]["status"] == "done"


def test_the_redraw_button_keeps_the_sent_records_too(monkeypatch):
    store, z = _req_store([_post("p1", status="approved", published=dict(SENT_TWO))], [_slides("m1", cover=True)],
                          [{"id": "r1", "post_id": "p1", "state": "pending"}]), Zernio()
    monkeypatch.setattr(rerender, "redraw_carousel",
                        lambda st, m, s: st.table(db.MEDIA).update({"status": "done"}).eq("id", m["id"]).execute() and "done")
    assert rerender.run_requests(store, NOW, clients={"zernio": z}, settings=object()) == {"done": 1, "refused": 0}
    assert z.deleted == [] and store.tables["semasa_posts"][0]["published"] == SENT_TWO


def test_a_part_sent_post_is_never_swept_up_unnamed_nor_one_still_queued_or_all_out():
    media = [_slides("m1")]
    part = _post("p", status="approved", published=dict(SENT_TWO))
    assert rerender.candidates(_store([part], media), NOW) == []
    assert len(rerender.candidates(_store([part], media), NOW, only={"p"})) == 1
    for post in (_post("p", status="approved", published={**SENT_TWO, "instagram": _rec("i1")}),
                 _post("p", status="approved", published={**SENT_TWO, "instagram": _rec("i1", status="error")}),
                 _post("p", status="scheduled", published=dict(SENT_TWO))):
        assert rerender.candidates(_store([post], media), NOW, only={"p"}) == []
        assert rerender.canva_candidates(_store([post], media), {"p"}, NOW) == []
