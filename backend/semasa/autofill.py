"""Filling empty slots (Studio's nightly drafter, brought over 27 Sep 2026), OFF until Wan switches it on in Settings.

FACTS FIRST (Wan, 22 Nov 2026: "after this all content is based on facts as priority rather isu semasa, I will create post isu
semasa from Hermes nous ... prioritize announcement make by regulators or government so people/viewers alert"). This reverses his
9 Nov rule that put newspaper headlines first. Now an empty slot is filled, in this order, from: (1) an ANNOUNCEMENT by a
regulator or the government (the regulator feed: a recall, a ban, a warning, a circular, a notice), newest first; (2) the other
regulator notices; (3) official publications and guidelines (papers, the websites Wan lists, MYRA's findings, his OneDrive angle
bank). The newspaper headline (isu semasa) is OFF by default (`settings.autofill.news` brings it back), and so is every social
row (Reddit, YouTube, Threads, Facebook, Instagram, experts): Hermes supplies isu semasa through the import route, and Wan can
still make an idea of any news item or social post by hand. A gap with no official item is left a gap.

Semasa's rule so far is that no idea is written without Wan's click. This step keeps that rule while it is off, which is
how it ships (supabase/022 seeds settings "autofill" with enabled false). Switched on, each worker run looks at the next
`days_ahead` days, finds positions no post holds and no waiting idea is already written for, and writes an idea FOR that
position from the Regulatory and Latest publication feed (semasa_watch): an item the writer judged relevant, that Wan
did not hide, that no idea has used, and, for ws.regulab, whose domain the rota gives that day. The ideas step then
writes the draft in the same run. Everything stays a DRAFT: nothing here approves, schedules or posts, and the publisher
is still a dry run. A gap with no fitting item is left a gap and said so, never filled with something off-rota.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from itertools import groupby
from typing import Any
from urllib.parse import urlparse

from . import buffer_queue, db, evergreen, guidelines, history, house_cycle, idea_failures, irsyad, reject_memory, slotplan
from .ideas import ANY_DAY_DOMAINS, FAQ_SOURCE, MYT
from .log import get_logger

log = get_logger("semasa.autofill")

WATCH = "semasa_watch"
FRESH_DAYS = 21                 # an item older than this is not news any more
FATWA_DAYS = 360                # a fatwa is guidance, not news (Wan, 30 Nov 2026: "untuk fatwa, jadikan 360")
# THE EXPERTS FEED ws.regulab TOO (Wan, 30 Nov 2026: "buka domain lain macam halal dan makanan dan kosmetik dari expert"). An
# expert's post is what a knowledgeable person says, not an instrument: it ranks after every official item, is flagged unofficial
# for Wan to review at approval, and the writer relates it to a rule. Only a category that is a ws.regulab subject is read, and
# never a post the sweep judged off the niche. There is no food expert; makanan comes from the official feed.
EXPERT = "expert"
EXPERT_DOMAIN = {"halal": "halal_my", "cosmetic_science": "kosmetik"}
EXPERT_ROWS = 60                # the newest rows of each category read a run
# TOPICS NEVER WRITTEN FROM (Wan, 30 Nov 2026: "isu semasa jangan letak pasal kerajaan minyak masak"). Eight ws.regulab posts were
# rejected that day, most of them cooking-oil subsidy stories (eCOSS, KPDN, the PAC). A headline, a notice or a post whose title
# or summary holds one of these words is no candidate, whatever its section; `settings.autofill.blocked_topics` replaces the list
# ([] = none). Whole words, any case.
BLOCKED_TOPICS = ("minyak masak", "cooking oil", "ecoss")
# NEWS THAT IS NOT THIS BRAND'S SUBJECT BUT IS ALLOWED (Wan, 30 Nov 2026: "isu semasa pasal ekonomi, bencana alam, sukan boleh").
# These headlines are OPEN: they pass the ws.regulab-only list and the rota's domains (they have no domain), rank after every
# official item like any headline, and are written as a plain, neutral update with no rule forced onto them.
OPEN_CATEGORIES = ("ekonomi", "alam_sekitar", "sukan")
MAX_DAYS, MAX_PER_RUN = 7, 5
MAX_UNTIL_DAYS = 45    # how far `fill_until` may reach


def until_days(value: Any, now: datetime | None = None) -> int:
    """`autofill.fill_until` = "2027-01-01" (Wan, 5 Dec 2026: "try penuhkan slot sampai 1 jan 2027"): the gap pass looks as far as
    that date, counted from today in Malaysia, instead of `days_ahead` (which is capped at a week, so once those days were full
    no draft was written and nothing reached Telegram). 0 when it is unset, unreadable or already past: `days_ahead` rules
    again by itself the day after. Never further than MAX_UNTIL_DAYS."""
    try:
        end = datetime.strptime(str(value or "").strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return 0
    today = ((now or datetime.now(UTC)) + timedelta(hours=8)).date()
    return max(0, min(MAX_UNTIL_DAYS, (end - today).days + 1))
# A FLOOR OF DRAFTS (Wan, 25 Nov 2026: "make sure every hours ada at least 2 draft post, ambil dari guideline/new circular dulu
# if no idea relevant"). The gap pass above only looks `days_ahead` days out, so once the next few days are full (or Wan has
# approved everything waiting) nothing new is written and the Drafts counter reads 0 until a slot opens. The worker runs every
# 15 minutes, so after the gap pass each run counts what is WAITING for Wan (drafts not yet approved, plus ideas already being
# written into drafts) and, when that is under `min_drafts`, writes the difference for the next free positions, looking as far
# as `floor_days` ahead. What it writes from: a guideline or a new circular from the regulator feed first (the "updated
# circular/guideline" pattern LinkedIn already ranks first), then the rest of the official items in the usual order. It never
# invents: with nothing fitting, the run says it is short and writes nothing.
MIN_DRAFTS, MAX_MIN_DRAFTS = 2, 10
FLOOR_DAYS, MAX_FLOOR_DAYS = 14, 30
# A PAPER A WEEK ON LINKEDIN (Wan, 27 Nov 2026: "any post related to new publication research only out 1 a week, more to
# guideline or others"). Autofill writes at most `linkedin_papers_per_week` (default 1, 0 = none) research-paper ideas for
# LinkedIn in any one week (Monday to Sunday, Malaysia time), counting the LinkedIn posts of that week already written about a
# paper (angle F, not rejected) and the ideas still being written, so the rest of the week goes to guidelines, circulars and
# official pages. Wan's own ideas are never counted out: he can still write a paper post by hand.
PAPERS_PER_WEEK = 1
# FOCUS TOPICS (Wan, 25 Nov 2026: "for draft post, add more on DRGD, FAQ, FSQD"). One draft in every FOCUS_EVERY (default 3) is
# drawn from these topics when something fitting exists: DRGD (NPRA's Drug Registration Guidance Document and drug registration),
# FSQD (the Food Safety and Quality Division: the Food Act and Regulations, food labelling) and FAQ (the answers Wan keeps in his
# FAQ bank, each with its instrument). The rota, the facts-first order and every other rule still apply: this only decides which
# fitting item a position takes, and a position with no fitting focus item takes the ordinary pick. `settings.autofill.focus`
# lists the topics ([] = off) and `focus_every` the share (3 = one in three).
FOCUS_TOPICS = ("drgd", "fsqd", "faq")
FOCUS_EVERY, MAX_FOCUS_EVERY = 3, 10
FOCUS_WINDOW = 6                # how many of the latest auto-written ideas the share is read from
FAQS = "semasa_faqs"
FAQ_DOMAIN = {"halal": "halal_my", "skincare": "kosmetik", "kosmetik": "kosmetik", "makanan": "makanan",
              "farmaseutikal": "farmaseutikal"}               # web/src/lib/brand.js FAQ_CATEGORY_TO_DOMAIN
FAQ_POOL = 1000                 # the FAQ rows read a run: the whole bank (924 ready on 25 Dec 2026)
# UNOFFICIAL SOURCES (Wan, 26 Nov 2026: "maybe can include unofficial, my side will review at final before approval"). The feed's
# community rows (what people are saying on Threads, Facebook, Instagram, YouTube and Reddit) and the newspaper headlines may
# fill a ws.regulab position AFTER every official item, so the drafts floor never runs dry; nothing is posted without his
# approval, which is where he reviews them. Experts are left out: their rows carry no domain and the registered category is AI,
# not this brand's field. LinkedIn keeps its own rule (facts from a guideline or an official site, Wan 20 Nov 2026).
UNOFFICIAL_SECTIONS = ("threads", "facebook", "instagram", "youtube", "reddit")
UNOFFICIAL_ROWS = 150
WATCH_WINDOW = 500              # the newest fresh feed rows read a run (official sections only, unless headlines are on)


def watch_domains() -> tuple[str, ...]:
    from .watch import DOMAINS
    return tuple(d for d in DOMAINS if d != "lain")


def config(settings: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    raw = settings.get("autofill") if isinstance(settings.get("autofill"), dict) else {}
    on = raw.get("enabled") is True
    if not on and raw.get("enabled_from"):
        # the same self-opening switch as publishing (supabase/023): autofill starts the night Studio's drafter stops
        try:
            at = datetime.fromisoformat(str(raw["enabled_from"]).replace("Z", "+00:00"))
            on = at.tzinfo is not None and (now or datetime.now(UTC)) >= at
        except ValueError:
            on = False
    days = max(1, min(MAX_DAYS, int(raw.get("days_ahead") or 3)))
    days = max(days, until_days(raw.get("fill_until"), now))
    per = max(1, min(MAX_PER_RUN, int(raw.get("per_run") or 2)))
    streams = [s for s in (raw.get("streams") or ["regulab", "linkedin"]) if s in ("regulab", "linkedin")]
    # the floor of waiting drafts: `min_drafts` 0 switches it off; the search reaches `floor_days` (never fewer than days_ahead)
    try:
        floor = max(0, min(MAX_MIN_DRAFTS, int(raw["min_drafts"]))) if "min_drafts" in raw else MIN_DRAFTS
    except (TypeError, ValueError):
        floor = MIN_DRAFTS
    try:
        reach = max(days, min(MAX_FLOOR_DAYS, int(raw.get("floor_days") or FLOOR_DAYS)))
    except (TypeError, ValueError):
        reach = max(days, FLOOR_DAYS)
    focus = [t for t in (raw["focus"] if isinstance(raw.get("focus"), list) else FOCUS_TOPICS) if t in FOCUS_TOPICS]
    try:
        every = max(2, min(MAX_FOCUS_EVERY, int(raw.get("focus_every") or FOCUS_EVERY)))
    except (TypeError, ValueError):
        every = FOCUS_EVERY
    # ws.regulab writes ONLY these domains when the list is set (Wan, 26 Nov 2026: stop ws.regulab research, but "buatkan
    # autofill" for fatwa): ["fatwa"] = fatwa and nothing else. [] / absent = every domain the rota gives that day, as before.
    only = [d for d in (raw["regulab_only"] if isinstance(raw.get("regulab_only"), list) else []) if d in watch_domains()]
    try:
        papers = max(0, min(7, int(raw["linkedin_papers_per_week"]))) if "linkedin_papers_per_week" in raw else PAPERS_PER_WEEK
    except (TypeError, ValueError):
        papers = PAPERS_PER_WEEK
    topics = raw.get("blocked_topics")
    blocked = tuple(str(t).strip().lower() for t in topics if str(t).strip()) if isinstance(topics, list) else BLOCKED_TOPICS
    pd = raw.get("paper_domains")
    papers_in = tuple(str(d).strip() for d in pd if str(d).strip()) if isinstance(pd, list) else PAPER_DOMAINS
    hosts = raw.get("blocked_exempt_hosts")
    exempt = tuple(str(h).strip().lower() for h in hosts if str(h).strip()) if isinstance(hosts, list) else BLOCK_EXEMPT_HOSTS
    return {"enabled": on, "days_ahead": days, "blocked": blocked, "blocked_exempt": exempt, "paper_domains": papers_in,
            "history": raw.get("history") is not False, "evergreen": raw.get("evergreen") is not False, "per_run": per,
            "streams": streams, "focus": focus, "focus_every": every,
            "regulab_only": only, "linkedin_papers": papers,
            "unofficial": raw.get("unofficial") is not False,      # on unless Wan switches it off (26 Nov 2026)
            "news": raw.get("news") is True,              # the newspaper headline (isu semasa) is OFF unless Wan turns it on
            "min_drafts": floor, "floor_days": reach,
            # a video slot is Hermes's (Wan, 14 Dec 2026: "video akan lalui hermes nous terus ke zernio"): `films` false and
            # auto-fill writes no waiting Motion film for 08:00 and 21:00, and no draft goes there either
            "films": raw.get("films") is not False}


class PaperQuota:
    """How many research-paper posts LinkedIn may still take in each week, from what the store already holds."""

    def __init__(self, per_week: int, load: dict[str, int] | None = None):
        self.per_week, self.load = per_week, dict(load or {})

    @staticmethod
    def week(day: str) -> str:
        d = datetime.fromisoformat(day).date() if "T" in day else datetime.strptime(day[:10], "%Y-%m-%d").date()
        return (d - timedelta(days=d.weekday())).isoformat()              # the Monday of that week

    def ok(self, day: str) -> bool:
        return self.load.get(self.week(day), 0) < self.per_week

    def take(self, day: str) -> None:
        self.load[self.week(day)] = self.load.get(self.week(day), 0) + 1

    @classmethod
    def read(cls, store: Any, per_week: int, now: datetime | None = None) -> PaperQuota:
        """The weeks' load: LinkedIn posts about a paper (angle F) not rejected, plus LinkedIn ideas about one still waiting to be
        written. Never raises: a read that fails counts the CURRENT quota as full, so a failed read can never flood the week."""
        load: dict[str, int] = {}
        today = ((now or datetime.now(UTC)) + MYT).date()
        since = (today - timedelta(days=today.weekday())).isoformat()
        try:
            posts = (store.table(db.POSTS).select("date,angle,status").eq("stream", "linkedin").eq("angle", "F")
                     .gte("date", since).neq("status", "rejected").execute().data or [])
            ideas = (store.table(db.IDEAS).select("angle,brief,status").eq("stream", "linkedin").eq("angle", "F")
                     .in_("status", ["new", "working"]).execute().data or [])
        except Exception as exc:  # noqa: BLE001
            log.info("paper quota not read (%s)", str(exc)[:120])
            return cls(0, {})
        for r in posts:
            if r.get("date"):
                load[cls.week(str(r["date"]))] = load.get(cls.week(str(r["date"])), 0) + 1
        for r in ideas:
            pos = (r.get("brief") or {}).get("position") if isinstance(r.get("brief"), dict) else None
            if isinstance(pos, dict) and pos.get("date"):
                load[cls.week(str(pos["date"]))] = load.get(cls.week(str(pos["date"])), 0) + 1
        return cls(per_week, load)


def gaps(stream: str, brand: dict[str, Any], taken: set[tuple[str, str]], days: int,
         now: datetime | None = None) -> list[tuple[str, str, list[str] | None]]:
    """(date, slot, the rota's domains that day) for every free position from tomorrow, Malaysia time. Today is left
    alone: a draft written now still needs Wan to read and approve it before its slot."""
    cfg = brand.get(stream) or {}
    today = ((now or datetime.now(UTC)) + MYT).date()
    out = []
    for i in range(1, days + 1):
        d = today + timedelta(days=i)
        dow = (d.weekday() + 1) % 7
        allow = None
        if stream == "regulab":
            allow = (cfg.get("schedule") or {}).get(str(dow))
            if isinstance(allow, str):
                allow = [allow]
            if allow is not None and not allow:
                continue                                       # a no-posting day
        else:
            ds = cfg.get("days")
            if ds and dow not in ds:
                continue
        day = d.isoformat()
        out += [(day, s, allow) for s in slotplan.slots_on(brand, stream, day) if (day, s) not in taken]
    return out


def held(store: Any, stream: str, now: datetime | None = None) -> set[tuple[str, str]]:
    """Positions a post already holds (a rejected one holds nothing), read on the same clock as the gaps."""
    today = ((now or datetime.now(UTC)) + MYT).date().isoformat()
    rows = (store.table(db.POSTS).select("date,slot,status").eq("stream", stream).gte("date", today)
            .neq("status", "rejected").execute().data or [])
    return {(str(r["date"]), r["slot"]) for r in rows if r.get("date") and r.get("slot")}


SLOT_FORMATS = ("video", "carousel", "poster", "single", "comic", "comic_carousel")      # comic: four panels (6 Dec 2026)
# comic_carousel (Wan, 7 Dec 2026): a carousel whose first page after the cover is a comic; a comic that cannot be drawn
# leaves the ordinary carousel standing
MOTIONS = "semasa_motions"


def auto_format(fmt: str) -> str:
    """What an auto-filled post becomes: a slot with no format is a carousel, drawn with the worker's illustrations (Wan, 23 Nov
    2026: "all post must auto appear carousel ... only if I choose single card"); only a slot Wan set to single is one 4:5 card
    (drawn in the poster looks). video, carousel and poster pass through."""
    return {"": "carousel", "single": "poster"}.get(fmt, fmt)


def slot_format(brand: dict[str, Any], stream: str, slot: str) -> str:
    """What the rota says this slot carries (Wan, 10 Nov 2026: "6 times a day, 2 motions, 2 carousel, 2 single card"):
    settings brand.<stream>.slot_formats = {"08:00": "video", ...}. "" when the slot has no format: the writer chooses."""
    raw = (brand.get(stream) or {}).get("slot_formats")
    fmt = str((raw or {}).get(slot) or "") if isinstance(raw, dict) else ""
    fmt = fmt if fmt in SLOT_FORMATS else ""
    # Wan, 11 Nov 2026: "for linkedn, no need to do motion, only carousel or single card":
    # a LinkedIn slot set to video is a single card
    return "single" if stream == "linkedin" and fmt == "video" else fmt


def film_positions(store: Any, stream: str) -> set[tuple[str, str]]:
    """Positions a Motion film was already asked for and has not been queued to a post yet: never two films for one slot.
    A film that failed or that Wan deleted holds nothing."""
    try:
        rows = (store.table(MOTIONS).select("stream,status,options,queued_post_id").is_("queued_post_id", "null")
                .in_("status", ["waiting", "pending", "working", "done"]).execute().data or [])
    except Exception as exc:  # noqa: BLE001 - the Motion table unreadable only means no film holds a slot
        log.info("film positions not read (%s)", str(exc)[:120])
        return set()
    out = set()
    for r in rows:
        pos = (r.get("options") or {}).get("position") if isinstance(r.get("options"), dict) else None
        if (r.get("stream") or "regulab") == stream and isinstance(pos, dict) and pos.get("date") and pos.get("slot"):
            out.add((str(pos["date"]), str(pos["slot"])))
    return out


def film_row(item: dict[str, Any], stream: str, date: str, slot: str) -> dict[str, Any]:
    """A Motion film WAITING in the queue for a video slot. Nothing is made until Wan taps Start and approves its
    storyboard (supabase/071), and the finished film reaches the slot only when he queues it."""
    words = " ".join(x for x in (str(item.get("title") or "").strip(),
                                 str(item.get("summary") or item.get("why") or "").strip()) if x)
    return {"brief": words[:1900], "source_url": item.get("url") or "", "stream": stream,
            "language": "en" if stream == "linkedin" else "bm",
            "resolution": "square" if stream == "linkedin" else "portrait", "status": "waiting",
            "options": {"via": "autofill", "position": {"date": date, "slot": slot},
                        "story": str(item.get("title") or "")[:300]}}


def asked_for(store: Any, stream: str) -> set[tuple[str, str]]:
    """Positions a waiting idea is already being written for: never two ideas for one slot."""
    rows = (store.table(db.IDEAS).select("stream,status,brief").in_("status", ["new", "working"]).execute().data or [])
    out = set()
    for r in rows:
        pos = (r.get("brief") or {}).get("position") if isinstance(r.get("brief"), dict) else None
        if (r.get("stream") or "regulab") == stream and isinstance(pos, dict) and pos.get("date") and pos.get("slot"):
            out.add((str(pos["date"]), str(pos["slot"])))
    return out


SELECT = "id,section,source,kind,title,url,summary,why,domain,raw,published_at,created_at,country"

# Newspaper issues (isu semasa): used to come FIRST (Wan, 9 Nov 2026: "masukkan isu semasa sebagai prioriti idea dari surat khabar
# dan relatekan dengan regulatori kalau boleh"). Reversed on 22 Nov 2026 (facts first): they are OFF for auto-fill unless
# `settings.autofill.news` is true, and then they rank AFTER every official item. The scraper keeps a headline 48 hours; politics,
# crime, sport and the like are not this brand's business, so only the regulatory-adjacent categories qualify, and a headline that
# names a regulator or an instrument ranks above the rest of them.
TRENDS = "isu_semasa_trends"
NEWS_HOURS = 48
NEWS_CATEGORIES = ("kosmetik", "halal", "makanan", "farmaseutikal", "kesihatan")
NEWS_DOMAIN = {"kosmetik": "kosmetik", "halal": "halal_my", "makanan": "makanan", "farmaseutikal": "farmaseutikal",
               "kesihatan": "farmaseutikal"}
REGULATORY = (
    "npra", "kkm", "bkkm", "jakim", "jawi", "fsqd", "kpdn", "moh", "kementerian kesihatan", "akta", "peraturan", "garis panduan",
    "notifikasi", "pendaftaran", "sijil", "pensijilan", "penguatkuasaan", "tarik balik", "recall", "diharamkan", "larangan",
    "dilarang", "label", "pelabelan", "halal", "bahan terlarang", "racun berjadual", "hidrokuinon", "merkuri", "tretinoin",
    "steroid", "sibutramin", "pendedahan", "amaran", "ecosmetic", "quest3", "mesti dikawal", "poison", "regulation", "ban",
    "warning", "licence", "license")


def regulatory_link(item: dict[str, Any]) -> bool:
    """True when the headline or summary names a regulator, an instrument or an enforcement step: the stories that can honestly be
    tied to a rule. Words, not a guess about popularity."""
    text = f" {item.get('title') or ''} {item.get('summary') or ''} ".lower()
    return any(w in text for w in REGULATORY)


def story_key(title: Any) -> str:
    """One story under any link: the headline lowered, the " - Paper" tail of a Google News title cut off, letters and digits
    only. The same story reaches the feed as a Google News link and as the paper's own link (the two LinkedIn ideas for 13 Nov
    were both "Jakim investigating The Weeknd's concerts"), and the link is all the used-check compared."""
    text = str(title or "").lower().strip()
    text = re.sub(r"\s+[-|\u2013\u2014]\s+[^-|\u2013\u2014]{2,40}$", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# Words that name no event: dropped before two headlines are compared.
_STOP = frozenset("""yang untuk dengan adalah tidak ini itu dan atau dari dalam kepada oleh akan telah sudah baru lebih juga kata
bagi serta bahawa ialah satu kesan bernilai ahli selepas sebelum kini lagi pula the and for with from after before over new says
said about into has have was were that this their its are will not paper news hook""".split())


def story_tokens(key: str) -> frozenset[str]:
    """The words that identify an event in a story key: stop words out, a "di-" passive taken off ("disita" is "sita"), words of
    three letters or more, and any number."""
    out = set()
    for w in str(key or "").split():
        if w in _STOP:
            continue
        if w.startswith("di") and len(w) >= 6:
            w = w[2:]
        if len(w) >= 3 or w.isdigit():
            out.add(w)
    return frozenset(out)


def same_event(a: frozenset[str], b: frozenset[str]) -> bool:
    """Two headlines that are one event told in different words (Wan, 9 Nov 2026: the same halal-certificate seizure arrived as
    "Sijil halal meragukan, AKPS sita daging kerbau...", "Kesan sijil halal meragukan..." and "Sijil halal tidak sepadan dengan
    permit, daging kerbau dari India disita", and the exact-headline check let all three through). At least three identifying
    words in common AND at least 60% of the shorter headline's words: two stories that only share a regulator and a food do
    not match."""
    shared = len(a & b)
    return shared >= 3 and shared / min(len(a), len(b)) >= 0.6


# Names that say little about WHICH event: the regulators, the country, the weekdays and months, and the bodies and words that
# open every fatwa (30 Nov 2026: "Mufti", "Muzakarah", "Jawatankuasa Fatwa MKI", "Kali", "Islam" and "Muslim" are capitalised, so
# each counted as a NAME, and two different fatwas sharing one plus four filler words read as one story. Four of the seven fatwas
# waiting were dropped as "already written", and ws.regulab, limited to fatwa, wrote nothing for four days).
_COMMON_NAMES = frozenset("""malaysia malaysian kementerian kesihatan kkm npra bkkm jakim fsqd kpdn moh jabatan agensi kerajaan
selangor johor perak kedah kelantan terengganu pahang sabah sarawak penang perlis melaka negeri sembilan putrajaya kuala lumpur
isnin selasa rabu khamis jumaat sabtu ahad januari februari mac april mei jun julai ogos september oktober november disember
bernama utusan harian sinar berita astro awani star
mufti muzakarah jawatankuasa fatwa mki majlis islam muslim muslimah irsyad pejabat wilayah persekutuan kebangsaan shafie syafie
mazhab kali siri bilangan""".split())
_WORD = re.compile(r"RM\s?\d[\d,.]*|[A-Za-z][A-Za-z0-9&-]+")


def story_profile(title: Any, summary: Any = "") -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """(title words, title+summary words, names) of a story. A NAME is what actually identifies an event: a company or place
    written with a capital that is not a sentence's first word, an acronym, or an amount (RM413,728). Names are the same
    words story_tokens keeps, found from the original case, which story_key has already thrown away."""
    title_words = story_tokens(story_key(title))
    all_words = set(title_words)
    names: set[str] = set()
    firsts: dict[str, int] = {}
    for part, text in enumerate((str(title or ""), str(summary or ""))):
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            for i, w in enumerate(_WORD.findall(sentence)):
                low = re.sub(r"[^a-z0-9]", "", w.lower())
                if not low or low in _STOP:
                    continue
                if part == 1:
                    all_words.add(low)
                if low in _COMMON_NAMES or len(low) < 3:
                    continue
                if not (w.startswith("RM") or (w[0].isupper() and len(w) >= 4)
                        or (sum(c.isupper() for c in w) >= 2 and len(w) >= 3)):
                    continue
                if i == 0:
                    firsts[low] = firsts.get(low, 0) + 1
                else:
                    names.add(low)
    # a sentence's first word is capitalised by grammar, so it is a name only when it opens more than one sentence (a company
    # that opens the headline and the summary as well)
    names |= {w for w, n in firsts.items() if n >= 2}
    return title_words, frozenset(all_words), frozenset(names)


def same_story_profile(a: tuple[frozenset[str], ...], b: tuple[frozenset[str], ...]) -> bool:
    """Same event by words, with names weighing more (Wan, 9 Nov 2026): the title rule (same_event), or a NAME in common (a
    company, a place, an amount) plus three more words from the headline and summary together. A company that appears in two
    different stories shares few other words, so a name alone never decides it."""
    if same_event(a[0], b[0]):
        return True
    return bool(a[2] & b[2]) and len(a[1] & b[1]) >= 4


# AN OFFICIAL ITEM IS IDENTIFIED BY ITS ADDRESS AND ITS TITLE, NOT BY THE NAMES IT SHARES (12 Dec 2026). The name-weighted
# comparison was made for the NEWS, where one event arrives under several headlines. Applied to a regulator's feed it read every
# FSA recall as the Pladis recall ("FSA" plus "recalls because of undeclared ... allergy"), every Bayan Linnas as one fatwa
# ("Linnas" plus four words) and most of Wan's own OneDrive questions as already written: 105 of the 106 unused items in the
# four ws.regulab domains were dropped, and autofill wrote nothing for 58 empty slots. These sections keep the title rule
# (same_event) and the used-link check; a headline seen twice is still one story. MYRA's rows are log fragments, not headlines,
# and keep the full comparison.
BY_ADDRESS = ("regulatory", "publication", "website", "folder", "faq")
# A QUESTION IS NOT A NEWS STORY (25 Dec 2026). Wan's halal answers all name MyHalal, SPHM and Sijil, so the name-weighted
# comparison let 11 of the 201 halal answers it read through and the pool said "FAQ 0" on every run. A question of the FAQ bank or
# of OneDrive lends its names to no comparison either: with the bank in the pool, every halal post from Threads would match one.
QUESTION_SECTIONS = ("faq", "folder")


def is_question_idea(row: dict[str, Any]) -> bool:
    """An idea made from the FAQ bank or from a question in OneDrive."""
    brief = row.get("brief") if isinstance(row.get("brief"), dict) else {}
    return bool(brief.get("faq_id")) or str(row.get("source_url") or "").startswith(("faq://", "onedrive://"))


_UPDATE_TAIL = re.compile(r"[-_/]?update[-_]?\d+/?$", re.I)


def alert_of(url: Any) -> str:
    """One alert under all its updates: a regulator republishes a recall as ".../fsa-aa-54-2026-update-1" and "-update-2", each
    with its own headline ("Update 2 - Healthy Fit recalls ..."), and the three are one story."""
    return _UPDATE_TAIL.sub("", str(url or "").strip())


def one_per_story(rows: list[dict[str, Any]], spent_stories: set[str] | None = None,
                  spent_profiles: list[tuple[frozenset[str], ...]] | None = None,
                  spent_urls: set[str] | None = None) -> list[dict[str, Any]]:
    """Each story once: the first of its rows wins, a row with the paper's own link is preferred to a Google News redirect (the
    writer can read the article behind it), and a story an idea already used is dropped whatever its link or its wording.
    `spent_profiles` (used_profiles) adds the name-weighted comparison, with the summary, to the title one."""
    spent = set(spent_stories or ())
    spent_tokens = [story_tokens(k) for k in spent]
    spent_profiles = list(spent_profiles or [])
    spent_alerts = {alert_of(u) for u in (spent_urls or ()) if u}
    best: dict[str, dict[str, Any]] = {}
    profiles: dict[str, tuple[frozenset[str], ...]] = {}
    order: list[str] = []
    questions: set[str] = set()                            # keys compared by title only, whichever row asks
    for r in rows:
        key = story_key(r.get("title"))
        if r.get("section") == "deadline":
            key = str(r.get("url"))                        # each lead of a countdown is its own item, by its address
        if not key or key in spent:
            continue
        if guidelines.by_scheme(r.get("url")) or r.get("section") == "deadline":
            # A SECTION OF A GUIDELINE IS NOT A NEWS STORY (5 Dec 2026). Every DRGD section names NPRA, QUEST and the PRH and
            # shares hundreds of words with the next one, so the name-weighted comparison read all of them as ONE story: one
            # guideline post, then the rest of the bank "already written" for 14 days. Its address is its identity (the used
            # check on the link, above this function, already drops a section an idea has taken).
            if key not in best:
                best[key], profiles[key] = r, (frozenset(), frozenset(), frozenset())
                order.append(key)
            continue
        prof = story_profile(r.get("title"), r.get("summary"))
        official = r.get("section") in BY_ADDRESS
        if official:
            alert = alert_of(r.get("url"))
            if alert in spent_alerts:
                continue                                   # an update of an alert already written, or already in this batch
            spent_alerts.add(alert)
        if key not in best and (any(same_event(prof[0], t) for t in spent_tokens)
                                or (not official and any(same_story_profile(prof, q) for q in spent_profiles))):
            continue                                       # the same event under another headline, already written up
        twin = key if key in best else next(
            (k for k in order if (same_event(prof[0], profiles[k][0]) if official or k in questions
                                  else same_story_profile(prof, profiles[k]))), None)
        if twin is None:
            best[key], profiles[key] = r, prof
            if r.get("section") in QUESTION_SECTIONS:
                questions.add(key)
            order.append(key)
        elif "news.google.com" in str(best[twin].get("url")) and "news.google.com" not in str(r.get("url")):
            best[twin] = r
    return [best[k] for k in order]


def used_profiles(store: Any, days: int = 14, now: datetime | None = None) -> list[tuple[frozenset[str], ...]]:
    """The name-weighted profiles (title and summary) of the ideas made lately. Never raises."""
    since = ((now or datetime.now(UTC)) - timedelta(days=days)).isoformat()
    try:
        rows = (store.table(db.IDEAS).select("source_title,source_summary,source_url,brief").gte("created_at", since).limit(1000)
                .execute().data or [])
        # an idea written from a guideline section holds 3,000 characters of the regulator's own words: counted as a "story" it
        # would make every notice from that regulator look already written (a name in common plus four words)
        rows = [r for r in rows if not guidelines.by_scheme(r.get("source_url")) and not is_question_idea(r)]
    except Exception as exc:  # noqa: BLE001
        log.info("used profiles not read: %s", str(exc)[:100])
        return []
    return [p for p in (story_profile(r.get("source_title"), r.get("source_summary")) for r in rows) if p[0]]


def used_stories(store: Any, days: int = 14, now: datetime | None = None) -> set[str]:
    """Story keys of the ideas made lately: a headline already written up under another link is not written again.
    Never raises."""
    since = ((now or datetime.now(UTC)) - timedelta(days=days)).isoformat()
    try:
        rows = (store.table(db.IDEAS).select("source_title,source_url").gte("created_at", since).limit(1000).execute().data or [])
    except Exception as exc:  # noqa: BLE001
        log.info("used stories not read: %s", str(exc)[:100])
        return set()
    titles = [r.get("source_title") for r in rows if not guidelines.by_scheme(r.get("source_url"))]
    try:      # a story a film was asked for is used too, so the same headline is not also written as a post
        films = store.table(MOTIONS).select("options").gte("created_at", since).limit(500).execute().data or []
        titles += [(f.get("options") or {}).get("story") for f in films if isinstance(f.get("options"), dict)]
    except Exception as exc:  # noqa: BLE001
        log.info("film stories not read: %s", str(exc)[:100])
    return {k for k in (story_key(t) for t in titles) if k}


def is_open(item: dict[str, Any]) -> bool:
    """An open item (a day's history fact, an economy, disaster or sports headline) is not held to the ws.regulab-only list or
    the rota's domains: Wan asked for these on purpose."""
    return bool(item.get("open"))


# AN OFFICIAL MALAYSIAN STATEMENT IS NOT BLOCKED BY A TOPIC (Wan, 14 Dec 2026: "switch on P1 groups", with "exempt official
# KKM/NPRA statements from the recall block"). Recalls were blocked to stop foreign food recalls (UK FSA) filling the feed; a
# KKM or NPRA statement that a product is withdrawn or cancelled is the "Kes sebenar" group itself. Items from these hosts skip
# the blocked-topic check; `settings.autofill.blocked_exempt_hosts` replaces the list ([] = no exemption).
BLOCK_EXEMPT_HOSTS = ("npra.gov.my", "moh.gov.my")

# A PAPER IS WRITTEN FROM ONLY FOR COSMETICS, AND IN PLAIN WORDS (Wan, 14 Dec 2026: "buang idea farmaseutikal paper, masukkan
# paper in layman untuk kosmetik saja"). With farmaseutikal switched on, eleven of eighteen new ideas were clinical papers on
# psoriasis and lupus biologics: nothing a small business acts on. A paper in any other domain is no candidate;
# `settings.autofill.paper_domains` replaces the list ([] = no papers at all).
PAPER_DOMAINS = ("kosmetik", "sains_kosmetik")


# KIRAAN DETIK (Wan, 14 Dec 2026: the P2 groups). A deadline Wan has verified at its source (settings.deadlines: id, title, date,
# domain, instrument, reference, source_url, quote, what, verified) is written as a countdown idea once in each lead window: the
# first run inside 180 days of it, again inside 90, 30 and 7. An entry that is not `verified` is never written: a date with no
# primary source is the one thing a post may not carry.
DEADLINES_KEY = "deadlines"
DEADLINE_LEADS = (365, 180, 90, 30, 7)


def deadline_candidates(store: Any, now: datetime | None = None) -> list[dict[str, Any]]:
    """The countdown items due now, one per deadline (its current lead window). Never raises."""
    try:
        rows = store.table(db.SETTINGS).select("value").eq("key", DEADLINES_KEY).execute().data or []
        entries = (rows[0].get("value") or {}).get("items") or [] if rows else []
    except Exception as exc:  # noqa: BLE001
        log.info("deadlines not read: %s", str(exc)[:100])
        return []
    today = ((now or datetime.now(UTC)) + MYT).date()
    out = []
    for e in entries:
        if not isinstance(e, dict) or e.get("verified") is not True or not e.get("source_url") or not e.get("id"):
            continue
        try:
            due = datetime.fromisoformat(str(e.get("date"))[:10]).date()
        except ValueError:
            continue
        left = (due - today).days
        lead = next((n for n in sorted(DEADLINE_LEADS) if left <= n), None)
        if left <= 0 or lead is None:
            continue
        summary = (f"{e.get('what') or ''}\n\nTarikh akhir: {due.isoformat()}. Instrumen: {e.get('instrument') or ''}"
                   f"{' (' + str(e['reference']) + ')' if e.get('reference') else ''}. Sumber: {e['source_url']}"
                   + (f"\nPetikan: \"{e['quote']}\"" if e.get("quote") else ""))
        out.append({"id": f"deadline:{e['id']}:{lead}", "section": "deadline", "source": e.get("instrument") or "Deadline",
                    "kind": "deadline", "title": str(e.get("title") or ""), "url": f"deadline://{e['id']}/{lead}",
                    "summary": summary, "why": None, "domain": e.get("domain"), "published_at": None,
                    "created_at": (now or datetime.now(UTC)).isoformat(), "country": e.get("country") or "MY",
                    "raw": {"deadline": {"date": due.isoformat(), "instrument": e.get("instrument"),
                                         "reference": e.get("reference"), "source_url": e["source_url"]}}})
    return out


def is_paper(item: dict[str, Any]) -> bool:
    url = str(item.get("url") or item.get("source_url") or "")
    return item.get("section") == "publication" or "pubmed.ncbi" in url or "doi.org/" in url


def exempt_host(url: Any, hosts: tuple[str, ...] | list[str]) -> bool:
    host = urlparse(str(url or "")).netloc.lower().split(":")[0]
    return bool(host) and any(host == h or host.endswith("." + h) for h in hosts)


def blocked_by(item: dict[str, Any], terms: tuple[str, ...] | list[str]) -> str | None:
    """The blocked topic an item's title or summary names (whole words, any case), else None."""
    text = f"{item.get('title') or ''} {item.get('summary') or ''}".lower()
    for t in terms:
        if t and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text):
            return t
    return None


