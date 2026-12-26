"""Two-way Telegram (Wan, 23 Dec 2026: "is it possible to make 2 ways communication for semasa telegram").

Until now a typed message was only ever answered: "tolong fix 3 ralat", "boleh tukar instructions" and "report status setiap
pukul
8 pagi dan 8 malam" all got "I cannot do that, use a command". This module reads a plain message (or a reply to a draft's card)
and does the thing asked, with the functions the buttons already use. Three rules hold:

  * THE GATE IS STILL WAN'S CLICK. Nothing here approves, rejects, posts or deletes. "Luluskan yang wet wipes" brings that
    draft's
    card, with its Approve button, and says to press it.
  * Only a DRAFT is changed. An approved or scheduled post carries words Wan approved: it is named, with the way to change it.
  * What was understood is said back, naming the post. No post named: the drafts are offered as buttons. More than CONFIRM_OVER
    posts: it asks first.

The model only CHOOSES one of ACTIONS and copies Wan's words; the ids, dates and slots it returns are checked here against the
database. When it is unsure, or answers anything else, the message is answered as a question exactly as before.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from . import db, rollforward, slotplan
from . import telegram_catalogue as cat
from . import telegram_menu as menu
from . import telegram_tools as tt
from .log import get_logger

log = get_logger("semasa.telegram_talk")

ACTIONS = (
    "none",
    "drafts",
    "show",
    "approve",
    "reject",
    "revise",
    "fix",
    "redraw",
    "move",
    "poster",
    "carousel",
    "motion",
    "idea",
    "schedule",
    "status",
    "errors",
    "health",
    "bills",
    "remember",
    "model",
    "advice",
    "report_times",
    "reminder",
    "paid",
    "check_payments",
)
REPEATS = ("weekly", "monthly", "yearly")
ON_POST = {"show", "approve", "reject", "revise", "fix", "redraw", "move"}
CONFIRM_OVER = 3  # more posts than this are changed only after a tap
MAX_POSTS = 12
ACT_TTL = timedelta(hours=2)  # a question of ours nobody answered is forgotten after this
WATCH_TTL = timedelta(hours=12)
DIGEST_KEY = "telegram_digest"
DIGEST_TIMES = ["08:00", "20:00"]  # Wan, 3 Dec 2026: "report bot status setiap pukul 8 pagi dan 8 malam"
DIGEST_LATE = timedelta(hours=3)  # a report missed by more than this waits for the next one
MYT = timedelta(hours=8)
ACT_WORDS = tuple(menu.RULES["act_words"])
_ACT = re.compile(r"(?<![\w])(?:" + "|".join(ACT_WORDS) + r")(?![\w])", re.I)

SYSTEM = """You route ONE Telegram message from Wan, the owner of Semasa (a system that writes drafts, waits for his approval and
posts them), to ONE action. Answer with ONE JSON object and nothing else:
{"do": "...", "posts": ["id", ...], "note": "", "date": "", "slot": "", "topic": "", "times": [],
"repeat": "", "sure": true}

"do" is one of:
none = he asks a question, chats, or wants something not in this list
drafts = show the drafts waiting for approval
show = show one or more posts
approve / reject = he wants a post approved / rejected
revise = change the WORDS of a draft; "note" = what to change, in his own words, complete, nothing added
fix = clear what blocks a draft from approval, or fix its errors
redraw = draw a post's pictures again
move = put a draft on another date or slot; "date" YYYY-MM-DD, "slot" HH:MM, only what he said, else ""
poster / carousel / motion / idea = make a NEW one; "topic" = the subject or link, in his own words
schedule = the coming posts. status = how Semasa is doing. errors = failed ideas and errors. health = open problems. bills =
unpaid invoices
remember = keep a standing instruction about HOW Semasa should work or write; "note" = it
reminder = remind him to DO something; "topic" = the thing to do, short, without "ingatkan" and without the date; "date"
YYYY-MM-DD and "slot" HH:MM in 24 hour time worked out from NOW, "" when he gave none; "repeat" weekly, monthly, yearly or ""
paid = he says he has PAID a bill (dah bayar, sudah bayar, paid); "topic" = the company or bill he names, else ""
check_payments = go through the transactions that wait to be checked (semak transaksi)
model = see or change which AI model answers
advice = what to improve in Semasa or the marketing, or what the AI experts are posting about
report_times = a status report sent by itself at set hours; "times" = ["08:00", "20:00"] in 24 hour time, [] to stop it

