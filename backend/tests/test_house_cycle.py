"""The house cycle (Wan, 16 Dec 2026): 9 teal, 3 Kak Lin, 9 green, 3 Kak Lin, 9 black, 3 Kak Lin, then again; Kak Lin only
after the nine of its block; the video slots are no part of it."""

import io
from datetime import UTC, datetime

from fakestore import FakeStore
from PIL import Image

from semasa import autofill, carousel, comic, house_cycle

NOW = datetime(2026, 12, 16, 2, 0, tzinfo=UTC)          # Wed 16 Dec, 10:00 MYT
ALL_DAYS = {str(d): ["kosmetik"] for d in range(7)}


def _order(n):
    houses = []
    for _ in range(n):
        houses.append(house_cycle.walk(houses).house)
    return houses


def test_the_round_is_nine_three_nine_three_nine_three_and_repeats():
    got = _order(72)
    one = ["teal"] * 9 + ["kaklin"] * 3 + ["green"] * 9 + ["kaklin"] * 3 + ["black"] * 9 + ["kaklin"] * 3
    assert house_cycle.ROUND == 36 and got == one + one


def test_kak_lin_wears_the_colour_of_the_block_it_follows():
    frames = []
    houses = []
    for _ in range(36):
        t = house_cycle.walk(houses)
        if t.kaklin:
            frames.append(t.frame)
        houses.append(t.house)
    assert frames == ["teal"] * 3 + ["green"] * 3 + ["black"] * 3


def test_a_stray_entry_does_not_move_the_round():
    # a Kak Lin made by hand in the middle of the teal block is not one of the block's nine
    houses = ["teal"] * 4 + ["kaklin"] + ["teal"] * 4
    assert house_cycle.walk(houses).house == "teal" and house_cycle.walk(houses).place == 9
    assert house_cycle.walk([*houses, "teal"]).house == "kaklin"


def test_the_ledger_counts_only_live_posts_in_slot_order():
    ideas = [{"id": f"i{n}", "stream": "regulab", "status": "done", "created_at": f"2026-12-{n:02d}",
              "brief": {"house": "teal", "position": {"date": f"2026-12-{n:02d}", "slot": "13:00"}}} for n in range(1, 10)]
    posts = [{"id": f"p{n}", "idea_id": f"i{n}", "stream": "regulab", "status": "posted", "date": f"2026-12-{n:02d}",
              "slot": "13:00"} for n in range(1, 10)]
    posts[3]["status"] = "rejected"                          # a rejected teal post gives its place back
    store = FakeStore(semasa_ideas=ideas, semasa_posts=posts)
    led = house_cycle.Ledger.read(store)
    assert len(led.entries) == 8
    assert led.next_for("2026-12-20", "08:00").house == "teal", "eight live teal posts: the block is not done"
    led.add("2026-12-20", "08:00", "teal")
    assert led.next_for("2026-12-20", "10:30").house == "kaklin", "after the ninth teal: Kak Lin"
    # a position BEFORE the ninth teal post is answered from what is before it, so it is still teal
    assert led.next_for("2026-12-04", "08:00").house == "teal"


def test_shape_keeps_a_comic_carousel_and_makes_kak_lin_a_comic():
    teal, kak = house_cycle.walk([]), house_cycle.walk(["teal"] * 9)
    assert house_cycle.shape(teal, "comic_carousel") == "comic_carousel"
    assert house_cycle.shape(teal, "comic") == "carousel" and house_cycle.shape(teal, "") == "carousel"
    assert house_cycle.shape(kak, "carousel") == "comic"
    assert house_cycle.brief_for(teal) == {"house": "teal", "house_place": 1, "look": "teal"}
    assert house_cycle.brief_for(kak)["comic"] == {"series": "kak-lin-tanya", "frame": "teal"}


def _w(i):
    return {"id": f"w{i}", "section": "regulatory", "source": "NPRA", "title": f"Notis {i}", "url": f"https://npra.gov.my/{i}",
            "summary": "s", "domain": "kosmetik", "relevant": True, "dismissed": False, "created_at": "2026-12-15T00:00:00+00:00"}


def _settings(on=True, formats=None):
    brand = {"regulab": {"slots": ["08:00", "10:30", "13:00", "16:00"], "schedule": ALL_DAYS,
                         "slot_formats": formats or {"10:30": "comic", "16:00": "comic_carousel"}}}
    return {"brand": brand, "autofill": {"enabled": True, "days_ahead": 4, "per_run": 30, "streams": ["regulab"],
                                         "films": False},
            **({"house_cycle": {"enabled": True}} if on else {})}


