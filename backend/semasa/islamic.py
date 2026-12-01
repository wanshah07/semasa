"""Nasihat Islamik and sirah posts for the balanced mix (Wan, 1 Dec 2026: "nisbah seimbang FAQ Regulator 3, yang lain macam
sejarah, sirah, trivia, sejarah apa hari ini, nasihat islamik 3").

NASIHAT IS A VERSE, AND THE VERSE IS NEVER TYPED BY A WRITER. The reminder rests on an ayat chosen from the short list below: ayat
that speak to a halal, food or cosmetics business owner (halal and good, a just measure, trusts, checking before believing). Only
the REFERENCE is chosen here. The Arabic and the Malay translation are fetched from the published sources by quran.py, which
refuses an ayat the two sources disagree on, and the post carries it as a verse slide Wan ticks as checked (compliance.py); the
idea's summary holds the fetched translation so the writer reads what the verse says and adds no meaning of its own. No ruling,
no fatwa.

SIRAH has no list here: the Prophet's life is not written from memory. A sirah post comes only from a row the regulator feed
already holds (a Mufti's Bayan Linnas or a JAKIM page on the sirah), found by `sirah_cue`. None in the feed, no sirah post.

HADITH ARE NOT USED YET: the open hadith collections carry English and Indonesian only, never Malay, and a Malay rendering typed
by a model is exactly what the verse rule forbids. Wan decides the source first."""

from __future__ import annotations

import re
from datetime import date as _date
from typing import Any

from . import quran
from .log import get_logger

log = get_logger("semasa.islamic")

# (reference, what it is about in plain Malay). Every reference was read against the published text on 1 Dec 2026; the theme is
# only a label for Wan, the writer reads the fetched translation.
NASIHAT = (
    ("2:168", "makan yang halal lagi baik"), ("5:88", "makan yang halal lagi baik"), ("16:114", "makan yang halal lagi baik"),
    ("2:172", "makan yang baik dan bersyukur"), ("23:51", "makan yang baik dan beramal soleh"),
    ("83:1-3", "jangan kurangkan sukatan dan timbangan"), ("17:35", "sempurnakan sukatan, timbang dengan adil"),
    ("11:85", "sempurnakan sukatan dan timbangan dengan adil"), ("55:9", "tegakkan timbangan dengan adil"),
    ("23:8", "menjaga amanah dan janji"), ("49:6", "semak berita sebelum percaya"),
    ("17:36", "jangan ikut apa yang tidak kita tahu"), ("2:42", "jangan campur benar dengan batil"),
)

SIRAH_CUE = re.compile(
    r"\b(?:sirah|siroh|seerah|sirat|riwayat\s+hidup\s+(?:nabi|rasulullah)|maulidur\s+rasul|hijrah\s+(?:nabi|rasulullah)"
    r"|perjalanan\s+hidup\s+(?:nabi|rasulullah)|akhlak\s+(?:nabi|rasulullah))\b", re.I)


def sirah_cue(text: Any) -> bool:
    return bool(SIRAH_CUE.search(str(text or "")))


MAX_TRIES = 3


def ref_for(day: str) -> tuple[str, str]:
    """The reference and theme for a date: the list taken in turn by date, so a verse comes back only after the whole list."""
    n = _date.fromisoformat(day[:10]).toordinal()
    return NASIHAT[n % len(NASIHAT)]


def item_for(day: str, fetch: Any = None, skip: set[str] | None = None) -> dict[str, Any] | None:
    """The nasihat candidate for a date, or None when the verse cannot be fetched (it is never written from memory). A reference
    a writer already refused (`quran://<ref>` in `skip`) is passed over for the next one; only MAX_TRIES are tried."""
    skip = skip or set()
    n = _date.fromisoformat(day[:10]).toordinal()
    tries = [NASIHAT[(n + i) % len(NASIHAT)] for i in range(len(NASIHAT))]
    ref, theme, got = "", "", None
    for cand in [t for t in tries if f"quran://{t[0]}" not in skip][:MAX_TRIES]:
        try:
            got = (fetch or quran.fetch)(cand[0], "regulab")
            ref, theme = cand
            break
        except Exception as exc:  # noqa: BLE001 - QuranError, a network error: try the next, never write from memory
            log.info("nasihat %s not fetched: %s", cand[0], str(exc)[:100])
    if not got:
        return None
    label = quran.label(ref)
    return {"id": f"nasihat:{day}", "section": "nasihat", "source": "Al-Quran", "kind": "nasihat",
            "title": f"Nasihat: {theme} ({label})", "url": f"quran://{ref}",
            "summary": f"{label}. Terjemahan (diambil daripada sumber yang diterbitkan): {got.get('ayat_tr', '')}",
            "why": None, "domain": None, "raw": {"ayat": ref, "ayat_ed": got.get("ayat_ed")}, "published_at": None,
            "created_at": None, "open": True, "extra": "nasihat", "ayat_ref": ref}