"posts": ids copied from POSTS, the ones he means: by hook words, by date and slot, or REPLYING TO when it is given and he names
no
other ("ini", "yang ni", "this"). ["all"] when he says all of them. [] when he names none. Never invent an id.
"sure": false when two actions fit equally well. A question about how something works is "none", even when it uses one of the
words above.
Regulations questions are always "none"."""


def might_act(text: str, replying: bool = False) -> bool:
    """Cheap test before the model is asked: the message uses a word that asks for something, or replies to a card. The webhook
    has the same word list (menu_data.js) and hands such a message to this worker instead of answering it itself."""
    t = " ".join(str(text or "").split())
    return bool(t) and (replying or bool(_ACT.search(t)))


def replied_post(store: Any, msg: dict[str, Any]) -> str:
    """The draft whose card this message replies to, or ""."""
    mid = int(((msg.get("reply_to_message") or {}).get("message_id")) or 0)
    if not mid:
        return ""
    rows = (
        store.table("semasa_telegram_sent").select("post_id,message_id").eq("message_id", mid).limit(1).execute().data or []
    )
    return str(rows[0]["post_id"]) if rows else ""


def _name(post: dict[str, Any]) -> str:
    return str(post.get("hook") or post.get("domain") or post.get("id") or "").replace("*", "").strip()[:70]


def _where(post: dict[str, Any]) -> str:
    return f"{post.get('date') or 'tiada tarikh'} {post.get('slot') or ''}".strip()


def pool(store: Any, now: datetime) -> list[dict[str, Any]]:
    """The posts he can mean: every draft, then what goes out in the next 14 days."""
    from . import stream_pause

    today = (now + MYT).date()
    rows = store.table(db.POSTS).select("*").in_("status", ["draft", "approved", "scheduled"]).execute().data or []
    li = stream_pause.linkedin_paused(store)
    end = (today + timedelta(days=14)).isoformat()
    keep = [
        p
        for p in rows
        if not (li and stream_pause.held(p))
        and (p.get("status") == "draft" or today.isoformat() <= str(p.get("date") or "") <= end)
    ]
    return sorted(keep, key=lambda p: (p.get("status") != "draft", str(p.get("date") or "9999"), str(p.get("slot") or "")))[
        :70
    ]


def choose(
    llm: Any, text: str, posts: list[dict[str, Any]], replying: dict[str, Any] | None, now: datetime
) -> dict[str, Any]:
    """The model's choice, cleaned: an action of ours, ids that exist, a real date and a real clock. {} when there is none."""
    if llm is None:
        return {}
    here = now + MYT
    lines = "\n".join(f"{str(p['id'])[:8]} | {p.get('status')} | {_where(p)} | {_name(p)}" for p in posts)
    user = (
        f"NOW (Malaysia): {here:%A %Y-%m-%d %H:%M}\n\nPOSTS\n{lines or '(none)'}\n\nREPLYING TO: "
        f"{str(replying['id'])[:8] + ' | ' + _name(replying) if replying else '(nothing)'}\n\nWAN'S MESSAGE\n{text[:1500]}"
    )
    try:
        got = llm.chat_json(SYSTEM, user, max_tokens=500, retries=0)
    except Exception as exc:  # noqa: BLE001 - the message is then answered as a question
        log.info("not routed: %s", str(exc)[:160])
        return {}
    if not isinstance(got, dict) or got.get("do") not in ACTIONS or got.get("do") == "none" or got.get("sure") is False:
        return {}
    asked = [str(x).strip().lower() for x in (got.get("posts") if isinstance(got.get("posts"), list) else [])]
    by = {str(p["id"])[:8].lower(): p for p in posts}
    ids = [str(by[a[:8]]["id"]) for a in dict.fromkeys(asked) if a[:8] in by]
    if not ids and replying and "all" not in asked:
        ids = [str(replying["id"])]
    date = str(got.get("date") or "").strip()
    slot = str(got.get("slot") or "").strip()
    times = [t for t in (_clock(x) for x in (got.get("times") if isinstance(got.get("times"), list) else [])) if t]
    return {
        "do": got["do"],
        "posts": ids,
        "all": "all" in asked,
        "note": str(got.get("note") or "").strip()[:700],
        "date": date if _is_date(date) else "",
        "slot": _clock(slot),
        "topic": str(got.get("topic") or "").strip()[:600],
        "times": sorted(set(times))[:4],
        "repeat": str(got.get("repeat") or "") if got.get("repeat") in REPEATS else "",
    }


def _is_date(value: str) -> bool:
    try:
        return datetime.strptime(value, "%Y-%m-%d") is not None
    except ValueError:
        return False


def _clock(value: Any) -> str:
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", str(value or "").strip())
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m and int(m.group(1)) < 24 and int(m.group(2)) < 60 else ""


# ---- one message ----------------------------------------------------------------------------------------------------------