def told_as_news(url: Any, brief: Any = None) -> bool:
    """True when this source arrives as NEWS, one event under several headlines: only then may a shared name and a few words make
    two of them one story. A page of a document, a question of the FAQ bank or OneDrive, a regulator's notice and a paper are
    each identified by their own address and title (BY_ADDRESS)."""
    brief = brief if isinstance(brief, dict) else {}
    if brief.get("source_priority") == "official" or brief.get("faq_id") or brief.get("paper_layman"):
        return False
    return str(url or "").startswith(("http://", "https://")) and not re.search(r"pubmed\.ncbi|doi\.org/|/doi/", str(url))


def rejected_stories(store: Any) -> list[tuple[str, str, str]]:
    """(title, summary, address) of the source of EVERY rejected post, all time (Wan, 30 Nov 2026: "related dengan post yang dah
    direject"). used_stories looks back 14 days; a story Wan rejected is never written again under another headline, however
    old. Never raises: a failed read is no memory, and the 14-day check still holds."""
    try:
        ids = [r["idea_id"] for r in (store.table(db.POSTS).select("idea_id").eq("status", "rejected").limit(3000).execute().data
                                      or []) if r.get("idea_id")]
        out: list[tuple[str, str, str]] = []
        for chunk in db._in_filter_chunks(sorted(set(ids))):
            rows = store.table(db.IDEAS).select("source_title,source_summary,source_url").in_("id", chunk).execute().data or []
            out += [tuple(str(r.get(k) or "") for k in ("source_title", "source_summary", "source_url")) for r in rows]
        out += [(str(m.get("title") or ""), str(m.get("summary") or ""), str(m.get("source_url") or ""))
                for m in reject_memory.remembered(store)]
        return [x for x in out if x[0]]
    except Exception as exc:  # noqa: BLE001
        log.info("rejected stories not read: %s", str(exc)[:100])
        return []


