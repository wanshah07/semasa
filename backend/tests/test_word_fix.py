"""Exact wording fixes on posts Wan already approved (Wan, 25 Dec 2026: "Fix the 23 source lines")."""

from test_rerender import NOW, Zernio, _post, _rec, _slides, _store

from semasa import rerender, word_fix


def _fixed(swaps, post=None, meta=None, **fix):
    p = {**_post(date="2026-11-12"), "hook": "Tajuk", "citation": "JAKIM", "slides": [{"title": "A", "lead": "Kata lama."}],
         "text": {"bm": {"threads": "Isi. Sumber: JAKIM", "facebook": "Fb. Sumber: JAKIM"}, "en": {"threads": "Source: JAKIM"}},
         **(post or {})}
    m = _slides(slides=[{"title": "A", "lead": "Kata lama."}], citation="JAKIM", **(meta or {}))
    m["meta"]["next_words"] = {"swaps": swaps, "citation": "FAQ ws.regulab", **fix}
    return _store([p], [m])


SWAP = [["bm.threads", "Sumber: JAKIM", "Sumber: kami"]]


def _run(store, z=None, **kw):
    return word_fix.run(store, {"p1"}, clients={"zernio": z or Zernio()}, now=NOW, **kw)


def test_the_queued_copy_goes_before_the_new_words_and_the_approval_and_slot_stay():
    store, seen = _fixed(SWAP), {}

    class Z(Zernio):
        def delete(self, post_id, account_id=""):
            seen.setdefault("text", store.tables["semasa_posts"][0]["text"]["bm"]["threads"])
            return super().delete(post_id, account_id)
    z = Z()
    out = _run(store, z)
    assert (out["done"], out["failed"]) == (1, 0) and z.deleted == [("z1", "a1"), ("z2", "a2")]
    assert seen["text"].endswith("Sumber: JAKIM"), "nothing was rewritten while the old copy was still queued"
    p, m = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert p["status"] == "approved" and p["published"] == {} and (p["date"], p["slot"]) == ("2026-11-12", "13:00")
    assert p["text"]["bm"] == {"threads": "Isi. Sumber: kami", "facebook": "Fb. Sumber: JAKIM"}
    assert p["citation"] == m["meta"]["citation"] == "FAQ ws.regulab"
    assert p["versions"][-1]["citation"] == "JAKIM" and p["versions"][-1]["text"]["bm"]["threads"].endswith("JAKIM")
    assert m["status"] == "done" and "next_words" not in m["meta"] and m["meta"]["slide_paths"] == ["old1.jpg", "old2.jpg"]
    assert "Sumber" not in str(out["lines"]) + str(store.tables["semasa_log"]), "the log is public: no words in it"


def test_words_that_are_not_there_touch_nothing():
    for swaps in ([["bm.threads", "tiada", "x"]], [*SWAP, ["slides", "tiada", "x"]], [["bm.tiktok", "a", "b"]],
                  [["hook", "", "x"]]):
        store, z = _fixed(swaps), Zernio()
        out = _run(store, z)
        assert out["failed"] == 1 and z.deleted == []
        assert store.tables["semasa_posts"][0]["status"] == "scheduled" and store.tables["semasa_posts"][0]["citation"] == "JAKIM"
        assert store.tables["media_generations"][0]["status"] == "done"


def test_a_copy_that_cannot_be_taken_out_keeps_its_old_words():
    store = _fixed(SWAP)
    out = _run(store, Zernio(fail_on="z1"))
    p = store.tables["semasa_posts"][0]
    assert out["failed"] == 1 and p["citation"] == "JAKIM" and p["published"].keys() == {"instagram", "threads"}
    assert store.tables["media_generations"][0]["status"] == "done"


def test_sent_near_and_dry_posts_are_left_alone():
    for post in ({"published": {"threads": _rec(1, "sent")}}, {"date": "2026-11-11", "slot": "10:30"}, {"status": "posted"}):
        store, z = _fixed(SWAP, post), Zernio()
        assert _run(store, z)["failed"] == 1 and z.deleted == []
        assert store.tables["semasa_posts"][0]["citation"] == "JAKIM"
    store, z = _fixed(SWAP), Zernio()
    out = _run(store, z, dry=True)
    assert out["lines"][0].endswith("ready") and z.deleted == [] and store.tables["semasa_posts"][0]["citation"] == "JAKIM"


def test_the_pages_are_drawn_again_with_the_wording_wan_approved(monkeypatch):
    seen = {}

    def canva(store, row, settings, llm):
        seen.update(row["meta"])
        return "done"
    monkeypatch.setattr(rerender, "redraw_canva", canva)
    was = {"pages": ["cover", "p1"], "shortened": {"p1_title": "Pendek"}}
    store = _fixed([["slides", "Kata lama", "Kata baru"]], meta={"canva": was}, draw=True)
    out = _run(store, settings=object(), llm=object())
    assert out["done"] == 1 and seen["slides"][0]["lead"] == "Kata baru." and seen["canva_keep"] == was
    assert store.tables["semasa_posts"][0]["slides"][0]["lead"] == "Kata baru."


def test_a_picture_that_fails_goes_back_and_can_be_tried_again(monkeypatch):
    monkeypatch.setattr(rerender, "redraw_canva", lambda *a: "not Canva: down")
    store = _fixed([*SWAP, ["slides", "Kata lama", "Kata baru"]], meta={"canva": {"pages": ["cover"]}}, draw=True)
    out = _run(store, settings=object(), llm=object())
    p, m = store.tables["semasa_posts"][0], store.tables["media_generations"][0]
    assert out["failed"] == 1 and p["text"]["bm"]["threads"].endswith("kami") and m["status"] == "done"
    assert m["meta"]["slides"][0]["lead"] == "Kata lama." and m["meta"]["slide_paths"] == ["old1.jpg", "old2.jpg"]
    monkeypatch.setattr(rerender, "redraw_canva", lambda *a: "done")
    assert _run(store, settings=object(), llm=object())["done"] == 1


def test_a_comic_gets_its_new_source_line_from_the_drawing_it_has(monkeypatch):
    def frame(store, row, llm):
        assert row["meta"]["citation"] == "FAQ ws.regulab"
        return {**row["meta"], "slide_urls": ["https://x/new.jpg"], "slide_paths": ["new.jpg"]}, ""
    monkeypatch.setattr(rerender, "reframe_comic", frame)
    store = _fixed(SWAP, meta={"design": "comic"}, draw=True)
    assert _run(store, settings=object(), llm=object())["done"] == 1
    m = store.tables["media_generations"][0]
    assert m["status"] == "done" and m["generated_media_url"] == "https://x/new.jpg" and m["meta"]["slide_paths"] == ["new.jpg"]