def handle(
    store: Any, bot: Any, link: dict[str, Any], row: dict[str, Any], text: str, llm_factory: Any, now: datetime
) -> str:
    """Do what a plain message asks. Returns a note for the inbox row, or "" when it is a question (the caller answers it)."""
    msg = row["payload"].get("message") or {}
    chat, mid = int(msg["chat"]["id"]), int(msg.get("message_id") or 0)
    on = replied_post(store, msg)
    if not might_act(text, bool(on)):
        return ""
    posts = pool(store, now)
    replying = next((p for p in posts if str(p["id"]) == on), None)
    act = choose(llm_factory(), text, posts, replying, now)
    if not act:
        return ""
    return do(store, bot, link, chat, mid, act, text, now, posts)


def do(
    store: Any,
    bot: Any,
    link: dict[str, Any],
    chat: int,
    mid: int,
    act: dict[str, Any],
    text: str,
    now: datetime,
    posts: list[dict[str, Any]] | None = None,
    confirmed: bool = False,
) -> str:
    from . import telegram_bot as tb

    kind = act["do"]
    lang = cat.lang(store)
    bm = lang == "bm"
    if kind in ON_POST:
        return _on_posts(store, bot, chat, mid, act, now, posts if posts is not None else pool(store, now), confirmed, bm)
    if kind in ("poster", "carousel", "motion", "idea"):
        topic = act["topic"]
        if not topic:
            word = {"carousel": "karusel"}.get(kind, kind)
            bot.send(chat, tt.ask_topic(store, word), reply_to=mid)
            return f"asked for a {kind} topic"
        if kind == "motion":
            text_, buttons, _id = tt.make_motion(store, link, topic, "motion")
            bot.send(chat, text_, buttons or None, reply_to=mid)
            return "motion queued"
        if kind == "idea":
            store.table(db.IDEAS).insert(
                {
                    "source_title": topic[:300],
                    "source_url": (tt.URL_RE.findall(topic) or [None])[0],
                    "source_name": "Telegram",
                    "stream": "regulab",
                    "make_media": "image",
                    "note": topic,
                    "status": "new",
                    "created_by": link["user_id"],
                    "brief": {"via": "telegram"},
                }
            ).execute()
            bot.send(
                chat,
                (
                    f"💡 Idea disimpan, penulis akan tulis drafnya: {topic[:200]}"
                    if bm
                    else f"💡 Idea kept, the writer will draft it: {topic[:200]}"
                ),
                reply_to=mid,
            )
            return "idea made"
        bot.send(chat, tt.make_poster(store, link, topic, "karusel" if kind == "carousel" else "poster"), reply_to=mid)
        return f"{kind} idea"
    if kind == "drafts":
        return tb.show_drafts(store, bot, chat, now, lang=lang)
    if kind == "remember":
        if act["note"]:
            bot.send(chat, tt.remember(store, link["user_id"], act["note"]), reply_to=mid)
            return "remembered"
        text_, buttons = tt.memory_reply(store, link["user_id"])
        bot.send(chat, text_, buttons or None, reply_to=mid)
        return "memory"
    if kind == "model":
        text_, buttons = tt.robot_reply(store)
        bot.send(chat, text_, buttons, reply_to=mid)
        return "robots"
    if kind == "advice":
        from . import expert_advice

        text_, buttons = expert_advice.telegram_card(store, bm)
        bot.send(chat, text_, buttons or None, reply_to=mid)
        return "advice"
    if kind in ("reminder", "paid", "check_payments"):
        from . import telegram_money

        if kind == "reminder":
            return telegram_money.typed_reminder(store, bot, link, chat, mid, act, now, bm)
        if kind == "paid":
            return telegram_money.typed_paid(store, bot, chat, mid, act["topic"], now, bm)
        return telegram_money.start_check(store, bot, chat, mid)
    if kind == "report_times":
        return set_digest(store, bot, chat, mid, act["times"], bm)
    if kind == "errors":
        text_, buttons = tb.errors_reply(store, now)
        bot.send(chat, text_, buttons or None, reply_to=mid)
        return "errors"
    say = {
        "schedule": lambda: tb.schedule_text(store, now),
        "status": lambda: tb.status_text(store, now),
        "health": lambda: tb.health_text(store),
        "bills": lambda: tb.billing_text(store),
    }[kind]
    bot.send(chat, say(), reply_to=mid)
    return kind


# ---- posts ----------------------------------------------------------------------------------------------------------------

ASK = {
    "show": "Draf mana nak dilihat?",
    "approve": "Draf mana nak diluluskan?",
    "reject": "Draf mana nak ditolak?",
    "revise": "Draf mana nak diubah?",
    "fix": "Draf mana nak dibaiki?",
    "redraw": "Draf mana nak dilukis semula?",
    "move": "Draf mana nak dipindah?",
}
ASK_EN = {
    "show": "Which draft do you want to see?",
    "approve": "Which draft do you want to approve?",
    "reject": "Which draft do you want to reject?",
    "revise": "Which draft should change?",
    "fix": "Which draft should I fix?",
    "redraw": "Which draft should be drawn again?",
    "move": "Which draft should move?",
}