def doc_of(url: Any) -> str:
    """The document a guideline or DRGD source URL belongs to: "guide://drgd-app-22#a-p17" is "drgd-app-22". "" for any other."""
    u = str(url or "")
    return u.split("://", 1)[1].split("#", 1)[0] if guidelines.by_scheme(u) else ""


COMIC_STORY_PAGES = 2     # pages of the case study a comic_carousel slot tells from a guideline
REJECT_BLOCK = 2          # rejected pages after which a whole document is blocked (Wan, 8 Dec 2026: "2 kali ditolak")


def rejected_docs(store: Any) -> set[str]:
    """The documents Wan does not want written from any more (Wan, 8 Dec 2026: "block whole source for rejected posts", then
    "2 kali ditolak"). A document with REJECT_BLOCK of its pages rejected is blocked WHOLE: every other page of it is skipped,
    however it is headlined (the valproate guide, DRGD Appendix 22, was rejected on four different pages under four headlines),
    and however many pages of it he approved: a blocked document with approved pages is the cost of the rule, said when it was
    set (the KKM labelling guideline has ten rejected against forty-four approved or posted). `autofill.block_docs` adds
    documents and `autofill.unblock_docs` lifts them. Never raises: a failed read is no memory, and the per-story check
    still holds."""
    try:
        rows = (store.table(db.POSTS).select("idea_id,status").in_("status", ["rejected", "approved", "scheduled", "posted"])
                .limit(5000).execute().data or [])
        ids = sorted({r["idea_id"] for r in rows if r.get("idea_id")})
        url_of: dict[str, str] = {}
        for chunk in db._in_filter_chunks(ids):
            url_of.update({r["id"]: str(r.get("source_url") or "") for r in
                           (store.table(db.IDEAS).select("id,source_url").in_("id", chunk).execute().data or [])})
        bad: dict[str, int] = {}
        good: dict[str, int] = {}
        for r in rows:
            doc = doc_of(url_of.get(r.get("idea_id") or ""))
            if doc:
                tally = bad if r.get("status") == "rejected" else good
                tally[doc] = tally.get(doc, 0) + 1
        live = {r.get("idea_id") for r in rows}
        for m in reject_memory.remembered(store):              # rejected posts the purge has since deleted
            doc = doc_of(m.get("source_url"))
            if doc and m.get("idea_id") not in live:
                bad[doc] = bad.get(doc, 0) + 1
        out = {d for d, n in bad.items() if n >= REJECT_BLOCK}
        cfg = (store.table(db.SETTINGS).select("value").eq("key", "autofill").execute().data or [{}])[0].get("value") or {}
        out |= {str(d) for d in (cfg.get("block_docs") or [])}
        return out - {str(d) for d in (cfg.get("unblock_docs") or [])}
    except Exception as exc:  # noqa: BLE001
        log.info("rejected documents not read: %s", str(exc)[:100])
        return set()


