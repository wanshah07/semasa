"""Semasa on Telegram (Wan, 7 Nov 2026): only the linked account is obeyed, approve goes through the database gate with the
version Wan was shown, a link becomes an idea on his tap, questions are answered, new drafts are pushed once."""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fakestore import FakeStore  # noqa: E402

from semasa import db, health  # noqa: E402
from semasa import telegram_bot as tb

NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
WAN, STRANGER, CHAT = 111, 999, 111
LINK = {"id": 1, "telegram_user_id": WAN, "chat_id": CHAT, "username": "wan", "user_id": "u-wan",
        "linked_at": "2026-11-07T00:00:00+00:00"}
GOOD = {"bm": {"facebook": "Notifikasi kosmetik bukan kelulusan produk. Semak status di portal NPRA sebelum jual.",
               "instagram": "Notifikasi kosmetik bukan kelulusan produk.", "threads": "Notifikasi bukan kelulusan."}}


class Bot:
    token = "123:ABC"

    def __init__(self, webhook=""):
        self.calls, self.n, self.webhook = [], 100, webhook

    def call(self, method, **p):
        self.calls.append((method, p))
        if method == "getMe":
            return {"username": "semasa_bot"}
        if method == "getWebhookInfo":
            return {"url": self.webhook, "pending_update_count": 0}
        if method == "setWebhook":
            self.webhook = p["url"]
        if method in ("sendMessage", "sendPhoto"):
            self.n += 1
            return {"message_id": self.n}
        return True

    send, photo, video, drop_buttons, edit = tb.Bot.send, tb.Bot.photo, tb.Bot.video, tb.Bot.drop_buttons, tb.Bot.edit

    def sent(self):
        return [p for m, p in self.calls if m == "sendMessage"]


class Store(FakeStore):
    """FakeStore plus the one RPC: semasa_telegram_decide's rules (supabase/069) on the fake tables."""

    def __init__(self, **tables):
        super().__init__(**tables)
        self.rpcs = []

    def rpc(self, name, args):
        self.rpcs.append((name, args))
        store = self

        class R:
            def execute(self):
                from types import SimpleNamespace
                post = next((p for p in store.tables[db.POSTS] if p["id"] == args["p_post"]), None)
                if args["p_telegram_user_id"] != WAN:
                    return SimpleNamespace(data="not_linked")
                if post is None:
                    return SimpleNamespace(data="gone")
                if post["status"] != "draft":
                    return SimpleNamespace(data="status:" + post["status"])
                if args["p_version"] != post["updated_at"]:
                    return SimpleNamespace(data="changed")
                if args["p_action"] == "approve" and args.get("p_hard_flags"):
                    raise RuntimeError("violates check constraint semasa_posts_approve_clean")
                post["status"] = "approved" if args["p_action"] == "approve" else "rejected"
                post["approved_by"] = LINK["user_id"] if args["p_action"] == "approve" else None
                return SimpleNamespace(data="ok")
        return R()


PIC = {"id": "m0", "status": "done", "type": "image", "generated_media_url": "https://cdn.example/p1.jpg", "meta": {}}


def post(id_="p1", **kw):
    base = {"id": id_, "stream": "regulab", "status": "draft", "date": "2026-11-09", "slot": "08:00", "lang": "bm",
            "domain": "kosmetik", "hook": "Notifikasi bukan kelulusan", "text": GOOD, "citation": "NPRA Garis Panduan",
            "media_ids": ["m0"], "updated_at": "2026-11-07T10:00:00.123456+00:00", "created_at": "2026-11-07T09:00:00+00:00"}
    return {**base, **kw}


def store(**extra):
    base = {"semasa_telegram_link": [LINK], tb.INBOX: [], tb.SENT: [], db.POSTS: [], db.IDEAS: [], db.MEDIA: [PIC],
            db.SETTINGS: [], db.BILLING_DOCS: []}
    base.update(extra)
    return Store(**base)


def msg(id_, text, frm=WAN):
    return {"id": id_, "kind": "private", "status": "new", "from_id": frm, "chat_id": CHAT,
            "payload": {"update_id": id_, "message": {"message_id": 500 + id_, "chat": {"id": CHAT, "type": "private"},
                                                      "from": {"id": frm}, "text": text}}}


def tap(id_, data, frm=WAN, message_id=700):
    return {"id": id_, "kind": "callback", "status": "new", "from_id": frm, "chat_id": CHAT,
            "payload": {"update_id": id_, "callback_query": {"id": f"cq{id_}", "from": {"id": frm}, "data": data,
                                                             "message": {"message_id": message_id, "chat": {"id": CHAT}}}}}


def inbox(st):
    return {r["id"]: r for r in st.tables[tb.INBOX]}