def keep_act(store: Any, act: dict[str, Any], now: datetime) -> None:
    tt.save_chat_state(store, {"act": {**act, "at": now.isoformat()}})


def take_act(store: Any, now: datetime) -> dict[str, Any] | None:
    """The question we asked last, once; None when it was answered already or is too old to mean the same thing."""
    act = tt.chat_state(store).get("act")
    if not isinstance(act, dict):
        return None
    tt.save_chat_state(store, {"act": None})
    try:
        at = datetime.fromisoformat(str(act.get("at")))
    except ValueError:
        return None
    return act if now - at <= ACT_TTL else None


def _on_posts(
    store: Any,
    bot: Any,
    chat: int,
    mid: int,
    act: dict[str, Any],
    now: datetime,
    posts: list[dict[str, Any]],
    confirmed: bool,
    bm: bool,
) -> str:
    from . import telegram_bot as tb

    kind = act["do"]
    drafts = [p for p in posts if p.get("status") == "draft"]
    if act.get("all"):
        chosen = [p for p in drafts if tb.fixable(tb.blockers(store, p, now))] if kind == "fix" else drafts
        if not chosen:
            bot.send(chat, "Tiada draf yang perlu itu. 👍" if bm else "No draft needs that. 👍", reply_to=mid)
            return f"{kind}: none"
    else:
        chosen = [p for p in posts if str(p["id"]) in act["posts"]]
    if not chosen:
        if not drafts:
            bot.send(chat, "Tiada draf menunggu sekarang." if bm else "There is no draft waiting now.", reply_to=mid)
            return f"{kind}: no drafts"
        keep_act(store, act, now)
        rows = [[{"text": f"{_where(p)} · {_name(p)}"[:60], "callback_data": f"tk:{p['id']}"}] for p in drafts[:8]]
        bot.send(
            chat,
            (ASK if bm else ASK_EN)[kind]
            + (" Atau balas (reply) terus pada kad drafnya." if bm else " Or reply to its card."),
            rows,
            reply_to=mid,
        )
        return f"{kind}: asked which"
    if kind in ("show", "approve", "reject"):
        return _show(store, bot, chat, mid, kind, chosen, now, bm)
    locked = [p for p in chosen if p.get("status") != "draft"]
    chosen = [p for p in chosen if p.get("status") == "draft"]
    if locked:
        lines = "\n".join(f"• {_where(p)} · {_name(p)}" for p in locked[:6])
        bot.send(
            chat,
            (
                "🔒 Sudah diluluskan, jadi saya tak ubah:\n" + lines + "\nHantar balik ke draf di Semasa dahulu, kemudian "
                "minta semula di sini."
                if bm
                else "🔒 Already approved, so I leave it alone:\n"
                + lines
                + "\nSend it back to draft in Semasa first, then ask "
                "again here."
            ),
            [
                [
                    {
                        "text": "🔗 Buka di Semasa" if bm else "🔗 Open in Semasa",
                        "url": menu.page_url(tb.SITE, tb.post_tab(locked[0])),
                    }
                ]
            ],
            reply_to=mid,
        )
        if not chosen:
            return f"{kind}: approved already"
    if len(chosen) > MAX_POSTS:
        chosen = chosen[:MAX_POSTS]
    if kind == "revise" and not act["note"]:
        bot.send(
            chat,
            "Apa yang nak diubah? Balas pada kad draf itu dengan perubahannya."
            if bm
            else "What should change? Reply to that draft's card with the change.",
            reply_to=mid,
        )
        return "revise: asked what"
    if kind == "move":
        return _move(store, bot, chat, mid, chosen[0], act, now, bm)
    if len(chosen) > CONFIRM_OVER and not confirmed:
        keep_act(store, {**act, "posts": [str(p["id"]) for p in chosen], "all": False}, now)
        words = {"revise": "diubah", "fix": "dibaiki", "redraw": "dilukis semula"}[kind]
        words_en = {"revise": "changed", "fix": "fixed", "redraw": "drawn again"}[kind]
        lines = "\n".join(f"• {_where(p)} · {_name(p)}" for p in chosen)
        bot.send(
            chat,
            (f"{len(chosen)} draf akan {words}:\n{lines}" if bm else f"{len(chosen)} drafts will be {words_en}:\n{lines}")
            + (f"\n\nNota: {act['note']}" if act.get("note") else ""),
            [
                [
                    {"text": f"✅ Ya, {len(chosen)} draf" if bm else f"✅ Yes, all {len(chosen)}", "callback_data": "tk:go"},
                    {"text": "Batal" if bm else "Cancel", "callback_data": "tk:no"},
                ]
            ],
            reply_to=mid,
        )
        return f"{kind}: asked to confirm {len(chosen)}"
    said, n = [], 0
    for p in chosen:
        ok, words = {
            "revise": lambda p=p: revise(store, p, act["note"], bm),
            "fix": lambda p=p: fix(store, p, now, bm),
            "redraw": lambda p=p: redraw(store, p, bm),
        }[kind]()
        n += ok
        said.append(f"• {_name(p)}: {words}")
    if n:
        said.append(
            "Draf itu akan sampai di sini semula bila siap, untuk anda lulus."
            if bm
            else "It comes back here when it is ready, for you to approve."
        )
    bot.send(chat, "\n".join(said), reply_to=mid)
    return f"{kind}: {n}/{len(chosen)}"