def rejected_source_match(store: Any, idea: dict[str, Any]) -> str:
    """Why this idea must not become a draft because Wan already rejected the SAME thing, or "" (Wan, 9 Dec 2026: "add guard so
    no repeat draft appear once rejected"). The pool already filters what auto-fill picks; this is the check at the one place
    every draft is written, so it also stops an idea that was queued BEFORE the rejection, one made by a Telegram button, and
    one whose source reaches the feed under a new link. Three ways to be the same, in order: the same source address as the
    idea behind a rejected post; a page of a document with REJECT_BLOCK rejected pages (rejected_docs); the same story by
    headline words as any rejected post's source: names and words for two news stories (same_story_profile), the title alone when
    either is a FAQ, a paper or an official page (same_event), and the exact title for a chapter of a guideline. Never raises: a
    failed read is no memory."""
    try:
        url = str(idea.get("source_url") or "")
        rows = (store.table(db.POSTS).select("idea_id").eq("status", "rejected").limit(3000).execute().data or [])
        ids = sorted({r["idea_id"] for r in rows if r.get("idea_id")})
        if url:
            for chunk in db._in_filter_chunks(ids):
                if (store.table(db.IDEAS).select("id").in_("id", chunk).eq("source_url", url).limit(1).execute().data or []):
                    return "this source was already written and Wan rejected it"
            if any(m.get("source_url") == url and m.get("idea_id") != idea.get("id") for m in reject_memory.remembered(store)):
                return "this source was already written and Wan rejected it"
            doc = doc_of(url)
            if doc and doc in rejected_docs(store):
                return f"Wan rejected pages of this document ({doc})"
        mine = story_key(idea.get("source_title"))
        profile = story_profile(idea.get("source_title"), idea.get("source_summary"))
        news = told_as_news(url, idea.get("brief"))
        for title, summary, address in rejected_stories(store):
            key, other = story_key(title), story_profile(title, summary)
            # by names and a few words only when BOTH are news (25 Dec 2026): 61 chapters of JAKIM's halal manual were refused in
            # two nights as "the same story" as a rejected FAQ question, because both said JAKIM, sijil, halal and produk. A
            # guideline chapter shares its document's name with every other chapter, so only its address and its exact title count
            if guidelines.by_scheme(url):
                same = False
            elif news and told_as_news(address):
                same = same_story_profile(profile, other)
            else:
                same = same_event(profile[0], other[0])
            if (mine and key and mine == key) or (profile[0] and same):
                return f"Wan rejected the same story ({title[:80]})"
    except Exception as exc:  # noqa: BLE001
        log.info("rejected source check skipped: %s", str(exc)[:100])
    return ""


def news_candidates(store: Any, now: datetime | None = None) -> list[dict[str, Any]]:
    """Newspaper headlines from the last NEWS_HOURS in a regulatory-adjacent category that no idea has used, shaped like feed
    items. Never raises: no table yet, or a failed read, is no news and the feed still fills the gaps."""
    since = ((now or datetime.now(UTC)) - timedelta(hours=NEWS_HOURS)).isoformat()
    try:
        rows = (store.table(TRENDS).select("id,title,source,url,summary,category,published_at,created_at")
                .in_("category", [*NEWS_CATEGORIES, *OPEN_CATEGORIES]).gte("created_at", since).order("created_at", desc=True)
                .limit(120).execute().data or [])
        if not rows:
            return []
        spent: set[str] = set()
        for chunk in db._in_filter_chunks([r["url"] for r in rows]):
            spent |= {r.get("source_url") for r in (store.table(db.IDEAS).select("source_url").in_("source_url", chunk)
                                                    .execute().data or [])}
    except Exception as exc:  # noqa: BLE001
        log.info("news candidates skipped: %s", str(exc)[:100])
        return []
    out = []
    for r in rows:
        if r["url"] in spent:
            continue
        item = {"id": r["id"], "section": "news", "source": r.get("source"), "kind": "news", "title": r.get("title"),
                "url": r["url"], "summary": r.get("summary"), "why": None, "domain": NEWS_DOMAIN.get(r.get("category")),
                "raw": {}, "published_at": r.get("published_at"), "created_at": r.get("created_at"), "trend_id": r["id"]}
        item["regulatory_link"] = regulatory_link(item)
        if r.get("category") in OPEN_CATEGORIES:
            item["open"] = True
        out.append(item)
    return out


def usable_title(title: Any) -> bool:
    """A headline a writer can build on: it holds a word of three letters or more (never a bare number or a blank)."""
    return re.search(r"[^\W\d_]{3}", str(title or "")) is not None


# What each focus topic looks like: a regulator's own words, whole words only. DRGD and FSQD are also a DOMAIN: a
# drug-registration (farmaseutikal) or a food (makanan) item from an official section belongs to NPRA's or FSQD's field even
# when its title does not spell the acronym.
DRGD_RE = re.compile(r"\bDRGD\b|drug\s+registration\s+guidance|garis\s+panduan\s+pendaftaran\s+(?:ubat|produk)|"
                     r"drug\s+control\s+authority|pihak\s+berkuasa\s+kawalan\s+dadah|\bPBKD\b", re.I)
