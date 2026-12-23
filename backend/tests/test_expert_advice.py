"""The AI experts' posts read into recommendations (Wan, 23 Dec 2026): few, sourced, never twice, nothing built by a tap."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from test_telegram_bot import CHAT, Bot, store

from semasa import db
from semasa import expert_advice as ea

NOW = datetime(2026, 12, 23, 1, 0, tzinfo=UTC)
LONG = "Setiap agent boleh buat kerja sendiri, tapi dia panggil satu agent lain untuk semak sahaja. Jimat token dan lancar. "


def row(i, cat="ai", text=LONG, off=None, hours=1):
    return {
        "id": f"w{i}",
        "section": "expert",
        "url": f"https://www.threads.com/@a/post/{i}",
        "title": "t",
        "summary": "s",
        "published_at": "2026-12-22T00:00:00Z",
        "created_at": (NOW - timedelta(hours=hours + i / 60)).isoformat(),
        "raw": {"category": cat, "handle": f"h{i}", "original": text * 2, "off_niche": off},
    }


def one(title="Agent penyemak", posts=(1,), **kw):
    return {
        "title": title,
        "what": "Satu model menyemak kerja model lain.",
        "benefit": "Kurang silap.",
        "how": "Tambah langkah semak.",
        "area": "system",
        "effort": "kecil",
        "posts": list(posts),
        **kw,
    }


class LLM:
    def __init__(self, *items):
        self.items, self.asked = list(items), []

    def chat_json(self, system, user, **kw):
        self.asked.append((system, user))
        return {"items": self.items}


def st(n=8, **kw):
    return store(**{ea.WATCH: [row(i, **kw) for i in range(1, n + 1)]})


def test_a_recommendation_carries_the_posts_it_came_from_and_waits_for_wan():
    s, llm = st(), LLM(one(posts=(2, 99)))
    said, new = ea.read(s, llm, NOW)
    assert "8 post(s) read, 1 new" in said and new[0]["status"] == "new"
    assert [x["url"] for x in new[0]["sources"]] == ["https://www.threads.com/@a/post/2"]
    assert ea.load(s)["items"][0]["title"] == "Agent penyemak"


def test_one_without_a_real_post_or_said_before_is_dropped():
    s = st()
    _said, new = ea.read(s, LLM(one("Tiada sumber", posts=(77,)), one("Tak lengkap", benefit=""), one()), NOW)
    assert [x["title"] for x in new] == ["Agent penyemak"]
    llm = LLM(one("agent PENYEMAK!"))
    assert ea.read(s, llm, NOW, force=True)[1] == [] or len(ea.load(s)["items"]) == 1


def test_read_once_a_day_and_only_when_there_is_enough():
    s = st()
    ea.read(s, LLM(one()), NOW)
    llm = LLM(one("Lain"))
    assert "already" in ea.read(s, llm, NOW + timedelta(hours=12))[0] and not llm.asked
    assert "left for the next" in ea.read(st(3), llm, NOW)[0] and not llm.asked


def test_promotions_and_other_categories_are_not_read():
    rows = [
        row(1, cat="halal"),
        row(2, text="Kelas praktikal hujung bulan learncode.my daftar sekarang juga ya semua. " * 2, off="true"),
        row(3),
    ]
    assert [p["handle"] for p in ea.posts_since(store(**{ea.WATCH: rows}), NOW - timedelta(days=1))] == ["h3"]


def test_a_reader_that_does_not_answer_leaves_the_posts_for_next_time():
    class Quiet:
        def chat_json(self, *a, **k):
            return None

    s = st()
    ea.read(s, Quiet(), NOW)
    assert ea.load(s)["items"] == [] and "read_to" not in ea.load(s)


def test_the_tap_marks_it_and_builds_nothing():
    s, bot = st(), Bot()
    _said, new = ea.read(s, LLM(one(), one("Idea kedua", posts=(3,))), NOW)
    text, buttons = ea.telegram_card(s, True, new)
    assert "Agent penyemak" in text and buttons[0][0]["callback_data"] == f"ex:want:{new[0]['id']}"
    assert all(len(b["callback_data"]) <= 64 for r in buttons for b in r) and len(text) <= 3900
    assert ea.answer(s, bot, CHAT, 5, f"want:{new[0]['id']}", NOW) == "advice want"
    assert [x["status"] for x in ea.load(s)["items"]] == ["want", "new"]
    assert not s.tables[db.IDEAS] and not s.tables[db.POSTS]
    assert "Belum dibina" in bot.sent()[-1]["text"]
    assert ea.answer(s, bot, CHAT, 5, "want:gone", NOW) == "advice gone"
    assert ea.answer(s, bot, CHAT, 5, f"approve:{new[1]['id']}", NOW) == "advice gone"


def test_what_wan_wants_is_never_dropped_for_room():
    old = [{"id": f"o{i}", "title": str(i), "status": "want" if i == 39 else "later"} for i in range(40)]
    got = ea.merge(old, [{"id": "n1", "title": "n", "status": "new"}, {"id": "n2", "title": "m", "status": "new"}])
    assert len(got) == ea.KEEP and {"n1", "n2", "o39"} <= {x["id"] for x in got}