def _show(store: Any, bot: Any, chat: int, mid: int, kind: str, chosen: list[dict[str, Any]], now: datetime, bm: bool) -> str:
    from . import telegram_bot as tb

    drafts = [p for p in chosen if p.get("status") == "draft"][:5]
    others = [p for p in chosen if p.get("status") != "draft"][:6]
    if others:
        bot.send(
            chat,
            "\n".join(
                f"{'✅' if p['status'] == 'approved' else '🕒'} {_where(p)} · {_name(p)} ({p['status']})" for p in others
            ),
            [
                [
                    {
                        "text": "🔗 Buka di Semasa" if bm else "🔗 Open in Semasa",
                        "url": menu.page_url(tb.SITE, tb.post_tab(others[0])),
                    }
                ]
            ],
            reply_to=mid,
        )
    intro = {
        "approve": "👇 Tekan ✅ Approve di bawah untuk luluskan. Kelulusan tetap satu klik anda."
        if bm
        else "👇 Press ✅ Approve below. Approving is always your own tap.",
        "reject": "👇 Tekan ❌ Reject di bawah untuk tolak." if bm else "👇 Press ❌ Reject below.",
    }.get(kind, "")
    for p in drafts:
        tb.send_draft(store, bot, chat, p, now, intro=intro)
    return f"{kind}: {len(drafts)} card(s) shown"


def revise(store: Any, post: dict[str, Any], note: str, bm: bool = True) -> tuple[bool, str]:
    """ "Revise with a note", asked in words: the same job as the page's button (ideas.revise_one). The caption, the hook and the
    citation are written again; the pictures stay, so the reply says so. The words before are kept in `versions`."""
    if post.get("revise_state") in ("new", "working"):
        return False, "sedang ditulis semula, tunggu siap dahulu" if bm else "already being rewritten"
    got = (
        store.table(db.POSTS)
        .update({"revise_note": note, "revise_state": "new", "revise_error": None})
        .eq("id", post["id"])
        .eq("status", "draft")
        .execute()
        .data
    )
    if not got:
        return False, "bukan draf lagi" if bm else "no longer a draft"
    watch(store, post["id"], "revise")
    return True, (
        f"✏️ kapsyen ditulis semula ikut: “{note[:160]}”. Gambarnya kekal."
        if bm
        else f"✏️ its caption is being rewritten: “{note[:160]}”. Its pictures stay."
    )


def fix(store: Any, post: dict[str, Any], now: datetime, bm: bool = True) -> tuple[bool, str]:
    from . import telegram_bot as tb

    every = tb.blockers(store, post, now)
    if not every:
        return False, "tiada apa menghalang kelulusannya 👍" if bm else "nothing blocks its approval 👍"
    hard = tb.fixable(every)
    if not hard:
        return False, (
            "gambarnya belum siap: minta “lukis semula”" if bm else "its picture is not ready: ask me to redraw it"
        )
    tb.queue_fix(store, post["id"], now)
    return True, f"🛠 {len(hard)} halangan sedang dibaiki" if bm else f"🛠 {len(hard)} blocker(s) being fixed"