FSQD_RE = re.compile(r"\bFSQD\b|food\s+safety\s+and\s+quality|keselamatan\s+(?:dan\s+)?kualiti\s+makanan|food\s+act\s+1983|"
                     r"akta\s+makanan\s+1983|food\s+regulations\s+1985|peraturan-peraturan\s+makanan|\bFoSIM\b|\bMeSTI\b", re.I)
FOCUS_SECTIONS = ("regulatory", "website", "folder", "myra", "faq")


def topic_of(item: dict[str, Any]) -> str | None:
    """"faq", "drgd" or "fsqd" when the item belongs to one of Wan's focus topics (25 Nov 2026), else None."""
    if item.get("section") == "faq":
        return "faq"
    text = f"{item.get('title') or ''} {item.get('summary') or ''}"
    if DRGD_RE.search(text) or (item.get("domain") == "farmaseutikal" and item.get("section") in FOCUS_SECTIONS):
        return "drgd"
    if FSQD_RE.search(text) or (item.get("domain") == "makanan" and item.get("section") in FOCUS_SECTIONS):
        return "fsqd"
    return None


def faq_candidates(store: Any) -> list[dict[str, Any]]:
    """Wan's FAQ bank as feed-shaped items: a READY answer that was given (not an AI guess, not flagged for a check) with the
    instrument it rests on, in a category that has a domain, that no idea has used. Never raises: no table is no FAQ."""
    try:
        rows = (store.table(FAQS).select("id,category,question_bm,question_en,raw_question,answer_bm,answer_en,instrument,"
                                         "answer_source,needs_check,status,created_at")
                .eq("status", "ready").eq("needs_check", False).order("created_at", desc=True).limit(FAQ_POOL)
                .execute().data or [])
        used = store.table(db.IDEAS).select("source_title,brief").eq("source_name", FAQ_SOURCE).execute().data or []
    except Exception as exc:  # noqa: BLE001
        log.info("faq candidates skipped: %s", str(exc)[:100])
        return []
    spent_ids = {str((u.get("brief") or {}).get("faq_id")) for u in used if isinstance(u.get("brief"), dict)}
    spent_titles = {str(u.get("source_title") or "").strip().lower() for u in used}
    out = []
    for r in rows:
        domain = FAQ_DOMAIN.get(str(r.get("category") or ""))
        question = str(r.get("question_bm") or r.get("question_en") or r.get("raw_question") or "").strip()
        answer = str(r.get("answer_bm") or r.get("answer_en") or "").strip()
        instrument = str(r.get("instrument") or "").strip()
        if (not domain or r.get("answer_source") == "ai" or not usable_title(question) or len(answer) < 40
                or str(r["id"]) in spent_ids or question.lower() in spent_titles):
            continue
        # AN ANSWER WITH NO INSTRUMENT IS USED TOO (Wan, 14 Dec 2026: the halal FAQ bank is the halal source). 683 of the 684
        # ready halal answers name no instrument, so this read gave autofill nothing ("FAQ 0" on every run). It is written the
        # way the evergreen FAQ post already is: from the answer alone, citing only the body the answer names (ideas.py).
        has = len(instrument) >= 4
        out.append({"id": f"faq:{r['id']}", "section": "faq", "source": FAQ_SOURCE, "kind": "faq", "title": question,
                    "url": f"faq://{r['id']}", "summary": answer + (f"\n\nSumber: {instrument}" if has else ""), "why": None,
                    "domain": domain, "raw": {"faq_id": str(r["id"])}, "published_at": None, "created_at": r.get("created_at"),
                    "evergreen": evergreen.kind_of(question, answer) or "myth", "instrument_missing": not has})
    return out


class Focus:
    """Keeps one draft in every `every` on a focus topic, read from the latest auto-written ideas (brief.focus) so the share holds
    across runs. `prefer()` is what the next position should draw from (the topics, or None), `wrote()` records an idea."""

    def __init__(self, topics: list[str], every: int, recent: list[dict[str, Any]] | None = None) -> None:
        self.topics, self.every = set(topics), max(2, every)
        self.total = len(recent or [])
        self.focused = sum(1 for r in (recent or []) if isinstance((r.get("brief") or {}).get("focus"), str))

    def prefer(self) -> set[str] | None:
        return self.topics if self.topics and self.focused * self.every < self.total + 1 else None

    def wrote(self, item: dict[str, Any]) -> None:
        self.total += 1
        self.focused += int(topic_of(item) in self.topics)

    @classmethod
    def load(cls, store: Any, cfg: dict[str, Any]) -> Focus:
        recent: list[dict[str, Any]] = []
        if cfg.get("focus"):
            try:
                rows = (store.table(db.IDEAS).select("brief,created_at").order("created_at", desc=True).limit(60)
                        .execute().data or [])
                recent = [r for r in rows if isinstance(r.get("brief"), dict) and r["brief"].get("auto")][:FOCUS_WINDOW]
            except Exception as exc:  # noqa: BLE001
                log.info("focus share not read: %s", str(exc)[:100])
        return cls(cfg.get("focus") or [], int(cfg.get("focus_every") or FOCUS_EVERY), recent)


def expert_candidates(store: Any, since: str) -> list[dict[str, Any]]:
    """The halal and cosmetic-science experts' posts of the last FRESH_DAYS, each given the ws.regulab domain its category is
    about. A post the sweep judged off the niche is left out. Never raises: an unreadable feed is no experts."""
    out: list[dict[str, Any]] = []
    for category, domain in EXPERT_DOMAIN.items():
        try:
            rows = (store.table(WATCH).select(SELECT).eq("section", EXPERT).eq("raw->>category", category).eq("relevant", True)
                    .eq("dismissed", False).gte("created_at", since).order("created_at", desc=True).limit(EXPERT_ROWS)
                    .execute().data or [])
        except Exception as exc:  # noqa: BLE001
            log.info("experts (%s) not read: %s", category, str(exc)[:100])
            continue
        out += [{**r, "domain": domain} for r in rows if not (r.get("raw") or {}).get("off_niche")]
    return out


def candidates(store: Any, now: datetime | None = None, news: bool = False, faq: bool = False,
               unofficial: bool = False, blocked: tuple[str, ...] = BLOCKED_TOPICS,
               exempt: tuple[str, ...] = BLOCK_EXEMPT_HOSTS,
               paper_domains: tuple[str, ...] = PAPER_DOMAINS) -> list[dict[str, Any]]:
    """Feed items an idea has not used yet. A regulator's notice is fresh for FRESH_DAYS; the OneDrive angle bank is not news and
    has no age limit (its rows are written once, when a file is first read, and wait until they are used). Only OFFICIAL sections
    are read, and the newspaper headlines with them only when `news` is on (settings.autofill.news): facts first."""
    since = ((now or datetime.now(UTC)) - timedelta(days=FRESH_DAYS)).isoformat()
    # THE OFFICIAL SECTIONS ARE ASKED FOR BY NAME (26 Nov 2026). This read used to take the newest 200 rows of any section and
    # drop the unofficial ones afterwards, and Instagram, Threads and the experts add dozens of rows a sweep: by 26 Nov only 57 of
    # the 200 were official, the notices and papers behind them were out of reach, and the drafts floor found nothing to write
    # from for fifteen hours. Asking for the sections directly keeps every fresh official row in the window.
    query = (store.table(WATCH).select(SELECT).eq("relevant", True).eq("dismissed", False).gte("created_at", since)
             .neq("section", "folder"))
    if not news:
        query = query.in_("section", [x for x in OFFICIAL_SECTIONS if x != "folder"])
    rows = query.order("created_at", desc=True).limit(WATCH_WINDOW).execute().data or []
    bank = (store.table(WATCH).select(SELECT).eq("section", "folder").eq("relevant", True).eq("dismissed", False)
            .order("created_at", desc=True).limit(BANK_ROWS).execute().data or [])
    # a fatwa is read for a year, not three weeks: the state offices publish a few a month and it does not go stale
    fatwa_since = ((now or datetime.now(UTC)) - timedelta(days=FATWA_DAYS)).isoformat()
    seen_rows = {r.get("id") for r in rows}
    rows += [r for r in (store.table(WATCH).select(SELECT).eq("section", "regulatory").eq("domain", "fatwa").eq("relevant", True)
                         .eq("dismissed", False).gte("created_at", fatwa_since).lt("created_at", since)
                         .order("created_at", desc=True).limit(WATCH_WINDOW).execute().data or [])
             if r.get("id") not in seen_rows]
    if not news:
        rows = [r for r in rows if r.get("section") in OFFICIAL_SECTIONS]            # no Reddit, YouTube, Threads or expert post
    social: list[dict[str, Any]] = []
    if unofficial and not news:
        social = (store.table(WATCH).select(SELECT).eq("relevant", True).eq("dismissed", False).gte("created_at", since)
                  .in_("section", list(UNOFFICIAL_SECTIONS)).order("created_at", desc=True).limit(UNOFFICIAL_ROWS)
                  .execute().data or [])
    if unofficial and not news:
        social += expert_candidates(store, since)
    # THE NEWSPAPER (isu semasa) IS ONLY READ WHEN `news` IS TICKED (Wan, 1 Dec 2026: "buang isu semasa"). It used to come in with
    # every unofficial source, which is how the cooking-oil headlines reached the drafts Wan rejected on 30 Nov.
    rows = ((news_candidates(store, now) if news else []) + rows + bank + (faq_candidates(store) if faq else [])
            + social)
    # a row with no words to write from is no candidate: the OneDrive angle bank carried spreadsheet cells titled "40" and "0"
    # (25 Nov 2026), and the floor spent two of its first three ideas on them, each one failing "no fit" at the writer
    rows = [r for r in rows if usable_title(r.get("title"))
            and (exempt_host(r.get("url"), exempt) or not blocked_by(r, blocked))
            and (not is_paper(r) or r.get("domain") in paper_domains)]
    docs = rejected_docs(store)
    if docs:
        rows = [r for r in rows if doc_of(r.get("url")) not in docs]       # a document Wan rejects more than he approves
    # a row the writer already refused (no fit, or the same event) was deleted with its idea and is not picked again (26 Nov 2026)
    skip = idea_failures.skipped(store)
    if skip:
        rows = [r for r in rows if r.get("url") not in skip]
    rows = deadline_candidates(store, now) + rows      # a verified deadline in its window comes first
    if not rows:
        return []
    urls = [r["url"] for r in rows]
    spent: set[str] = set()
    alerts = sorted({alert_of(u) for u in urls if alert_of(u) != u} | {u for u in urls})
    for chunk in db._in_filter_chunks(alerts):
        spent |= {r.get("source_url") for r in (store.table(db.IDEAS).select("source_url").in_("source_url", chunk)
                                                .execute().data or [])}
    gone = rejected_stories(store)         # a story behind a rejected post is spent for good, not for 14 days
    return one_per_story([r for r in rows if r["url"] not in spent],
                         used_stories(store, now=now) | {k for k in (story_key(t) for t, _, _ in gone) if k},
                         used_profiles(store, now=now)
                         + [p for p in (story_profile(t, sm) for t, sm, at in gone if told_as_news(at)) if p[0]],
                         spent)


# What an official announcement looks like in a title or a summary: a recall, a ban, a warning, a circular or a notice. Whole
# words only ("ban" is not "urban" or "bank").
ANNOUNCEMENT = re.compile(
    r"\b(?:recall(?:s|ed)?|tarik\s+balik|ditarik\s+balik|pembatalan|dibatalkan|cancell?ed|cancell?ation|ban(?:s|ned)?|larangan|dilarang|"
    r"diharamkan|warning|alert|amaran|circular|pekeliling|notice|notis|announcement|pengumuman|kenyataan\s+(?:media|akhbar)|"
    r"directive|direktif|penarikan|suspend(?:ed)?|digantung|penggantungan|enforcement|penguatkuasaan)\b", re.I)
# Official sections, best first: a regulator's own notice, a paper, an official website, MYRA's finding, Wan's own angle bank.
OFFICIAL_SECTIONS = ("regulatory", "publication", "website", "myra", "folder")


def is_announcement(item: dict[str, Any]) -> bool:
    """A notice from a regulator or the government (the regulator feed), as opposed to a paper, a website or an angle."""
    return item.get("section") == "regulatory"