def test_autofill_writes_the_round_in_slot_order():
    store = FakeStore(semasa_watch=[_w(i) for i in range(40)], semasa_ideas=[], semasa_posts=[], semasa_log=[])
    for _ in range(4):                               # five ideas a run at most (MAX_PER_RUN): four runs fill the 16 positions
        autofill.run(store, _settings(), NOW)
    ideas = sorted(store.tables["semasa_ideas"], key=lambda i: (i["brief"]["position"]["date"], i["brief"]["position"]["slot"]))
    assert [i["brief"]["house"] for i in ideas] == ["teal"] * 9 + ["kaklin"] * 3 + ["green"] * 4
    teal = ideas[0]["brief"]
    assert teal["look"] == "teal" and teal["format"] == "carousel"
    cc = next(i["brief"] for i in ideas if i["brief"]["position"]["slot"] == "16:00" and i["brief"]["house"] == "teal")
    assert cc.get("comic_first") is True, "a comic carousel slot keeps its comic page inside the house-style carousel"
    kak = ideas[9]["brief"]
    assert kak["format"] == "comic" and kak["comic"] == {"series": "kak-lin-tanya", "frame": "teal"} and "look" not in kak


def test_a_second_run_carries_on_where_the_first_stopped():
    store = FakeStore(semasa_watch=[_w(i) for i in range(40)], semasa_ideas=[], semasa_posts=[], semasa_log=[])
    s = _settings()
    s["autofill"]["days_ahead"] = 2
    for _ in range(2):
        autofill.run(store, s, NOW)                  # 8 positions: eight teal
    s["autofill"]["days_ahead"] = 4
    for _ in range(2):
        autofill.run(store, s, NOW)                  # 8 more: the ninth teal, three Kak Lin, four green
    houses = [i["brief"]["house"] for i in sorted(store.tables["semasa_ideas"],
                                                  key=lambda i: (i["brief"]["position"]["date"], i["brief"]["position"]["slot"]))]
    assert houses == ["teal"] * 9 + ["kaklin"] * 3 + ["green"] * 4


def test_off_unless_switched_on_and_a_video_slot_is_no_part_of_it():
    store = FakeStore(semasa_watch=[_w(i) for i in range(10)], semasa_ideas=[], semasa_posts=[], semasa_log=[])
    autofill.run(store, _settings(on=False), NOW)
    assert all("house" not in i["brief"] for i in store.tables["semasa_ideas"])
    store = FakeStore(semasa_watch=[_w(i) for i in range(10)], semasa_ideas=[], semasa_posts=[], semasa_log=[])
    autofill.run(store, _settings(formats={"08:00": "video"}), NOW)
    assert all(i["brief"]["position"]["slot"] != "08:00" for i in store.tables["semasa_ideas"])


def _px(data, xy):
    return Image.open(io.BytesIO(data)).convert("RGB").getpixel(xy)


def test_the_cover_and_logo_card_take_the_colour_of_their_house_style():
    for theme, (veil, _deep) in carousel.THEMES.items():
        cover = carousel.cover_jpeg("Notifikasi *bukan* kelulusan", size=(1080, 1350), theme=theme)
        r, g, b = _px(cover, (20, 20))
        assert abs(r - veil[0]) < 14 and abs(g - veil[1]) < 14 and abs(b - veil[2]) < 14, (theme, (r, g, b))
        card = carousel.closing_jpeg(5, 6, size=(1080, 1350), theme=theme)
        r, g, b = _px(card, (20, 20))
        assert abs(r - veil[0]) < 14 and abs(g - veil[1]) < 14 and abs(b - veil[2]) < 14, (theme, (r, g, b))
    assert sum(_px(carousel.cover_jpeg("Tajuk", size=(1080, 1350)), (20, 20))) > 700, "no theme: the white cover stays"
    assert carousel.theme_of("green") == "green" and carousel.theme_of("journal") == ""


def test_semasa_draws_the_agreed_kak_lin_frame_when_canva_cannot():
    script = {"title": "Kak Lin Tanya: notifikasi", "source": "NPRA", "lang": "bm"}
    art = Image.new("RGB", (1080, 1080), (240, 240, 240))
    plain = comic.frame(art, script, episode="Siri Kak Lin Tanya · Episod 4", stream="regulab", website="x.com")
    green = comic.frame(art, script, episode="Siri Kak Lin Tanya · Episod 4", stream="regulab", website="x.com",
                        theme="green")
    assert sum(_px(plain, (8, 8))) > 700
    assert all(abs(x - y) < 8 for x, y in zip(_px(green, (8, 8)), (242, 242, 244), strict=True)), "a light page"
    r, g, b = _px(green, (117, 700))
    assert abs(r - 6) < 20 and abs(g - 67) < 20 and abs(b - 41) < 20, "the block's colour is the comic's border"
    r, g, b = _px(green, (540, 1345))
    assert r < 24 and abs(g - 128) < 24 and abs(b - 128) < 24, "the teal footer"
    assert _px(green, (540, 700)) == _px(plain, (540, 700)), "the comic itself is not touched"