def redraw(store: Any, post: dict[str, Any], bm: bool = True) -> tuple[bool, str]:
    """A carousel through the redraw queue (rerender.yml); a draft's poster or card straight back to the drawing step, a poster in
    the house design (house_poster.py). Its words stay as they are."""
    from . import telegram_bot as tb

    rows = (
        store.table(db.MEDIA)
        .select("id,status,meta,mode")
        .eq("post_id", post["id"])
        .eq("mode", "slides")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
        or []
    )
    meta = dict((rows[0].get("meta") if rows else None) or {})
    if meta.get("design") in ("poster", "card") and (post.get("stream") or "regulab") == "regulab":
        if rows[0].get("status") in ("pending", "processing"):
            return False, "sedang dilukis" if bm else "already being drawn"
        meta.update(look="teal")
        store.table(db.MEDIA).update({"status": "pending", "attempts": 0, "error": None, "meta": meta}).eq(
            "id", rows[0]["id"]
        ).execute()
        watch(store, post["id"], "redraw", rows[0]["id"])
        return True, "🔄 posternya sedang dilukis semula" if bm else "🔄 its poster is being drawn again"
    said = tb.queue_redraw(store, post["id"])
    return said.startswith("🔄"), said if not said.startswith("🔄") else (
        "🔄 karuselnya sedang dilukis semula" if bm else "🔄 its carousel is being drawn again"
    )


def _move(
    store: Any, bot: Any, chat: int, mid: int, post: dict[str, Any], act: dict[str, Any], now: datetime, bm: bool
) -> str:
    from . import telegram_bot as tb
    from .publisher import load_settings

    settings = load_settings(store)
    stream = post.get("stream") or "regulab"
    brand = settings.get("brand") or {}
    date, slot = act.get("date") or str(post.get("date") or ""), act.get("slot") or str(post.get("slot") or "")
    if not act.get("date") and not act.get("slot"):
        pos = rollforward.next_position(post, brand, rollforward.taken_now(store, stream, now), now)
        if not pos:
            bot.send(chat, "Tiada slot kosong yang dekat." if bm else "No free slot soon.", reply_to=mid)
            return "move: no slot"
        date, slot = pos
    slots = slotplan.slots_on(brand, stream, date) if (brand.get(stream) or {}).get("slots") else []
    if slots and slot not in slots:
        bot.send(
            chat,
            (
                f"{slot or 'Masa itu'} bukan slot {tb.STREAM_WORDS.get(stream, stream)}. Slotnya: {', '.join(slots)}."
                if bm
                else f"{slot or 'That time'} is not a slot. The slots are {', '.join(slots)}."
            ),
            reply_to=mid,
        )
        return "move: not a slot"
    want = {**post, "date": date, "slot": slot}
    why = rollforward.why_move(store, want, now, tb.linkedin_queued(settings))
    if (
        not why
        and (date, slot) in rollforward.taken_now(store, stream, now)
        and (date, slot) != (post.get("date"), post.get("slot"))
    ):
        why = "taken"
    if why:
        pos = rollforward.next_position(post, brand, rollforward.taken_now(store, stream, now), now)
        bot.send(
            chat,
            (
                f"⛔ {date} {slot}: {rollforward.WHY_WORDS[why]}."
                + (f" Slot kosong terdekat: {pos[0]} {pos[1]}." if pos else "")
                if bm
                else f"⛔ {date} {slot}: {rollforward.WHY_EN[why]}." + (f" Next free: {pos[0]} {pos[1]}." if pos else "")
            ),
            reply_to=mid,
        )
        return f"move: {why}"
    if (date, slot) == (post.get("date"), post.get("slot")):
        bot.send(chat, "Draf itu memang di situ." if bm else "It is already there.", reply_to=mid)
        return "move: same"
    was = _where(post)
    new = rollforward.move(store, post, date, slot, "Wan asked on Telegram", "telegram", now, "draft")
    if new is None:
        bot.send(
            chat,
            "Draf itu berubah sebentar tadi. Cuba sekali lagi." if bm else "That draft changed a moment ago. Try again.",
            reply_to=mid,
        )
        return "move: changed"
    fresh = store.table(db.POSTS).select("*").eq("id", post["id"]).limit(1).execute().data or [new]
    tb.send_draft(
        store,
        bot,
        chat,
        fresh[0],
        now,
        intro=f"📅 Dipindah: {was} → {date} {slot}" if bm else f"📅 Moved: {was} → {date} {slot}",
    )
    return f"moved {was} to {date} {slot}"


def callback(store: Any, bot: Any, link: dict[str, Any], chat: int, mid: int, rest: str, now: datetime) -> str:
    """A tap on one of our own questions: tk:<post id>, tk:go or tk:no."""
    bm = cat.lang(store) == "bm"
    act = take_act(store, now)
    bot.drop_buttons(chat, mid)
    if rest == "no":
        bot.send(chat, "Baik, tiada apa diubah." if bm else "Fine, nothing was changed.", reply_to=mid)
        return "talk cancelled"
    if not act:
        bot.send(
            chat,
            "Soalan itu sudah lama. Taip semula apa yang anda mahu."
            if bm
            else "That question is too old. Type what you want again.",
            reply_to=mid,
        )
        return "talk expired"
    if rest != "go":
        act = {**act, "posts": [rest], "all": False}
    return do(store, bot, link, chat, mid, act, "", now, None, confirmed=rest == "go")