def test_the_webhook_secret_is_the_one_functions_yml_computes_with_openssl():
    # printf %s "semasa-telegram-webhook" | openssl dgst -sha256 -hmac "123:ABC" -r
    assert tb.webhook_secret("123:ABC") == "02d79f9c1aadfd875893f77b0516ce432f90079137590c406a346f8e504ad4bf"


def test_hermes_transport_never_reclaims_webhook_or_command_menu(monkeypatch):
    monkeypatch.setenv("SEMASA_TELEGRAM_TRANSPORT", "hermes")
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    st, bot = store(), Bot()
    state = tb.ensure_webhook(st, bot, NOW)
    assert not any(m in ("setWebhook", "deleteWebhook", "setMyCommands") for m, _ in bot.calls)
    assert state["transport"] == "hermes"
    assert state["username"] == "semasa_bot"
    saved = next(r for r in st.tables[db.SETTINGS] if r["key"] == "telegram_bot")["value"]
    assert saved["transport"] == "hermes"


def test_the_webhook_is_pointed_at_semasa_once_and_the_commands_are_named(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    st, bot = store(), Bot()
    tb.run(st, bot=bot, now=NOW, push=False)
    sets = [p for m, p in bot.calls if m == "setWebhook"]
    assert sets == [{"url": "https://x.supabase.co/functions/v1/semasa-telegram", "secret_token": tb.webhook_secret("123:ABC"),
                     "allowed_updates": ["message", "callback_query"], "max_connections": 10}]
    assert any(m == "setMyCommands" for m, _ in bot.calls)
    state = next(r for r in st.tables[db.SETTINGS] if r["key"] == "telegram_bot")["value"]
    assert state["username"] == "semasa_bot" and state["webhook"].endswith("/semasa-telegram")
    tb.run(st, bot=bot, now=NOW, push=False)
    assert len([1 for m, _ in bot.calls if m == "setWebhook"]) == 1, "already pointed: not set again"


def test_only_the_linked_account_is_obeyed():
    st = store(**{tb.INBOX: [msg(1, "/status", frm=STRANGER)]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert bot.sent() == [] and inbox(st)[1]["status"] == "skipped"


def test_draft_carousel_sends_every_page_to_telegram():
    st = store(**{db.POSTS: [post("p1", media_ids=["m0", "m1"])],
                  db.MEDIA: [PIC, {"id": "m1", "status": "done", "type": "image",
                                 "generated_media_url": "https://cdn.example/p2.jpg", "meta": {}}],
                  tb.INBOX: [msg(1, "/draf")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    photos = [payload for method, payload in bot.calls if method == "sendPhoto"]
    assert [p["photo"] for p in photos] == ["https://cdn.example/p1.jpg", "https://cdn.example/p2.jpg"]
    assert [p["caption"] for p in photos] == ["🖼 Carousel · page 1/2", "🖼 Carousel · page 2/2"]


def test_drafts_come_with_buttons_and_the_version_shown_is_kept():
    st = store(**{db.POSTS: [post("p1"), post("p2", text={"bm": {"facebook": "Dijamin lulus NPRA dalam 3 hari!"}})],
                  tb.INBOX: [msg(1, "/draf")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    m1, m2 = bot.sent()
    assert "Notifikasi kosmetik bukan kelulusan" in m1["text"] and "ws.regulab · 2026-11-09 08:00 · kosmetik" in m1["text"]
    assert [b["callback_data"] for b in m1["reply_markup"]["inline_keyboard"][0]] == ["c:pe:p1", "c:pc:p1"]
    photo = {"chat_id": CHAT, "photo": "https://cdn.example/p1.jpg", "caption": "📝 ws.regulab · 2026-11-09 08:00 · kosmetik"}
    assert ("sendPhoto", photo) in bot.calls, "the picture first"
    assert "Approval blocked" in m2["text"], "a post the publisher would block cannot be approved here either"
    assert [b["callback_data"] for b in m2["reply_markup"]["inline_keyboard"][0]] == ["c:pe:p2", "c:pc:p2"]
    sent = {r["post_id"]: r for r in st.tables[tb.SENT]}
    assert sent["p1"]["version"] == "2026-11-07T10:00:00.123456+00:00"


def test_a_linkedin_draft_has_no_motion_button_and_a_ws_regulab_one_has_it():
    # tally with the page (Wan, 23 Nov 2026): LinkedIn never gets a film, so Telegram does not offer one either
    st = store(**{db.POSTS: [post("p1"), post("p2", stream="linkedin")], tb.INBOX: [msg(1, "/draf")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    by_post = {}
    for m in bot.sent():
        buttons = [b["callback_data"] for row in m["reply_markup"]["inline_keyboard"] for b in row if "callback_data" in b]
        by_post["p2" if "c:pe:p2" in buttons else "p1"] = buttons
    assert "c:pm:p1" in by_post["p1"] and "c:sc:p1" in by_post["p1"] and "c:pc:p1" in by_post["p1"]
    assert "c:pm:p2" not in by_post["p2"] and "c:sc:p2" in by_post["p2"] and "c:pc:p2" in by_post["p2"], by_post["p2"]


def test_approve_goes_through_the_gate_with_the_version_shown():
    st = store(**{db.POSTS: [post("p1")], tb.SENT: [{"post_id": "p1", "version": "2026-11-07T10:00:00.123456+00:00",
                                                     "chat_id": CHAT, "message_id": 700}],
                  tb.INBOX: [tap(1, "ok:p1")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    name, args = st.rpcs[0]
    assert name == "semasa_telegram_decide" and args["p_hard_flags"] == 0 and isinstance(args["p_flags"], list)
    assert {k: args[k] for k in ("p_post", "p_version", "p_action", "p_telegram_user_id")} == \
        {"p_post": "p1", "p_version": "2026-11-07T10:00:00.123456+00:00", "p_action": "approve", "p_telegram_user_id": WAN}
    assert st.tables[db.POSTS][0]["status"] == "approved"
    assert any(m == "editMessageReplyMarkup" for m, _ in bot.calls), "the buttons go once it is decided"
    assert "Diluluskan" in bot.sent()[-1]["text"] and inbox(st)[1]["note"] == "approved"


def test_a_draft_edited_since_it_was_shown_is_never_approved_blind():
    st = store(**{db.POSTS: [post("p1", updated_at="2026-11-07T11:30:00+00:00")],
                  tb.SENT: [{"post_id": "p1", "version": "2026-11-07T10:00:00.123456+00:00", "chat_id": CHAT}],
                  tb.INBOX: [tap(1, "ok:p1")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert st.tables[db.POSTS][0]["status"] == "draft"
    texts = [m["text"] for m in bot.sent()]
    assert any("telah berubah" in t for t in texts) and any(t.startswith("📝 Draf") for t in texts), "the new version is shown"
    assert st.tables[tb.SENT][0]["version"] == "2026-11-07T11:30:00+00:00"


def test_a_blocked_post_is_refused_before_the_gate_and_reject_needs_no_check():
    bad = post("p1", text={"bm": {"facebook": "Dijamin lulus NPRA dalam 3 hari!"}})
    st = store(**{db.POSTS: [bad], tb.SENT: [{"post_id": "p1", "version": bad["updated_at"], "chat_id": CHAT}],
                  tb.INBOX: [tap(1, "ok:p1"), tap(2, "no:p1")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert [a["p_action"] for _, a in st.rpcs] == ["reject"]
    assert st.tables[db.POSTS][0]["status"] == "rejected"


def test_a_link_becomes_an_idea_only_on_wans_tap(monkeypatch):
    monkeypatch.setattr(tb, "page_title", lambda url: "NPRA: Amaran label baharu")
    st = store(**{tb.INBOX: [msg(1, "https://www.npra.gov.my/notis/123 fokus pada amaran label")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    offer = bot.sent()[0]
    assert "NPRA: Amaran label baharu" in offer["text"] and st.tables[db.IDEAS] == []
    assert [b["callback_data"] for b in offer["reply_markup"]["inline_keyboard"][0]] == ["idea:r:1", "idea:l:1", "idea:x:1"]
    st.tables[tb.INBOX].append(tap(2, "idea:l:1"))
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    idea = st.tables[db.IDEAS][0]
    assert idea["source_url"] == "https://www.npra.gov.my/notis/123" and idea["stream"] == "linkedin"
    assert idea["note"] == "fokus pada amaran label" and idea["created_by"] == "u-wan" and idea["status"] == "new"
    assert idea["brief"] == {"via": "telegram", "telegram_inbox_id": 1} and idea["source_title"] == "NPRA: Amaran label baharu"


def test_a_failed_idea_can_be_tried_again_from_ralat():
    ideas = [{"id": "i1", "source_title": "Recall krim", "status": "error", "error": "the writer did not answer", "attempts": 1,
              "updated_at": "2026-11-06T10:00:00+00:00"}]
    st = store(**{db.IDEAS: ideas, tb.INBOX: [msg(1, "/ralat")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    m = bot.sent()[0]
    assert "Recall krim" in m["text"] and m["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "retry:i1"
    st.tables[tb.INBOX].append(tap(2, "retry:i1"))
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert st.tables[db.IDEAS][0]["status"] == "new"


def test_a_question_is_answered_with_a_snapshot_and_the_earlier_turns():
    asked = []

    class LLM:
        def chat_text(self, system, user, max_tokens):
            asked.append((system, user))
            return "Ada 1 draf menunggu. Taip /draf."
    st = store(**{db.POSTS: [post("p1")], tb.INBOX: [msg(1, "Berapa draf yang tunggu saya?")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False, llm_factory=lambda s: LLM())
    assert bot.sent()[0]["text"] == "Ada 1 draf menunggu. Taip /draf."
    assert "Draf menunggu: 1" in asked[0][1] and "never Bahasa Indonesia" in asked[0][0]
    st.tables[tb.INBOX].append(msg(2, "Dan esok?"))
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False, llm_factory=lambda s: LLM())
    assert "Wan: Berapa draf yang tunggu saya?" in asked[1][1], "it remembers the conversation"


def test_new_drafts_are_pushed_once_and_a_draft_still_drawing_waits():
    st = store(**{db.POSTS: [post("p1"), post("p2", media_ids=["m1"], created_at="2026-11-07T11:30:00+00:00"),
                             post("old", created_at="2026-11-01T00:00:00+00:00")],
                  db.MEDIA: [PIC, {"id": "m1", "status": "working", "generated_media_url": None}]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False)
    # p2 waits for its picture; the old draft is outside the announce window, but it is READY and was never answered, so the
    # routine reminder (Wan, 23 Nov 2026) sends it
    assert [r["post_id"] for r in st.tables[tb.SENT]] == ["p1", "old"]
    tb.run(st, bot=bot, now=NOW, webhook=False)
    assert len(st.tables[tb.SENT]) == 2


def test_ready_drafts_still_waiting_are_sent_again_for_approval_routinely():
    # Wan, 23 Nov 2026: "all carousel and ready draft send to semasa telegram for approval routinely"
    sent_at = "2026-11-07T00:00:00+00:00"                                  # 12 hours before NOW
    posts = [post("a", date="2026-11-08"), post("b", date="2026-11-09"), post("drawing", date="2026-11-08", media_ids=["m1"]),
             post("fresh", date="2026-11-08"), post("hard", date="2026-11-08", text={"bm": {"instagram": "[SAHKAN: x]"}}),
             post("bare", date="2026-11-08", media_ids=[], stream="regulab")]
    sents = [{"post_id": i, "version": "2026-11-07T10:00:00.123456+00:00", "chat_id": CHAT, "message_id": 5, "sent_at": sent_at}
             for i in ("a", "b", "drawing", "hard", "bare")]
    sents.append({**sents[0], "post_id": "fresh", "sent_at": "2026-11-07T09:00:00+00:00"})     # reminded 3 hours ago
    st = store(**{db.POSTS: posts, tb.SENT: sents, db.MEDIA: [PIC, {"id": "m1", "status": "working"}]})
    bot = Bot()
    n = tb.remind_pending_drafts(st, bot, LINK, NOW, limit=10)
    got = [m["text"] for m in bot.sent()]
    assert n == 2 and all(t.startswith(tb.REMIND_INTRO) for t in got), got       # a and b only
    assert tb.remind_pending_drafts(st, bot, LINK, NOW, limit=10) == 0, "reminded once inside the window"
    assert all(p["status"] == "draft" for p in st.tables[db.POSTS]), "a reminder writes no status: the tap is the gate"
    # the limit, the quiet hours and the switch
    st2 = store(**{db.POSTS: posts[:2], tb.SENT: sents[:2]})
    assert tb.remind_pending_drafts(st2, Bot(), LINK, NOW, limit=1) == 1
    night = datetime(2026, 11, 7, 17, 0, tzinfo=UTC)                          # 01:00 Malaysia
    assert tb.remind_pending_drafts(store(**{db.POSTS: posts[:1], tb.SENT: sents[:1]}), Bot(), LINK, night) == 0
    off = store(**{db.POSTS: posts[:1], tb.SENT: sents[:1],
                   db.SETTINGS: [{"key": "telegram_chat", "value": {"remind_hours": 0}}]})
    assert tb.remind_pending_drafts(off, Bot(), LINK, NOW) == 0


def test_the_fix_button_on_a_blocked_draft_sends_the_blockers_to_the_worker():
    # Wan, 23 Nov 2026: "if got blocker, put the fix button so your worker can fix the blocker"
    blocked = post("b1", text={"bm": {"instagram": "Notifikasi [SAHKAN: nombor] bukan kelulusan."}})
    st = store(**{db.POSTS: [blocked, post("ok1")]})
    bot = Bot()
    tb.send_draft(st, bot, CHAT, blocked, NOW)
    tb.send_draft(st, bot, CHAT, post("ok1"), NOW)
    buttons = [[b.get("callback_data", "") for row in m["reply_markup"]["inline_keyboard"] for b in row] for m in bot.sent()]
    assert "c:fx:b1" in buttons[0] and "ok:b1" not in buttons[0], "a blocked draft offers Fix, not Approve"
    assert not any("c:fx:" in c for c in buttons[1]), "a clean draft has no Fix button"
    assert "Nothing blocks" in tb.queue_fix(st, "ok1", NOW)
    assert "blocker(s) to fix" in tb.queue_fix(st, "b1", NOW)
    row = [p for p in st.tables[db.POSTS] if p["id"] == "b1"][0]
    assert row["revise_state"] == "new" and "1) " in row["revise_note"] and row["status"] == "draft"
    assert "already fixing" in tb.queue_fix(st, "b1", NOW), "once, not twice"


def test_a_picture_blocker_is_not_a_fix_for_the_worker_and_a_reminder_is_claimed_once():
    # Codex review on #339: (1) a still-drawing or deleted picture cannot be cleared by a caption rewrite; (2) two runs that both
    # find a reminder due must not both send it
    drawing = post("d1", media_ids=["m1"])
    st = store(**{db.POSTS: [drawing], db.MEDIA: [PIC, {"id": "m1", "status": "working", "generated_media_url": None}]})
    bot = Bot()
    tb.send_draft(st, bot, CHAT, drawing, NOW)
    flat = [b.get("callback_data", "") for row in bot.sent()[0]["reply_markup"]["inline_keyboard"] for b in row]
    assert not any(c.startswith("c:fx:") for c in flat), "no Fix button when only a picture blocks"
    assert "Nothing here that a rewrite can fix" in tb.queue_fix(st, "d1", NOW)
    assert st.tables[db.POSTS][0].get("revise_state") in (None, ""), "nothing queued for the worker"
    sent_at = "2026-11-07T00:00:00+00:00"
    row = {"post_id": "a", "version": "2026-11-07T10:00:00.123456+00:00", "chat_id": CHAT, "message_id": 5, "sent_at": sent_at}
    st2 = store(**{db.POSTS: [post("a", date="2026-11-08")], tb.SENT: [dict(row)]})
    assert tb._claim_remind(st2, post("a"), CHAT, NOW, row) is True
    assert tb._claim_remind(st2, post("a"), CHAT, NOW, row) is False, "the second run read the same old sent_at and loses"


def test_redraw_button_asks_the_worker_once_and_the_command_counts_what_needs_it():
    # Wan, 24 Nov 2026: "how many need to redraw, and add redraw in semasa and telegram button"
    far = post("r1", date="2026-11-12", status="approved")      # NOW is 7 Nov; a due date well ahead
    st = store(**{db.POSTS: [far, post("li", stream="linkedin")], "semasa_post_redraws": [],
                  db.MEDIA: [{**PIC, "id": "m0", "mode": "slides", "meta": {"cover": True, "cover_v": 1}}]})
    bot = Bot()
    tb.send_draft(st, bot, CHAT, post("r1"), NOW)
    tb.send_draft(st, bot, CHAT, post("li", stream="linkedin"), NOW)
    buttons = [[b.get("callback_data", "") for row in m["reply_markup"]["inline_keyboard"] for b in row] for m in bot.sent()]
    assert "c:rd:r1" in buttons[0] and not any(c.startswith("c:rd:") for c in buttons[1]), "ws.regulab only"
    # Codex review on #341: a post whose media is a film or a single-card design, or that has none, shows no Redraw button
    other = post("r2", media_ids=["mf"])
    st.tables[db.MEDIA].append({"id": "mf", "status": "done", "type": "video", "mode": "clip", "meta": {"flow": "motion"}})
    bot2 = Bot()
    tb.send_draft(st, bot2, CHAT, other, NOW)       # a draft film is not redrawn here
    keys = [b.get("callback_data", "") for row in bot2.sent()[0]["reply_markup"]["inline_keyboard"] for b in row]
    assert not any(k.startswith("c:rd:") for k in keys)
    assert "Redraw asked" in tb.queue_redraw(st, "r1") and "Already asked" in tb.queue_redraw(st, "r1"), "once"
    assert [r["post_id"] for r in st.tables["semasa_post_redraws"]] == ["r1"]
    assert "Only ws.regulab" in tb.queue_redraw(st, "li")
    text_, buttons_ = tb.redraw_reply(st, NOW)
    assert "1 karusel" in text_ and buttons_[0][0]["callback_data"] == "c:rda"
    assert "Nothing needs a redraw" in tb.queue_redraw_all(store(**{db.POSTS: [], db.MEDIA: []}), NOW)


def test_status_and_billing_read_without_error():
    docs = [{"kind": "invoice", "number": "INV-2026-020", "status": "sent", "total": 840, "currency": "MYR",
             "due_date": "2026-11-20", "client": {"name": "Contoh Ayu"}}]
    st = store(**{db.BILLING_DOCS: docs, tb.INBOX: [msg(1, "/status"), msg(2, "/bil"), msg(3, "/jadual"), msg(4, "/kesihatan")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    texts = [m["text"] for m in bot.sent()]
    assert texts[0].startswith("Semasa sekarang") and "INV-2026-020" in texts[1] and "MYR 840.00" in texts[1]
    assert "Tiada post" in texts[2] and "Semua berjalan baik" in texts[3]


def test_the_watchdog_reports_unanswered_messages_and_a_broken_webhook():
    st = store(**{db.SETTINGS: [{"key": "telegram_bot", "value": {"webhook": "", "username": "semasa_bot"}}],
                  tb.INBOX: [{"id": 1, "kind": "private", "status": "new", "created_at": "2026-11-07T10:00:00+00:00"}]})
    whats = [p["what"] for p in health.check_telegram(st, NOW)]
    assert "the bot is not connected to Semasa's webhook" in whats
    assert "1 message(s) from Wan not answered for 30 minutes" in whats
    assert health.check_telegram(store(), NOW) == [], "silent until the bot has been connected once"


# ---- the 7 Nov 2026 review's fixes ---------------------------------------------------------------------------------------

def test_a_tap_on_an_older_preview_never_decides_the_newer_version():
    # /draf twice: the second preview (message 702) overwrote the version kept; a tap on the first (701) is refused and
    # the current preview is sent again, whatever the version
    st = store(**{db.POSTS: [post("p1")], tb.SENT: [{"post_id": "p1", "version": "2026-11-07T10:00:00.123456+00:00",
                                                     "chat_id": CHAT, "message_id": 702}],
                  tb.INBOX: [tap(1, "ok:p1", message_id=701), tap(2, "no:p1", message_id=701)]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert st.rpcs == [] and st.tables[db.POSTS][0]["status"] == "draft", "neither approved nor rejected from an old message"
    texts = [m["text"] for m in bot.sent()]
    assert sum("pratonton lama" in t for t in texts) == 2 and sum(t.startswith("📝 Draf") for t in texts) == 2
    assert inbox(st)[1]["note"] == "old preview"
    newest = st.tables[tb.SENT][0]["message_id"]
    st.tables[tb.INBOX].append(tap(3, "ok:p1", message_id=newest))
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert st.tables[db.POSTS][0]["status"] == "approved", "the newest preview's button works"


def test_a_double_tap_on_an_idea_button_makes_one_idea(monkeypatch):
    monkeypatch.setattr(tb, "page_title", lambda url: "NPRA: notis")
    st = store(**{tb.INBOX: [msg(1, "https://www.npra.gov.my/notis/9")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    st.tables[tb.INBOX] += [tap(2, "idea:r:1"), tap(3, "idea:r:1"), tap(4, "idea:l:1")]
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert len(st.tables[db.IDEAS]) == 1 and st.tables[db.IDEAS][0]["stream"] == "regulab"
    assert inbox(st)[3]["note"] == inbox(st)[4]["note"] == "idea already made"
    assert "sudah dihantar" in bot.sent()[-1]["text"]


class Boom:
    """A requests session whose network fails the way urllib3 says it: with the URL, and so the token, in the message."""
    def post(self, url, **_kw):
        import requests
        raise requests.ConnectionError(f"HTTPSConnectionPool(host='api.telegram.org', port=443): Max retries exceeded with "
                                       f"url: {url.split('api.telegram.org')[1]} (Caused by NameResolutionError)")


def test_a_network_error_never_carries_the_bot_token():
    real = tb.Bot("123456:SECRETtoken_x-1", session=Boom())
    for go in (lambda: real.send(CHAT, "hai"), lambda: real.document(CHAT, "a.md", b"x"), lambda: real.video(CHAT, "https://v")):
        try:
            go()
            raise AssertionError("it should have failed")
        except tb.TelegramError as exc:
            assert "SECRETtoken" not in str(exc) and "123456:" not in str(exc) and "ConnectionError" in str(exc)
    assert tb.scrub("x /bot123456:SECRETtoken_x-1/sendMessage y") == "x /bot***/sendMessage y", "the backstop alone too"


def test_the_runs_own_error_note_and_message_are_scrubbed(monkeypatch):
    bot = Bot()
    bot.token = "123456:SECRETtoken"

    def boom(*_a, **_k):
        raise RuntimeError("Max retries exceeded with url: /bot123456:SECRETtoken/sendPhoto")
    monkeypatch.setattr(tb, "status_text", boom)
    st = store(**{tb.INBOX: [msg(1, "/status")]})
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert "SECRETtoken" not in inbox(st)[1]["note"] and inbox(st)[1]["status"] == "error"
    assert all("SECRETtoken" not in m["text"] for m in bot.sent())


def test_a_new_bot_token_sets_the_webhook_again_and_only_a_fingerprint_is_kept(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    st, bot = store(), Bot()
    tb.run(st, bot=bot, now=NOW, push=False)
    state = next(r for r in st.tables[db.SETTINGS] if r["key"] == "telegram_bot")["value"]
    assert state["secret_fp"] == tb.secret_fingerprint(tb.webhook_secret("123:ABC"))
    assert tb.webhook_secret("123:ABC") not in str(state), "never the secret itself"
    bot.token = "123:NEW"                                   # the same address, a rotated token
    tb.run(st, bot=bot, now=NOW, push=False)
    sets = [p for m, p in bot.calls if m == "setWebhook"]
    assert len(sets) == 2 and sets[1]["secret_token"] == tb.webhook_secret("123:NEW")
    tb.run(st, bot=bot, now=NOW, push=False)
    assert len([1 for m, _ in bot.calls if m == "setWebhook"]) == 2, "not again while the token stays"


def test_the_watchdog_says_to_rerun_deploy_functions_when_telegram_is_refused():
    st = store(**{db.SETTINGS: [{"key": "telegram_bot", "value": {
        "webhook": "https://x/functions/v1/semasa-telegram", "last_error": "Wrong response from the webhook: 403 Forbidden",
        "last_error_at": NOW.timestamp() - 60}}]})
    got = health.check_telegram(st, NOW)
    assert len(got) == 1 and "Deploy functions" in got[0]["todo"] and "secret does not match" in got[0]["todo"]


def test_a_past_or_undated_draft_is_moved_to_the_next_free_slot_as_it_is_approved_from_telegram():
    # Wan, 22 Nov 2026: "kalau terlepas tarikh dan masa, auto cari next slot" (it used to be refused here)
    late = post("p1", date="2026-11-07", slot="13:00")        # 05:00 UTC: seven hours before NOW (20:00 MYT)
    st = store(**{db.POSTS: [late], tb.SENT: [{"post_id": "p1", "version": late["updated_at"], "chat_id": CHAT,
                                               "message_id": 700}], tb.INBOX: [tap(1, "ok:p1")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    p = st.tables[db.POSTS][0]
    assert (p["status"], p["date"], p["slot"]) == ("approved", "2026-11-07", "21:00"), "today's 21:00 is still ahead and free"
    assert "Dipindah dari 2026-11-07 13:00" in bot.sent()[-1]["text"]
    undated = post("p2", date=None, slot=None)
    st = store(**{db.POSTS: [undated], tb.SENT: [{"post_id": "p2", "version": undated["updated_at"], "chat_id": CHAT}],
                  tb.INBOX: [tap(1, "ok:p2")]})
    tb.run(st, bot=Bot(), now=NOW, webhook=False, push=False)
    p = st.tables[db.POSTS][0]
    assert (p["status"], p["date"], p["slot"]) == ("approved", "2026-11-07", "21:00")
    # within the grace (40 minutes past) it keeps its slot and goes through the gate, like the page
    near = post("p3", date="2026-11-07", slot="19:20")        # 11:20 UTC
    st = store(**{db.POSTS: [near], tb.SENT: [{"post_id": "p3", "version": near["updated_at"], "chat_id": CHAT,
                                               "message_id": 700}], tb.INBOX: [tap(1, "ok:p3")]})
    tb.run(st, bot=Bot(), now=NOW, webhook=False, push=False)
    assert (st.tables[db.POSTS][0]["status"], st.tables[db.POSTS][0]["slot"]) == ("approved", "19:20")


def test_draf_lists_every_draft_and_a_past_one_says_approve_moves_it():
    st = store(**{db.POSTS: [post("old", date="2026-11-01", slot="08:00"), post("p1"), post("nodate", date=None, slot=None)],
                  tb.INBOX: [msg(1, "/draf")]})
    bot = Bot()
    tb.run(st, bot=bot, now=NOW, webhook=False, push=False)
    assert [r["post_id"] for r in st.tables[tb.SENT]] == ["old", "p1", "nodate"], "soonest first, the undated last"
    old = next(m for m in bot.sent() if "2026-11-01 08:00 ·" in m["text"])
    assert "slotnya sudah lepas: Lulus akan memindahkannya ke slot kosong seterusnya, 2026-11-07 21:00 MYT" in old["text"]
    assert any(b.get("callback_data") == "ok:old" for row in old["reply_markup"]["inline_keyboard"] for b in row), \
        "a past draft can be approved: it is moved"
    undated = next(m for m in bot.sent() if "tiada tarikh" in m["text"])
    assert "Lulus akan memindahkannya" in undated["text"]
    assert [p["id"] for p in tb.drafts(st, 50, NOW)] == ["old", "p1", "nodate"]


def _waiting(posts):
    sents = [{"post_id": p["id"], "version": "2026-11-07T10:00:00.123456+00:00", "chat_id": CHAT, "message_id": 5,
              "sent_at": "2026-11-07T00:00:00+00:00"} for p in posts]          # 12 hours before NOW
    return sents


def test_reminders_go_in_one_batch_every_four_hours_not_one_per_draft():
    """Wan, 8 Dec 2026: "kenapa dekat telegram banyak post sama perlu approval": 89 reminders in a day."""
    posts = [post(f"p{i}", date="2026-11-20") for i in range(8)]
    st = store(**{db.POSTS: posts, tb.SENT: _waiting(posts)})
    bot = Bot()
    t0 = NOW - timedelta(hours=6)                                 # 14:00 Malaysia: +4 hours is still before the quiet hours
    assert tb.remind_pending_drafts(st, bot, LINK, t0) == tb.REMIND_PER_RUN == 3
    assert tb.remind_pending_drafts(st, bot, LINK, t0 + timedelta(minutes=15)) == 0, "the media run 15 minutes later: nothing"
    assert tb.remind_pending_drafts(st, bot, LINK, t0 + timedelta(hours=3)) == 0, "not before four hours"
    assert tb.remind_pending_drafts(st, bot, LINK, t0 + timedelta(hours=4, minutes=1)) == 3, "the next batch: other drafts"
    asked = [r["post_id"] for r in st.tables[tb.SENT] if str(r["sent_at"]) > "2026-11-07T05"]
    assert len(set(asked)) == 6, "every draft gets its turn before any is asked about twice"


def test_a_slot_within_two_days_goes_first_and_two_drafts_of_one_source_never_share_a_batch():
    near = post("near", date="2026-11-08", idea_id="i1")
    twin = post("twin", date="2026-11-08", idea_id="i2")
    far = post("far", date="2026-11-30", idea_id="i3")
    other = post("other", date="2026-11-30", idea_id="i4")
    ideas = [{"id": "i1", "source_title": "Pelabelan makanan KKM 2023: Prosedur semakan"},
             {"id": "i2", "source_title": "Pelabelan makanan KKM 2023: Prosedur  semakan"},
             {"id": "i3", "source_title": "WTO"}, {"id": "i4", "source_title": "Halal"}]
    posts = [far, twin, other, near]
    sents = _waiting(posts)
    sents[0]["sent_at"] = "2026-11-06T00:00:00+00:00"            # far was asked about longest ago, but near is urgent
    st = store(**{db.POSTS: posts, tb.SENT: sents, db.IDEAS: ideas})
    tb.remind_pending_drafts(st, Bot(), LINK, NOW)
    done = [e["ref_id"] for e in st.tables[db.LOG] if e["event"] == "post.reminded"]
    assert done[0] in ("near", "twin") and not ("near" in done and "twin" in done), done


def test_a_rejected_post_is_never_reminded_or_sent_again():
    gone, kept = post("gone", date="2026-11-08"), post("kept", date="2026-11-09")
    st = store(**{db.POSTS: [gone, kept], tb.SENT: _waiting([gone, kept])})
    st.tables[db.POSTS][0]["status"] = "rejected"
    bot = Bot()
    assert tb.remind_pending_drafts(st, bot, LINK, NOW) == 1
    assert [e["ref_id"] for e in st.tables[db.LOG] if e["event"] == "post.reminded"] == ["kept"]


def _log_reminders(st, post_id, n):
    st.tables.setdefault(db.LOG, [])
    for _ in range(n):
        st.tables[db.LOG].append({"event": "post.reminded", "ref_id": post_id, "at": "2026-11-06T00:00:00+00:00"})


def test_a_draft_is_reminded_twice_at_most_and_then_waits_in_draf():
    """Wan, 8 Dec 2026: "draft post berulang": one draft had five reminders in 21 hours."""
    a, b = post("a", date="2026-11-08"), post("b", date="2026-11-09")
    st = store(**{db.POSTS: [a, b], tb.SENT: _waiting([a, b])})
    _log_reminders(st, "a", tb.MAX_REMINDERS)
    _log_reminders(st, "b", tb.MAX_REMINDERS - 1)
    t0 = NOW - timedelta(hours=6)
    tb.remind_pending_drafts(st, Bot(), LINK, t0)
    done = [e["ref_id"] for e in st.tables[db.LOG] if e["event"] == "post.reminded"][2 * tb.MAX_REMINDERS - 1:]
    assert done == ["b"], "a had its two; b has one left"
    assert tb.remind_pending_drafts(st, Bot(), LINK, t0 + timedelta(hours=5)) == 0, "nothing left to remind about"


def test_a_draft_whose_source_is_already_an_approved_post_is_not_reminded():
    """The Telegram Carousel button makes a second draft on a post's source: two of them were reminded on 8 Dec."""
    twin, own = post("twin", date="2026-11-08", idea_id="i2"), post("own", date="2026-11-08", idea_id="i3")
    have = post("have", status="approved", date="2026-11-20", idea_id="i1")
    ideas = [{"id": "i1", "source_url": "guide://fsq#p188"}, {"id": "i2", "source_url": "guide://fsq#p188"},
             {"id": "i3", "source_url": "guide://fsq#p200"}]
    st = store(**{db.POSTS: [twin, own, have], tb.SENT: _waiting([twin, own]), db.IDEAS: ideas})
    tb.remind_pending_drafts(st, Bot(), LINK, NOW - timedelta(hours=6))
    assert [e["ref_id"] for e in st.tables[db.LOG] if e["event"] == "post.reminded"] == ["own"]
