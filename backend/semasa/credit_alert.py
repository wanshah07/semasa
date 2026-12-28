"""Credit and writer alerts on Telegram (Wan, 14 Dec 2026: "buat alert kredit").

On 12 Dec 2026 every AI writer ran out at once: Gemini, Mireld and the Claude API had no credit left, ChatGPT's free plan hit its
limit and rootsys's model answered nothing. 43 auto-fill ideas failed in a row and nobody was told until the slots were found
empty. The health e-mail named a low balance every six hours; nothing reached Telegram.

`run()` is called after every credit read (api_status.credit_main, every 15 minutes) and sends Wan ONE Telegram message:

  * when a paid gateway (api_credit.CREDIT_SLUGS) turns LOW or EXPIRED, and again every REMIND_DAYS while it stays so;
  * when the writers still answering drop to WRITERS_MIN or fewer (a picture-only gateway is not a writer), and again every
    REMIND_DAYS while that holds; and once when two or more answer again.

What was said is remembered in settings.credit_alert, so a 15-minute schedule never repeats a message. Never raises.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from . import api_credit, db
from .log import get_logger

log = get_logger("semasa.credit_alert")

KEY = "credit_alert"
REMIND_DAYS = 3
WRITERS_MIN = 1                      # this many answering writers or fewer is an alert: one more failure and nothing is written
STATUS_WORDS = {"low": "kredit hampir habis", "expired": "kredit sudah tamat"}


def _parse(stamp: Any) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _rows(store: Any) -> list[dict[str, Any]]:
    from . import ai_team
    rows = store.table(db.API_STATUS).select("slug,name,role,key_set,chat_ok,balance").execute().data or []
    off = ai_team.read_off(store)                       # a robot Wan switched off or removed raises no alert
    return [r for r in rows if r.get("slug") not in off]


def alive_writers(store: Any, rows: list[dict[str, Any]] | None = None) -> list[str] | None:
    """The names of the writers that answered their last check (any role but the picture maker), or None when the table
    cannot be read or holds no writer yet: unknown is not "none answering"."""
    try:
        rows = _rows(store) if rows is None else rows
    except Exception as exc:  # noqa: BLE001
        log.info("writers not read: %s", str(exc)[:120])
        return None
    writers = [r for r in rows if r.get("role") != "image"]
    if not writers:
        return None                                       # no probe has run: nothing is known
    return [str(r.get("name") or r.get("slug")) for r in writers if r.get("chat_ok") is True]


def _credit_line(name: str, status: str, c: dict[str, Any]) -> str:
    parts = []
    if c.get("percent_left") is not None:
        parts.append(f"{c['percent_left']:g}% berbaki")
    if c.get("expires_at"):
        parts.append(f"sah hingga {str(c['expires_at'])[:10]}")
    return f"• {name}: {STATUS_WORDS[status]}" + (f" ({', '.join(parts)})" if parts else "")


def _due(last: Any, now: datetime) -> bool:
    at = _parse(last)
    return at is None or now - at >= timedelta(days=REMIND_DAYS)


def run(store: Any, now: datetime | None = None, notify: Any = None) -> list[str]:
    """Check, tell Wan what changed, remember it. Returns the lines sent (empty when nothing was due)."""
    now = now or datetime.now(UTC)
    try:
        rows = _rows(store)
        got = store.table(db.SETTINGS).select("value").eq("key", KEY).execute().data or []
        state = dict((got[0].get("value") or {}) if got else {})
    except Exception as exc:  # noqa: BLE001
        log.info("credit alert not run: %s", str(exc)[:120])
        return []
    gateways = dict(state.get("gateways") or {})
    lines: list[str] = []
    for r in rows:
        c = (r.get("balance") or {}).get("credit") if isinstance(r.get("balance"), dict) else None
        slug = str(r.get("slug") or "")
        if slug not in api_credit.CREDIT_SLUGS or r.get("key_set") is False or not isinstance(c, dict):
            continue
        status = api_credit.status_of(c, now)
        prev = gateways.get(slug) if isinstance(gateways.get(slug), dict) else {}
        if status in STATUS_WORDS:
            if prev.get("status") != status or _due(prev.get("at"), now):
                lines.append(_credit_line(str(r.get("name") or slug), status, c))
                gateways[slug] = {"status": status, "at": now.isoformat()}
        elif prev:
            gateways.pop(slug, None)                     # topped up: the next drop is news again
    alive = alive_writers(store, rows)
    writers = dict(state.get("writers") or {})
    if alive is not None:
        if len(alive) <= WRITERS_MIN:
            if not writers.get("low") or sorted(writers.get("alive") or []) != sorted(alive) or _due(writers.get("at"), now):
                who = ", ".join(alive) if alive else "tiada"
                lines.append(f"• Penulis AI yang masih menjawab: {len(alive)} ({who}). Kalau ia gagal, draf baharu berhenti: "
                             "tambah kredit pada salah satu penulis lain.")
                writers = {"low": True, "alive": alive, "at": now.isoformat()}
        elif writers.get("low"):
            lines.append(f"• Penulis AI pulih: {len(alive)} menjawab semula ({', '.join(alive)}).")
            writers = {"low": False, "alive": alive, "at": now.isoformat()}
    if not lines:
        if gateways != (state.get("gateways") or {}):
            _save(store, {**state, "gateways": gateways})
        return []
    from . import rollforward
    told = rollforward.tell(store, "💳 Amaran kredit AI\n" + "\n".join(lines), notify)
    if told:
        _save(store, {**state, "gateways": gateways, "writers": writers})
    else:                                                # loud in the run log: silence here hid it for eight days
        log.warning("credit alert NOT delivered on Telegram (TELEGRAM_BOT_TOKEN or the linked chat): %s", " | ".join(lines))
    return lines if told else []


def _save(store: Any, value: dict[str, Any]) -> None:
    try:
        store.table(db.SETTINGS).upsert({"key": KEY, "value": value}, on_conflict="key").execute()
    except Exception as exc:  # noqa: BLE001
        log.info("credit alert state not saved: %s", str(exc)[:120])