# ---- what was asked comes back ---------------------------------------------------------------------------------------------


def watch(store: Any, post_id: Any, what: str, media_id: Any = None) -> None:
    """Remember that Wan asked for this, so the draft is sent back when it is done (push_new_drafts announces a draft once, so a
    rewritten one never came back although the reply said it would). Never raises."""
    try:
        kept = [w for w in (tt.chat_state(store).get("watch") or []) if str(w.get("post")) != str(post_id)]
        tt.save_chat_state(
            store,
            {
                "watch": [
                    *kept,
                    {
                        "post": str(post_id),
                        "what": what,
                        "at": datetime.now(UTC).isoformat(),
                        **({"media": str(media_id)} if media_id else {}),
                    },
                ][-30:]
            },
        )
    except Exception as exc:  # noqa: BLE001
        log.info("not watched: %s", str(exc)[:120])


def _state_of(store: Any, w: dict[str, Any], post: dict[str, Any]) -> tuple[str, str]:
    """("waiting" | "done" | "error", why) of one thing asked for."""
    if w["what"] == "revise":
        if post.get("revise_state") == "error":
            return "error", str(post.get("revise_error") or "")
        return ("waiting" if post.get("revise_state") else "done"), ""
    if w.get("media"):
        rows = store.table(db.MEDIA).select("status,error").eq("id", w["media"]).limit(1).execute().data or []
        state = rows[0].get("status") if rows else "done"
        return ("error" if state == "error" else "done" if state == "done" else "waiting"), str(
            (rows[0] if rows else {}).get("error") or ""
        )
    rows = (
        store.table("semasa_post_redraws")
        .select("state,note,requested_at")
        .eq("post_id", post["id"])
        .order("requested_at", desc=True)
        .limit(1)
        .execute()
        .data
        or []
    )
    state = str(rows[0].get("state") or "") if rows else "done"
    if state in ("pending", "working", "processing"):
        return "waiting", ""
    return ("done" if state in ("done", "") else "error"), str((rows[0] if rows else {}).get("note") or "")


def follow_up(store: Any, bot: Any, link: dict[str, Any], now: datetime) -> int:
    """Send back every draft whose asked-for change is finished, or say why it failed. Run with every Telegram run and at the end
    of the runs that write and draw (telegram_bot.announce)."""
    from . import telegram_bot as tb

    asked = tt.chat_state(store).get("watch") or []
    if not asked:
        return 0
    chat, left, n = int(link["chat_id"]), [], 0
    bm = cat.lang(store) == "bm"
    for w in asked:
        rows = store.table(db.POSTS).select("*").eq("id", w.get("post")).limit(1).execute().data or []
        try:
            old = now - datetime.fromisoformat(str(w.get("at"))) > WATCH_TTL
        except ValueError:
            old = True
        if not rows or old:
            continue
        state, why = _state_of(store, w, rows[0])
        if state == "waiting":
            left.append(w)
            continue
        if state == "error":
            bot.send(
                chat,
                (
                    f"⚠️ {_name(rows[0])}: tidak berjaya. {why[:300]}\nDraf itu tidak berubah."
                    if bm
                    else f"⚠️ {_name(rows[0])}: it failed. {why[:300]}\nThe draft is unchanged."
                ),
            )
        elif rows[0].get("status") == "draft":
            done = {
                "revise": "✏️ Siap ditulis semula seperti diminta" if bm else "✏️ Rewritten as you asked",
                "redraw": "🔄 Siap dilukis semula" if bm else "🔄 Drawn again",
            }[w["what"]]
            tb.send_draft(store, bot, chat, rows[0], now, intro=done)
        else:
            bot.send(chat, f"✅ {_name(rows[0])}: " + ("siap dilukis semula." if bm else "drawn again."))
        n += 1
    # only what was read here is dropped: something asked for meanwhile stays
    seen = {(w.get("post"), w.get("at")) for w in asked}
    fresh = [w for w in (tt.chat_state(store).get("watch") or []) if (w.get("post"), w.get("at")) not in seen]
    tt.save_chat_state(store, {"watch": [*left, *fresh]})
    return n


# ---- the report at set hours -----------------------------------------------------------------------------------------------


def digest_settings(store: Any) -> dict[str, Any]:
    rows = store.table(db.SETTINGS).select("value").eq("key", DIGEST_KEY).execute().data or []
    v = rows[0].get("value") if rows and isinstance(rows[0].get("value"), dict) else {}
    times = [t for t in (_clock(x) for x in v.get("times", DIGEST_TIMES)) if t]
    return {"times": times, "sent": v.get("sent") if isinstance(v.get("sent"), dict) else {}}