def tier(item: dict[str, Any]) -> int:
    """0 an announcement that says what it is (recall, ban, warning, circular, notice); 1 any other regulator notice; 2 to 5 the
    other official sections in OFFICIAL_SECTIONS order; 6 a newspaper headline (only when Wan switched them on); 7 the rest."""
    section = item.get("section")
    if section == "deadline":
        return 0                                           # a verified countdown leads its day
    if section == "regulatory":
        return 0 if ANNOUNCEMENT.search(f"{item.get('title') or ''} {item.get('summary') or ''}") else 1
    if section in OFFICIAL_SECTIONS:
        return 1 + OFFICIAL_SECTIONS.index(str(section))
    if section == "faq":
        return 1 + OFFICIAL_SECTIONS.index("folder")       # Wan's own answers rank with his own OneDrive questions
    return 6 if section == "news" else 7


def age_of(item: dict[str, Any]) -> float:
    """Newest first sorts lowest: minus the item's created_at as a timestamp; an item with no readable date sorts last."""
    try:
        return -datetime.fromisoformat(str(item.get("created_at")).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return float("inf")


SUMMARY_MAX = 4500     # what an idea keeps of its source: a guideline topic (3,700) with a carried table heading or the row a
#                        continued row began in (5 Dec 2026, up to 3,935), and its "Rujukan dalam dokumen" line after it. At
#                        4,000 that line was cut off the eight longest topics.
BANK_ROWS = 1000       # the angle bank is read whole: 300 guideline sections arrived on one day (5 Dec 2026) and, newest first, a
#                        window of 300 held nothing else, so Wan's own OneDrive angles were out of reach


def bank_turns(pool: list[dict[str, Any]]) -> dict[int, int]:
    """The order the angle bank is drawn in (5 Dec 2026). Newest first put 300 guideline sections, loaded in one minute, ahead of
    everything, one document after another: ten posts running from one appendix. Instead the guideline DOCUMENTS take turns (one
    section of each, each document read in its own page order), and they alternate with Wan's own angles (newest first, as
    before). An FAQ answer takes a turn too, one beside every two rows of the bank (25 Dec 2026): with no turn it stood ahead
    of the whole bank, and once the FAQ bank was readable its answers would have put every chapter of the halal manual last.
    Returns {id(item): turn}; any other item has no turn."""
    bank = [x for x in pool if x.get("section") == "folder"]
    guides: dict[str, list[dict[str, Any]]] = {}
    own: list[dict[str, Any]] = []
    for x in bank:
        raw = x.get("raw") or {}
        if raw.get("guideline") or raw.get("drgd"):
            guides.setdefault(str(raw.get("doc") or "drgd"), []).append(x)
        else:
            own.append(x)
    own.sort(key=age_of)
    for rows in guides.values():
        rows.sort(key=lambda r: (((r.get("raw") or {}).get("pages") or [0])[0], str(r.get("url"))))
    mixed: list[dict[str, Any]] = []
    depth = 0
    while any(depth < len(rows) for rows in guides.values()):
        mixed += [guides[d][depth] for d in sorted(guides) if depth < len(guides[d])]
        depth += 1
    order: list[dict[str, Any]] = []
    for i in range(max(len(own), len(mixed))):
        order += own[i:i + 1] + mixed[i:i + 1]
    faqs = sorted((x for x in pool if x.get("section") == "faq"), key=age_of)
    return {id(x): n for n, x in enumerate(order)} | {id(x): 2 * n for n, x in enumerate(faqs)}


def rank_candidates(pool: list[dict[str, Any]], now: datetime | None = None) -> list[dict[str, Any]]:
    """Official first (Wan, 22 Nov 2026): a regulator's or the government's announcement, then its other notices, then official
    publications, websites and the angle bank; a newspaper headline only after every official item (and only when switched on).
    Newest first inside a tier, without inventing a viral score. An item with no section at all ranks last, announcements
    first among those."""

    turns = bank_turns(pool)

    def key(item: dict[str, Any]) -> tuple[int, int, int, int, float]:
        age = age_of(item)
        text = f"{item.get('title') or ''} {item.get('summary') or ''}"
        said = int(not (ANNOUNCEMENT.search(text) or item.get("regulatory_link"))) if tier(item) >= 6 else 0
        # an FAQ answer before a social post; inside the angle bank, its turn before its age
        return (tier(item), int(item.get("section") in UNOFFICIAL_SECTIONS), said, turns.get(id(item), 0), age)
    return sorted(pool, key=key)


def demote_cold(pool: list[dict[str, Any]], cold: set[str]) -> list[dict[str, Any]]:
    """Items from a site Wan keeps rejecting (reject_memory.cold_hosts) after the others of the same rank, never across ranks."""
    if not cold:
        return pool
    out: list[dict[str, Any]] = []
    for _, group in groupby(pool, key=lambda x: (tier(x), x.get("section") in UNOFFICIAL_SECTIONS)):
        out += sorted(group, key=lambda x: reject_memory.host_of(x.get("url")) in cold)      # stable: the order within stands
    return out


def comic_item(pool: list[dict[str, Any]], stream: str, allow: list[str] | None, day: str,
               only: list[str] | None = None) -> dict[str, Any] | None:
    """A COMIC slot explains an official GUIDELINE, as the carousel does (Wan, 6 Dec 2026: "tambah 2 slot untuk komik terangkan
    guideline macam carousel"): the first guideline section that fits the day's rota. None when none fits, and the slot is then
    written from whatever the ordinary pick finds, so a comic slot is never left empty for want of a guideline."""
    if stream != "regulab":
        return None
    return pick([x for x in pool if (x.get("raw") or {}).get("guideline")], stream, allow, day, None, only, None)


def pick(pool: list[dict[str, Any]], stream: str, allow: list[str] | None, day: str,
         prefer: set[str] | None = None, only: list[str] | None = None,
         papers: PaperQuota | None = None) -> dict[str, Any] | None:
    """An urgent file for THIS date first (Studio's `urgent post/DDMMYY` override), then the first item that fits. `prefer` (the
    focus topics, when this position is due one) keeps only the fitting items on those topics, if there are any."""
    if stream == "regulab" and only:
        pool = [x for x in pool if x.get("domain") in only or is_open(x)]   # the list Wan limited ws.regulab's autofill to
    if stream == "linkedin" and papers and not papers.ok(day):
        pool = [x for x in pool if x.get("section") != "publication"]    # this week's paper is already written (27 Nov 2026)
    for x in pool:
        if (x.get("raw") or {}).get("urgent_for") == day:
            return x
    fitting = [x for x in pool if fits(x, stream, allow)]
    if prefer:
        fitting = [x for x in fitting if topic_of(x) in prefer] or fitting
    if stream == "linkedin":
        # the subject Wan wants most, then the best tier inside it, then the newest item
        return min(fitting, key=lambda x: (linkedin_subject(x), linkedin_tier(x), age_of(x)), default=None)
    return fitting[0] if fitting else None


# LinkedIn writes from FACTS in a guideline, a regulation or an official website (Wan, 20 Nov 2026: "for linkedn change direction
# to fact from guideline or official website rather than isu semasa viral"): the regulator feed, the papers, the websites Wan
# lists himself and his angle bank. A newspaper headline, another person's LinkedIn post and an expert's post are what is loud,
# not what is official, so they never fill a LinkedIn slot by themselves (Wan can still make an idea of any of them by hand).
LINKEDIN_SECTIONS = ("regulatory", "publication", "website", "folder")


# LinkedIn's own order (Wan, 23 Nov 2026: "for linkedn now, start scrape updated circular/guideline > existing guideline >
# research"): an UPDATED circular or guideline from a regulator first, then the other regulator notices, then the EXISTING
# guidelines (the official websites Wan lists, then his angle bank of reference documents), and a research paper last. ws.regulab
# keeps the order above.
UPDATED_GUIDELINE = re.compile(
    r"\b(?:guidelines?|garis\s+panduan|updated?|revis(?:ed|ion|ions)|amend(?:ed|ment|ments)|pindaan|dikemas\s*kini|dipinda|"
    r"circulars?|pekeliling|directives?|direktif|regulations?|peraturan)\b", re.I)
LINKEDIN_LATER = {"website": 2, "folder": 3, "publication": 4}


def linkedin_tier(item: dict[str, Any]) -> int:
    """0 an updated circular, guideline or other announcement by a regulator; 1 any other regulator notice; 2 an existing
    guideline on an official website; 3 the angle bank of reference documents; 4 a research paper; 5 anything else."""
    section = item.get("section")
    if section == "regulatory":
        text = f"{item.get('title') or ''} {item.get('summary') or ''}"
        return 0 if (ANNOUNCEMENT.search(text) or UPDATED_GUIDELINE.search(text)) else 1
    return LINKEDIN_LATER.get(str(section), 5)


# LinkedIn's subject order (Wan, 23 Nov 2026: "for linkedn, add more about halal>cosmetic>pharma>research"): halal first, then
# cosmetics, then pharmaceuticals, then research; any other subject (food, an unlabelled notice) after all four. It comes BEFORE
# the tier above, so a halal guideline on an official website beats an updated cosmetic circular; inside one subject the tier
# order and then the newest item still decide.
LINKEDIN_SUBJECTS = {"halal_my": 0, "fatwa": 0, "kosmetik": 1, "farmaseutikal": 2, "sains_kosmetik": 3}


def linkedin_subject(item: dict[str, Any]) -> int:
    """0 halal (and fatwa), 1 cosmetics, 2 pharmaceuticals, 3 research (a paper), 4 anything else."""
    if item.get("section") == "publication":
        return 3
    return LINKEDIN_SUBJECTS.get(str(item.get("domain") or ""), 4)


def linkedin_angle(item: dict[str, Any]) -> str:
    """The writer's angle: F for a paper, B (halal) for a halal or fatwa item, else A (a regulatory change)."""
    return "F" if item.get("section") == "publication" else ("B" if linkedin_subject(item) == 0 else "A")


def fits(item: dict[str, Any], stream: str, allow: list[str] | None) -> bool:
    if stream == "linkedin":
        return item.get("section") in LINKEDIN_SECTIONS
    dom = item.get("domain")
    if not allow or is_open(item):
        return True
    return dom in allow or dom in ANY_DAY_DOMAINS


def spend(pool: list[dict[str, Any]], item: dict[str, Any]) -> list[dict[str, Any]]:
    """The story leaves the pool whole, under every link."""
    key = story_key(item.get("title"))
    return [x for x in pool if x is not item and not (key and story_key(x.get("title")) == key)]


def write_idea(store: Any, brand: dict[str, Any], stream: str, item: dict[str, Any], date: str, slot: str,
               allow: list[str] | None, turn: house_cycle.Turn | None = None) -> bool:
    """Write the idea (or, for a video slot, the waiting Motion film) FOR one position. True when it was a film. `turn` is the
    house cycle's answer for this position (house_cycle.py): it sets the post's shape and design, never its words."""
    domain = None
    urgent = (item.get("raw") or {}).get("urgent_for") == date
    if stream == "regulab":
        domain = item.get("domain") if item.get("domain") and (urgent or fits(item, stream, allow)) else None
        if allow and domain not in allow and domain not in ANY_DAY_DOMAINS and not urgent and not is_open(item):
            domain = allow[0]
    fmt = slot_format(brand, stream, slot)
    if turn is not None and fmt != "video":
        fmt = house_cycle.shape(turn, fmt)        # a Kak Lin episode is a comic, a house-style post a carousel (16 Dec 2026)
    if fmt == "video":
        store.table(MOTIONS).insert(film_row(item, stream, date, slot)).execute()
        return True
    fmt = auto_format(fmt)
    graw = item.get("raw") or {}
    drgd_item = bool(graw.get("guideline") or graw.get("drgd"))
    if drgd_item and fmt not in ("comic", "comic_carousel"):
        fmt = "carousel"                       # a guideline post: a carousel with a flow chart and a numbered slide (4 Dec 2026)
    news = item.get("section") == "news"
    # facts first (22 Nov 2026): a regulator's or an official source's own words are "official"; only a newspaper
    # headline or a social post (both off unless Wan switched `news` on) is "current". An announcement by a regulator
    # or the government is flagged so the writer opens with who announced what and from when.
    faq = item.get("section") == "faq"
    official = item.get("section") in (*OFFICIAL_SECTIONS, "hadith", "sirah") or faq    # the Mufti's own page, or an FAQ answer
    brief = {"position": {"date": date, "slot": slot}, "auto": True, "watch_id": item["id"],
             "hook_required": True, "story_mode": True, "source_priority": "official" if official else "current"}
    topic = topic_of(item)
    if topic:
        brief["focus"] = topic                 # read back by Focus.load so the share of focus drafts holds across runs
    if faq:
        brief.pop("watch_id")                 # not a regulator-feed row: faq_id says where it came from
        brief["faq_id"] = (item.get("raw") or {}).get("faq_id")
    if is_announcement(item):
        brief["announcement"] = True
    if stream == "regulab" and is_paper(item):
        brief["paper_layman"] = True           # a paper is told in plain words for a shop owner (14 Dec 2026)
    country = str(item.get("country") or "").upper()
    if stream == "regulab" and item.get("section") in ("regulatory", "deadline") and country and country != "MY":
        brief["export_angle"] = country        # a foreign regulator's rule, told for a Malaysian exporter (14 Dec 2026)
    dl = (item.get("raw") or {}).get("deadline")
    if item.get("section") == "deadline" and isinstance(dl, dict):
        brief.pop("watch_id", None)
        try:
            left = (datetime.fromisoformat(dl["date"]).date() - datetime.fromisoformat(date).date()).days
        except (KeyError, ValueError):
            left = None
        brief["deadline"] = {**dl, "days_left": left}
        brief["source_priority"] = "official"
    if item.get("section") in UNOFFICIAL_SECTIONS or item.get("section") == EXPERT:
        brief["unofficial"] = True             # what people are saying: Wan reviews it at approval (26 Nov 2026)
        brief["relate_regulatory"] = True
    if news:
        brief["relate_regulatory"] = True      # a newspaper story: a rule where a real one governs it
        brief.pop("watch_id")                 # not a regulator-feed row: trend_id says where it came from
        brief["news"] = True
        if is_open(item):
            brief["open_topic"] = True         # economy, a disaster or sport: written plainly, no rule forced onto it
            brief.pop("relate_regulatory")
    if drgd_item:
        brief.update({"guideline": True, "look": guidelines.LOOK,     # Line map: numbered stations on one line (5 Dec 2026)
                      "guideline_name": graw.get("name") or f"NPRA, {guidelines.DRGD_EDITION}"})
    if item.get("evergreen"):
        brief.update({"evergreen": item["evergreen"], "evergreen_date": item.get("evergreen_date"),
                      "instrument_missing": bool(item.get("instrument_missing"))})
    if item.get("extra"):
        brief.update({"extra_kind": item["extra"], "extra_date": item.get("extra_date") or date})
    if item.get("ayat_ref"):
        brief["ayat_ref"] = item["ayat_ref"]
    if item.get("section") in ("history", "nasihat"):
        brief.pop("watch_id")                 # not a feed row: the date says where it came from
        brief["source_priority"] = "current"
    if item.get("section") == "history":
        brief.update({"history": True, "history_date": item.get("history_date")})
    if fmt:
        brief["slot_format"] = fmt             # the rota's format for this slot, shown on the idea
    if fmt in ("carousel", "poster", "comic"):
        brief["format"] = fmt                  # a poster or a comic is ONE picture (ideas.format_of), not a slide set
    if fmt == "comic_carousel":
        brief["format"] = "carousel"           # a carousel: cover, the comic page, the slides, the logo card
        brief["comic_first"] = True
        if drgd_item:          # a guideline is told as a made-up case study over COMIC_STORY_PAGES pages (Wan, 8 Dec 2026)
            brief.update({"comic_pages": COMIC_STORY_PAGES, "case_study": True})
    if turn is not None:
        # the house cycle's design for this place in the round, last so it stands over a guideline's own look (Wan, 16 Dec 2026:
        # every post in the house styles, Kak Lin between the blocks)
        brief.update(house_cycle.brief_for(turn))
    store.table(db.IDEAS).insert({
        **({"trend_id": item["trend_id"]} if news else {}),
        "source_title": str(item.get("title") or "")[:500], "source_url": None if faq else item["url"],
        "source_name": FAQ_SOURCE if faq else (item.get("source") or None),
        "source_summary": (str(item.get("summary") or item.get("why") or "")
                           + (f" (Rujukan dalam dokumen: {(item.get('raw') or {}).get('cite')})"
                              if (item.get("raw") or {}).get("cite") else ""))[:SUMMARY_MAX] or None,
        "stream": stream, "domain": domain,
        "angle": linkedin_angle(item) if stream == "linkedin" else None,
        "make_media": "image", "status": "new", "created_by": None,
        **({"make_slides": True} if fmt == "carousel" else {}),
        # no note: the writer reads a note as Wan's words, and a note also lifts the already-published
        # guard (ideas.process_idea). What this idea is for rides in the brief, shown as a pill.
        "note": "",
        "brief": brief,
    }).execute()
    return False


def waiting(store: Any, streams: list[str], now: datetime | None = None) -> int:
    """How many posts are waiting for Wan right now: drafts not yet approved, dated today or later, plus ideas the worker is
    still turning into drafts (they become drafts within this or the next run). Never raises: unreadable counts as full, so a
    failed read can never flood the queue."""
    today = ((now or datetime.now(UTC)) + MYT).date().isoformat()
    try:
        drafts = (store.table(db.POSTS).select("id,stream").eq("status", "draft").gte("date", today)
                  .in_("stream", streams).execute().data or [])
        ideas = (store.table(db.IDEAS).select("id,stream").in_("status", ["new", "working"])
                 .in_("stream", streams).execute().data or [])
    except Exception as exc:  # noqa: BLE001
        log.info("waiting drafts not counted (%s)", str(exc)[:120])
        return 10**6
    return len(drafts) + len(ideas)


def guideline_first(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A guideline or a new circular from a regulator first (Wan, 25 Nov 2026), the rest in their existing order."""
    def guide(item: dict[str, Any]) -> int:
        text = f"{item.get('title') or ''} {item.get('summary') or ''}"
        return 0 if item.get("section") == "regulatory" and (UPDATED_GUIDELINE.search(text) or ANNOUNCEMENT.search(text)) else 1
    return sorted(pool, key=guide)


# THE BALANCED MIX (Wan, 1 Dec 2026: "nisbah seimbang FAQ Regulator 3, yang lain macam sejarah, sirah, trivia, sejarah apa
# hari ini, nasihat islamik 3"). Half of ws.regulab's positions are the CORE (the regulator feed and the FAQ bank's how-to-
# apply and documents answers) and half are OTHERS (today in history, trivia, a nasihat on an ayat, a sirah row from the
# feed). The three slots a day do not split in half, so the mix is 3:3 over TWO days: an even date is history + FAQ +
# regulator (1 other, 2 core), an odd date is history + one of trivia / nasihat / sirah + regulator (2 others, 1 core).
# History is every date, as Wan asked on 30 Nov.
OTHERS = ("trivia", "nasihat", "sirah")
SIRAH_ROWS = 200
PLAN_EVEN = ("history", "faq", "regulator")
PLAN_ODD = ("history", "other", "regulator")


def plan_for(day: str) -> list[str]:
    """The kinds of a date's positions in slot order: history, then a FAQ post (even dates) or one of the others (odd dates), then
    the regulator's own pick. `regulator` is never made here: the caller's ordinary pick fills it."""
    return list(PLAN_EVEN if datetime.strptime(day[:10], "%Y-%m-%d").toordinal() % 2 == 0 else PLAN_ODD)


def others_order(day: str) -> list[str]:
    """The OTHERS in the order a date tries them, one start per odd date so each comes round in turn."""
    n = datetime.strptime(day[:10], "%Y-%m-%d").toordinal() // 2
    return [OTHERS[(n + i) % len(OTHERS)] for i in range(len(OTHERS))]


class DayExtras:
    """The balanced mix's own positions (see PLAN_EVEN and PLAN_ODD). `item(stream, date)` is asked once per free ws.regulab
    position of a date, in slot order, and answers the item that position takes, or None when it goes to the ordinary pick: the
    regulator's turn, or a kind that has nothing today (the feed is down, the bank holds nothing fit, no sirah row exists).
    A kind a date already holds (any status) is not made twice, so a run, or the next run, never doubles a date. LinkedIn takes
    none of it (it cites no encyclopaedia, and the FAQ bank and the ayat are ws.regulab's, rule 7)."""

    def __init__(self, store: Any, history_on: bool = True, evergreen_on: bool = True,
                 blocked: tuple[str, ...] | list[str] = ()):
        self.store, self.history_on, self.evergreen_on = store, history_on, evergreen_on
        self.blocked = tuple(blocked)                       # the blocked topics hold for a day's extra too (13 Dec 2026)
        self.todo: dict[str, list[str]] = {}
        self.skip = idea_failures.skipped(store)            # what a writer already refused: never offered again
        self._faqs: list[dict[str, Any]] | None = None
        self._spent: tuple[set[str], set[str]] = (set(), set())
        self._irsyad: list[dict[str, Any]] | None = None

    def _present(self, date: str) -> set[str]:
        """The plan's kinds the date already holds. A failed read says everything is held: it must not write a second one."""
        have: set[str] = set()
        try:
            for key in ("history_date", "evergreen_date", "extra_date"):
                for r in (self.store.table(db.IDEAS).select("brief").eq(f"brief->>{key}", date).limit(20).execute().data or []):
                    b = r.get("brief") if isinstance(r.get("brief"), dict) else {}
                    kind = str(b.get("extra_kind") or ("history" if key == "history_date" else b.get("evergreen") or ""))
                    have.add({"history": "history", "apply": "faq", "docs": "faq", "faq": "faq"}.get(kind, "other"))
        except Exception as exc:  # noqa: BLE001
            log.info("extras check failed: %s", str(exc)[:100])
            return {"history", "faq", "other"}
        return have

    def _bank(self) -> list[dict[str, Any]]:
        if self._faqs is None:
            try:
                cols = ("id,category,question_bm,question_en,raw_question,answer_bm,answer_en,instrument,answer_source,"
                        "created_at")
                self._faqs = (self.store.table(FAQS).select(cols).eq("status", "ready").eq("needs_check", False)
                              .order("created_at", desc=True).limit(1500).execute().data or [])
                used = self.store.table(db.IDEAS).select("source_title,brief").eq("source_name", FAQ_SOURCE).execute().data or []
            except Exception as exc:  # noqa: BLE001
                log.info("evergreen bank not read: %s", str(exc)[:100])
                self._faqs, used = [], []
            self._spent = ({str((u.get("brief") or {}).get("faq_id")) for u in used if isinstance(u.get("brief"), dict)},
                           {str(u.get("source_title") or "").strip().lower() for u in used})
        return self._faqs

    def _faq(self, date: str, kinds: tuple[str, ...]) -> dict[str, Any] | None:
        rows = self._bank()
        refused = {k[len("faq://"):] for k in self.skip if k.startswith("faq://")}
        got = evergreen.choose(rows, date, FAQ_DOMAIN, self._spent[0] | refused, self._spent[1], kinds)
        if got:
            got["evergreen_date"] = date
            got["extra"] = "trivia" if got["evergreen"] == "trivia" else "faq"
            self._faqs = [r for r in rows if f"faq:{r['id']}" != got["id"]]        # not offered again this run
        return got

    def _sirah(self, date: str) -> dict[str, Any] | None:
        """A row the regulator feed already holds about the sirah, unused. None while the feed holds none (nothing is written
        from memory)."""
        from . import islamic
        try:
            since = (datetime.now(UTC) - timedelta(days=FATWA_DAYS)).isoformat()
            rows = (self.store.table(WATCH).select(SELECT).eq("relevant", True).eq("dismissed", False).eq("domain", "fatwa")
                    .gte("created_at", since).order("created_at", desc=True).limit(SIRAH_ROWS).execute().data or [])
            rows = [r for r in rows if islamic.sirah_cue(f"{r.get('title') or ''} {r.get('summary') or ''}") and r.get("url")]
            spent: set[str] = set()
            for chunk in db._in_filter_chunks([r["url"] for r in rows]):
                spent |= {x.get("source_url") for x in (self.store.table(db.IDEAS).select("source_url").in_("source_url", chunk)
                                                        .execute().data or [])}
        except Exception as exc:  # noqa: BLE001
            log.info("sirah rows not read: %s", str(exc)[:100])
            return None
        left = [r for r in rows if r["url"] not in spent and r["url"] not in self.skip]
        if left:
            return {**left[0], "open": True, "extra": "sirah"}
        return irsyad.item_for("sirah", date, self._irsyad_entries(), self.skip)       # the Mufti's own series, in Malay

    def _irsyad_entries(self) -> list[dict[str, Any]]:
        if self._irsyad is None:
            self._irsyad = irsyad.entries()
        return self._irsyad

    def _nasihat(self, date: str) -> dict[str, Any] | None:
        """A reminder: an ayat (fetched, never typed) or a hadith the Mufti's Office explains (written from its page), the two
        taking turns in blocks of six days, the other one standing in when the first has nothing."""
        from . import islamic
        ayat_first = (datetime.strptime(date[:10], "%Y-%m-%d").toordinal() // 6) % 2 == 0
        ayat = lambda: islamic.item_for(date, skip=self.skip)  # noqa: E731
        hadith = lambda: irsyad.item_for("hadith", date, self._irsyad_entries(), self.skip)  # noqa: E731
        for make in ((ayat, hadith) if ayat_first else (hadith, ayat)):
            got = make()
            if got:
                return got
        return None

    def _resolve(self, token: str, date: str) -> dict[str, Any] | None:
        got: dict[str, Any] | None = None
        if token == "history" and self.history_on:
            got = history.item_for(date, skip=self.skip)
            if got:
                got["extra"] = "history"
        elif token == "faq" and self.evergreen_on:
            got = self._faq(date, ("apply", "docs"))
        elif token == "other" and self.evergreen_on:
            for kind in others_order(date):
                if kind == "trivia":
                    got = self._faq(date, ("trivia",))
                elif kind == "nasihat":
                    got = self._nasihat(date)
                else:
                    got = self._sirah(date)
                if got:
                    break
        if got:
            got["extra_date"] = date
        return got

    def item(self, stream: str, date: str) -> dict[str, Any] | None:
        if stream != "regulab":
            return None
        if date not in self.todo:
            have = self._present(date)
            self.todo[date] = [t for t in plan_for(date) if t not in have]
        while self.todo[date]:
            token = self.todo[date].pop(0)
            if token == "regulator":
                return None
            got = self._resolve(token, date)
            if got and self.blocked and blocked_by(got, self.blocked):
                # A BLOCKED TOPIC IS BLOCKED IN "ON THIS DAY" TOO (13 Dec 2026, Wan: "block all recalls"). The extras never read
                # the list, so a 1999 toy recall reached a video slot as a history film after recalls were blocked.
                continue
            return got
        return None


def fill_floor(store: Any, brand: dict[str, Any], streams: list[str], taken: dict[str, set[tuple[str, str]]],
               pool: list[dict[str, Any]], cfg: dict[str, Any], now: datetime | None = None,
               focus: Focus | None = None, papers: PaperQuota | None = None,
               hist: DayExtras | None = None, ledger: house_cycle.Ledger | None = None) -> tuple[int, int]:
    """Top the drafts waiting for Wan up to `min_drafts`, looking as far ahead as `floor_days` (the 25 Nov 2026 floor). Returns
    (ideas written, still short). Streams take turns, nearest free position first, the rota and each stream's own pick order kept;
    a guideline or a new circular from a regulator is drawn first. A video slot is skipped (a film waits for Start, it is no
    draft), a position with no fitting item is skipped for the next one, and nothing is approved, scheduled or posted."""
    short = cfg["min_drafts"] - waiting(store, streams, now)
    if short <= 0:
        return 0, 0
    pool = guideline_first(pool)
    reach = {s: [g for g in gaps(s, brand, taken.get(s, set()), cfg["floor_days"], now) if slot_format(brand, s, g[1]) != "video"]
             for s in streams}
    written = 0
    while short > 0 and any(reach.values()):
        for stream in streams:
            if short <= 0:
                break
            while reach[stream]:
                date, slot, allow = reach[stream].pop(0)
                turn = ledger.next_for(date, slot) if ledger is not None and stream == "regulab" else None
                comic = turn.kaklin if turn else slot_format(brand, stream, slot) in ("comic", "comic_carousel")
                item = (comic_item(pool, stream, allow, date, cfg.get("regulab_only")) if comic else None) \
                    or (None if comic else (hist.item(stream, date) if hist else None)) or pick(
                        pool, stream, allow, date, focus.prefer() if focus else None, cfg.get("regulab_only"), papers)
                if not item:
                    continue
                pool = spend(pool, item)
                write_idea(store, brand, stream, item, date, slot, allow, turn)
                if turn:
                    ledger.add(date, slot, turn.house)
                if papers and stream == "linkedin" and item.get("section") == "publication":
                    papers.take(date)
                if focus:
                    focus.wrote(item)
                taken.setdefault(stream, set()).add((date, slot))
                written += 1
                short -= 1
                break
    return written, max(0, short)


def note_once(store: Any, level: str, event: str, title: str, detail: dict[str, Any], hours: float = 3) -> None:
    """One line in the Activity log, at most once every `hours` hours per event: what autofill did when it wrote nothing. Before
    this a run that found nothing to write from, or died on an error, said nothing anywhere (26 Nov 2026: fifteen hours)."""
    try:
        since = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
        if store.table("semasa_log").select("id").eq("event", event).gte("at", since).limit(1).execute().data:
            return
        db.log_event(store, level, "idea", event, title, detail=detail)
    except Exception as exc:  # noqa: BLE001 - a log line must never stop the worker
        log.info("autofill note not written: %s", str(exc)[:100])


def run(store: Any, settings: dict[str, Any], now: datetime | None = None) -> str:
    cfg = config(settings, now)
    if not cfg["enabled"]:
        return "Autofill: off (switch it on in Settings)"
    try:
        # what the queue already holds: a full queue pauses new ideas and every post in it is a taken slot (None = unknown: carry
        # on). The queue read is the route's: Buffer's, or Zernio's while Zernio carries ws.regulab and Buffer is the idle backup
        # (Wan, 10 Nov 2026: the same pause applies to Zernio, against his own cap, since Zernio's plan has none)
        from . import publisher
        backup = publisher.buffer_is_backup(settings)
        queue = None
        if "regulab" in cfg["streams"]:
            if backup:
                buffer_queue.rest(store, settings, now)
                queue = buffer_queue.snapshot_zernio(store, settings, now)
            else:
                queue = buffer_queue.snapshot(store, settings, now)
        if queue and queue["is_full"]:
            streams = [s for s in cfg["streams"] if s != "regulab"]
            if not streams:
                return (f"Autofill: paused, the {queue.get('name', 'Buffer')} queue is full (" + ", ".join(queue["full"])
                        + f" at {queue['limit']}); ideas resume when a post goes out")
        else:
            streams = cfg["streams"]
        from . import stream_pause
        if stream_pause.linkedin_paused(store):
            streams = [s for s in streams if s != "linkedin"]      # LinkedIn on hold: no idea is written for its slots
            if not streams:
                return "Autofill: LinkedIn is on hold and no other stream is switched on"
        pool = rank_candidates(candidates(store, now, cfg["news"], "faq" in cfg["focus"], cfg["unofficial"], cfg["blocked"],
                                          cfg["blocked_exempt"], cfg["paper_domains"]), now)
        from . import topic_learning
        # what has earned views is preferred inside its tier, two turns to one, never moved out of it (14 Dec 2026)
        pool = topic_learning.favour(pool, topic_learning.good_groups(store),
                                     lambda x: (tier(x), x.get("section") in UNOFFICIAL_SECTIONS))
        pool = demote_cold(pool, reject_memory.cold_hosts(store, now))
        hist = DayExtras(store, cfg["history"], cfg["evergreen"], cfg["blocked"])
        seen = {"pool": len(pool), "faq": sum(1 for x in pool if x.get("section") == "faq")}
        focus = Focus.load(store, cfg)
        papers = PaperQuota.read(store, cfg["linkedin_papers"], now) if "linkedin" in streams else None
        brand = settings.get("brand") or {}
        made, empty, films = 0, 0, 0
        taken: dict[str, set[tuple[str, str]]] = {}
        # the house cycle (16 Dec 2026): 9 teal, 3 Kak Lin, 9 green, 3 Kak Lin, 9 black, 3 Kak Lin, on ws.regulab's slots
        ledger = house_cycle.Ledger.read(store) if house_cycle.enabled(settings) and "regulab" in streams else None
        for stream in streams:
            busy = taken[stream] = held(store, stream, now) | asked_for(store, stream) | film_positions(store, stream)
            if stream == "regulab" and queue:
                busy |= {tuple(p) for p in queue["taken"]}
            for date, slot, allow in gaps(stream, brand, busy, cfg["days_ahead"], now):
                if made >= cfg["per_run"]:
                    break
                if not cfg["films"] and slot_format(brand, stream, slot) == "video":
                    continue                                   # Hermes fills it straight into Zernio
                video = slot_format(brand, stream, slot) == "video"
                turn = ledger.next_for(date, slot) if ledger is not None and stream == "regulab" and not video else None
                comic = turn.kaklin if turn else slot_format(brand, stream, slot) in ("comic", "comic_carousel")
                item = (comic_item(pool, stream, allow, date, cfg["regulab_only"]) if comic else None) \
                    or (None if comic else hist.item(stream, date)) \
                    or pick(pool, stream, allow, date, focus.prefer(), cfg["regulab_only"], papers)
                if not item:
                    empty += 1
                    continue
                pool = spend(pool, item)
                if write_idea(store, brand, stream, item, date, slot, allow, turn):
                    films += 1
                if turn:
                    ledger.add(date, slot, turn.house)
                if papers and stream == "linkedin" and item.get("section") == "publication":
                    papers.take(date)
                focus.wrote(item)
                busy.add((date, slot))
                made += 1
        floored, short = 0, 0
        if cfg["min_drafts"]:
            floored, short = fill_floor(store, brand, streams, taken, pool, cfg, now, focus, papers, hist, ledger)
        if not (made or floored) and (empty or short):
            note_once(store, "warn", "idea.autofill_idle",
                      f"Auto-isi: tiada idea ditulis (kolam {seen['pool']}, FAQ {seen['faq']}, slot tiada padanan {empty}, "
                      f"kurang {short} draf)", {**seen, "no_fitting_item": empty, "floor_short": short,
                                                  "days_ahead": cfg["days_ahead"], "floor_days": cfg["floor_days"]})
        if made or floored:
            db.log_event(store, "info", "idea", "idea.autofill",
                         f"{made - films + floored} idea ditulis untuk slot kosong (auto-isi); draf menunggu kelulusan"
                         + (f"; {films} filem Motion menunggu Start untuk slot video" if films else "")
                         + (f"; {floored} untuk lantai {cfg['min_drafts']} draf menunggu" if floored else ""),
                         detail={"made": made - films, "films": films, "no_fitting_item": empty, "floor": floored,
                                 "floor_short": short})
        return (f"Autofill: {made - films} idea(s) written for empty slots"
                + (f"; {films} Motion film(s) waiting for Start" if films else "")
                + (f"; {empty} gap(s) had no fitting item" if empty else "")
                + (f"; floor: {floored} idea(s) so {cfg['min_drafts']} drafts are waiting" if floored else "")
                + (f"; still {short} short of {cfg['min_drafts']} waiting drafts (nothing fitting in the next "
                   f"{cfg['floor_days']} days)" if short else ""))
    except Exception as exc:  # noqa: BLE001 - a missing table or setting must not stop the worker
        log.warning("autofill skipped: %s", exc)
        note_once(store, "error", "idea.autofill_error", f"Auto-isi dilangkau: {type(exc).__name__}: {str(exc)[:160]}",
                  {"error": f"{type(exc).__name__}: {str(exc)[:400]}"}, hours=1)
        return f"Autofill: skipped ({str(exc)[:120]})"