def set_digest(store: Any, bot: Any, chat: int, mid: int, times: list[str], bm: bool = True) -> str:
    now = datetime.now(UTC) + MYT
    # an hour already gone today starts tomorrow: setting a report is not asking for one now
    sent = {t: now.date().isoformat() for t in times if t <= now.strftime("%H:%M")}
    store.table(db.SETTINGS).upsert({"key": DIGEST_KEY, "value": {"times": times, "sent": sent}}, on_conflict="key").execute()
    if not times:
        bot.send(chat, "🔕 Laporan automatik dihentikan." if bm else "🔕 The automatic report is off.", reply_to=mid)
        return "digest off"
    bot.send(
        chat,
        (
            f"⏰ Laporan status akan dihantar setiap hari sekitar {' dan '.join(times)}. Taip “hentikan laporan” untuk berhenti."
            if bm
            else f"⏰ A status report will come every day at about {' and '.join(times)}. Type “stop the report” to end it."
        ),
        reply_to=mid,
    )
    return f"digest at {', '.join(times)}"


def planner_lines(store: Any, post: Any = None) -> list[str]:
    """What is late, today and this week, from the planner's own function (supabase/functions/semasa-calendar), so the report, the
    page and the phone calendar are one calendar. [] on any trouble: the report goes out without it."""
    try:
        base = os.environ.get("SUPABASE_URL", "").rstrip("/")
        rows = store.table("semasa_planner").select("value").eq("key", "digest").execute().data or []
        key = str((rows[0].get("value") or {}).get("key") or "") if rows else ""
        if not base or not key:
            return []
        r = (post or requests.post)(f"{base}/functions/v1/semasa-calendar", headers={"x-semasa-planner": key},
                                    json={"lang": cat.lang(store)}, timeout=20)
        lines = r.json().get("lines") if r.status_code == 200 else None
        if lines is None:
            log.info("the planner answered %s", r.status_code)
        return [str(x)[:220] for x in lines or []][:40]
    except Exception as exc:  # noqa: BLE001
        log.info("no planner lines (%s)", type(exc).__name__)
        return []


def money_part(store: Any, now: datetime) -> tuple[list[str], list[list[dict[str, str]]]]:
    """(what last night's reading of the payment mail found, the buttons for what is due). ([], []) on any trouble."""
    from . import telegram_money

    try:
        bm = cat.lang(store) == "bm"
        ring: list[dict[str, Any]] = []
        lines = telegram_money.report_lines(store, (now + MYT).date().isoformat(), bm, ring)
        return lines, telegram_money.report_buttons(store, now, bm, ring)
    except Exception as exc:  # noqa: BLE001 - the report goes out without it
        log.info("no money lines (%s)", type(exc).__name__)
        return [], []


def send_digest(store: Any, bot: Any, link: dict[str, Any], now: datetime) -> bool:
    """The status report when one of its hours has come: once per hour per day, never one that is hours late."""
    from . import telegram_bot as tb

    cfg = digest_settings(store)
    here = now + MYT
    today = here.date().isoformat()
    due = [
        t
        for t in cfg["times"]
        if cfg["sent"].get(t) != today
        and timedelta(0) <= here.replace(tzinfo=None) - datetime.fromisoformat(f"{today}T{t}:00") <= DIGEST_LATE
    ]
    if not due:
        return False
    # the claim comes first: a send that times out is not sent twice
    store.table(db.SETTINGS).upsert(
        {
            "key": DIGEST_KEY,
            "value": {
                **cfg,
                "sent": {**{k: v for k, v in cfg["sent"].items() if k in cfg["times"]}, **{t: today for t in due}},
            },
        },
        on_conflict="key",
    ).execute()
    waiting = [p for p in pool(store, now) if p.get("status") == "draft"]
    lines = [
        f"☀️ Laporan {here:%d/%m %H:%M}" if here.hour < 15 else f"🌙 Laporan {here:%d/%m %H:%M}",
        "",
        tb.status_text(store, now),
    ]
    if here.hour < 15 and (plan := planner_lines(store)):
        lines += ["", "— Perancang —" if cat.lang(store) == "bm" else "— Planner —", *plan]
    money, buttons = money_part(store, now) if here.hour < 15 else ([], [])
    if money:
        lines += ["", "— Wang —" if cat.lang(store) == "bm" else "— Money —", *money]
    if waiting:
        lines += ["", f"Perlu klik anda ({len(waiting)}):", *[f"• {_where(p)} · {_name(p)}" for p in waiting[:6]]]
    bot.send(int(link["chat_id"]), "\n".join(lines)[:3800], [*buttons, [{"text": "📝 Tunjuk draf", "callback_data": "a:draf"}]])
    return True
