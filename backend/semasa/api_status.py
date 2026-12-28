"""API gateway status: are rootsys (Afiq's) and Mireld up, is each key accepted, which models does each list, how many
tokens have we spent (Wan, 9 Oct 2026: "track status of token from mireld and afiq API including their models").

Two halves:
  1. the PROBE (run by .github/workflows/api.yml every 6 hours, and on demand): for every gateway the workers are configured
     with (the primary writer, the backup, and the page's own reader slot when it points elsewhere) GET /models with its key,
     ask the configured model a five-token question, try the balance endpoints an OpenAI-compatible gateway may expose, and
     write one semasa_api_status row (supabase/035_repos_api.sql). A key goes only to its own host, as everywhere else.
  2. the USAGE SINK: `attach(store, area)` hands llm.py a function that writes one semasa_api_usage row per AI call the
     run makes (gateway, model, tokens, ms, ok). Every runner that builds an LLM calls attach first; the page sums the rows
     by day and gateway. A gateway that reports no `usage` gets a row with zero tokens, so the call is still counted.

Nothing here changes which writer answers: llm.py decides that. This only watches.

A third thing (23 Nov 2026): `python -m semasa.api_status --credit-only` reads only the balance of Mireld, rootsys and KiosAPI
(what is left and until when, api_credit.py) and writes it into each row's `balance`; api-credit.yml runs it every 15 minutes.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from . import ai_config, api_credit, db
from . import llm as llm_mod
from .config import LLMSettings, MediaSettings, host_of

log = logging.getLogger("semasa.api_status")
SETTINGS_KEY = "api_probe"
NAMES = {
    "rootsys.cloud": ("rootsys", "rootsys (Afiq)"),
    "api.mireld.my": ("mireld", "Mireld"),
    "api.openai.com": ("openai", "OpenAI"),
    "api.anthropic.com": ("anthropic", "Anthropic"),
    "kiosapi.com": ("kiosapi", "KiosAPI (Wanshah 3)"),
    "generativelanguage.googleapis.com": ("gemini", "Gemini (Wanshah 4)"),
    "chatgpt.com": ("chatgpt", "ChatGPT (Wanshah 5)"),       # Wan's login: its usage rows count with the probe's "chatgpt" row
}
IMAGE_ROLES = ("image",)       # a picture maker: list its models and accept the key, never ask it a chat question
PROVIDER_ROLE = "provider"     # a robot Wan added on the API tab (ai_providers.py): probed like any text robot
BALANCE_PATHS = (
    "/dashboard/billing/credit_grants",
    "/dashboard/billing/subscription",
    "/credits",
    "/balance",
    "/user/balance",
    "/usage",
    "/key",
)


# host -> (slug, name) of the providers Wan added (supabase/074), filled by remember_providers() when a run loads them, so the
# usage sink files a provider's calls under the provider's own slug (the row the API tab draws) and not under its bare host
PROVIDER_HOSTS: dict[str, tuple[str, str]] = {}


def remember_providers(rows: list[dict[str, Any]]) -> None:
    """Name the hosts of Wan's providers for slug_of. A built-in host (NAMES) keeps its own slug: a second key for kiosapi.com
    is a robot of its own in the router, but its usage is counted with KiosAPI's."""
    PROVIDER_HOSTS.clear()
    for r in rows or []:
        host = host_of(r.get("base_url")).lower()
        if host and host not in NAMES and host not in PROVIDER_HOSTS:
            PROVIDER_HOSTS[host] = (str(r.get("id")), str(r.get("name") or r.get("id")))


def slug_of(base_url: str) -> tuple[str, str]:
    host = host_of(base_url).lower()
    if host in NAMES:
        return NAMES[host]
    if host in PROVIDER_HOSTS:
        return PROVIDER_HOSTS[host]
    return host.replace(".", "-") or "unknown", host or "unknown"


def gateways(s: LLMSettings, media: MediaSettings | None = None) -> list[dict[str, Any]]:
    """The gateways the workers are configured with, each once: primary, backup, a page reader on another host, and the
    OpenAI-dialect picture maker (KiosAPI) as role "image", which is probed by its /models only (Wan's screenshot of
    23 Oct 2026: kiosapi.com asked a chat question with gpt-image-2 answered 400 "not supported on the Chat Completions
    endpoint", which read as a dead gateway when it was a text question put to a painter)."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(role: str, base: str, key: str | None, model: str, provider: str = "openai", blocked: str = "") -> None:
        if not base:
            return
        slug, name = slug_of(base)
        if slug in seen:
            return
        seen.add(slug)
        out.append(
            {
                "slug": slug,
                "name": name,
                "role": role,
                "base_url": base.rstrip("/"),
                # llm.py never sends a key where `blocked` is set (base_url is not on the allowed-hosts list, which
                # the page's own Tetapan AI settings can move); the probe must not either, or anyone with page
                # access could park base_url on their own server and have the real LLM_API_KEY posted straight to it.
                "key": "" if blocked else (key or ""),
                "model": model or "",
                "provider": provider,
                "blocked": blocked,
            }
        )

    add("primary", s.base_url, s.api_key, s.model, s.provider, blocked=getattr(s, "blocked", "") or "")
    if getattr(s, "fallback_base_url", "") and getattr(s, "fallback_key", None):
        add("backup", s.fallback_base_url, s.fallback_key, getattr(s, "fallback_model", ""),
            blocked=getattr(s, "fallback_blocked", "") or "")
    if getattr(s, "vision_base_url", "") and getattr(s, "vision_key", None):
        add("reader", s.vision_base_url, s.vision_key, getattr(s, "vision_reader_model", ""))
    if media is not None and media.provider == "openai" and media.openai_key:
        add("image", media.openai_base_url, media.openai_key, media.openai_image_model)
    return out


def _models(gw: dict[str, Any], timeout: int) -> tuple[list[str], int | None, int | None, str]:
    """(models, http, latency_ms, error). Anthropic lists under /v1/models with x-api-key; OpenAI dialect under /models."""
    t0 = time.monotonic()
    try:
        if gw["provider"] == "anthropic":
            r = requests.get(
                f"{gw['base_url']}/v1/models",
                headers={"x-api-key": gw["key"], "anthropic-version": "2023-06-01"},
                timeout=timeout,
            )
        else:
            r = requests.get(f"{gw['base_url']}/models", headers={"Authorization": f"Bearer {gw['key']}"}, timeout=timeout)
    except requests.RequestException as exc:
        return [], None, None, str(exc)[:200]
    ms = int((time.monotonic() - t0) * 1000)
    if r.status_code >= 400:
        return [], r.status_code, ms, r.text[:200]
    try:
        data = r.json()
        items = data.get("data") if isinstance(data, dict) else data
        ids = sorted({str(m.get("id") if isinstance(m, dict) else m) for m in (items or []) if m})
        return ids[:300], r.status_code, ms, ""
    except ValueError:
        return [], r.status_code, ms, "not JSON"


def _chat(gw: dict[str, Any], timeout: int) -> tuple[bool, int | None, dict[str, int], str]:
    """A five-token question to the configured model: (ok, ms, usage, error)."""
    if not gw.get("model"):
        return False, None, {}, "no model configured"
    t0 = time.monotonic()
    try:
        if gw["provider"] == "anthropic":
            abody: dict[str, Any] = {"model": gw["model"], "max_tokens": 5, "messages": [{"role": "user", "content": "Say OK"}]}
            thinks = llm_mod.thinks_first(str(gw["model"]))
            if thinks:
                # a Claude that thinks first spends max_tokens on the thinking: five tokens can come back as 200 with no text
                # at all. The check passed that way on 24 Nov 2026 while every long draft Claude wrote was cut. So it gets the
                # same room a real call gets, and "live" below means words came back.
                abody["max_tokens"] = llm_mod.with_think_room(16, "low")
                abody["output_config"] = {"effort": "low"}
            head = {"x-api-key": gw["key"], "anthropic-version": "2023-06-01"}
            r = requests.post(f"{gw['base_url']}/v1/messages", headers=head, json=abody, timeout=timeout)
            if r.status_code == 400 and "output_config" in abody and llm_mod.ANTHROPIC_EFFORT_REFUSED_RE.search(r.text):
                abody.pop("output_config")              # an endpoint that does not take an effort is asked plainly
                r = requests.post(f"{gw['base_url']}/v1/messages", headers=head, json=abody, timeout=timeout)
            if thinks and r.status_code < 400:
                ms = int((time.monotonic() - t0) * 1000)
                try:
                    j = r.json()
                except ValueError:
                    return False, ms, {}, "not JSON"
                words = "".join(str(b.get("text") or "") for b in (j.get("content") or []) if isinstance(b, dict)
                                and b.get("type") == "text").strip()
                if not words:
                    return False, ms, usage_of(j), f"answered with no text (stop_reason={j.get('stop_reason')})"
                return True, ms, usage_of(j), ""
        else:
            body: dict[str, Any] = {"model": gw["model"], "max_tokens": 5, "messages": [{"role": "user", "content": "Say OK"}]}
            # Gemini 3.x Flash thinks before it answers on Google's OpenAI-compatible endpoint; a five-token question needs none
            if "generativelanguage.googleapis.com" in str(gw.get("base_url") or ""):
                body["reasoning_effort"] = "low"
            r = requests.post(f"{gw['base_url']}/chat/completions", headers={"Authorization": f"Bearer {gw['key']}"},
                              json=body, timeout=timeout)
            if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in body:
                body.pop("reasoning_effort")           # a model that does not take the field is asked plainly
                r = requests.post(f"{gw['base_url']}/chat/completions", headers={"Authorization": f"Bearer {gw['key']}"},
                                  json=body, timeout=timeout)
    except requests.RequestException as exc:
        return False, None, {}, str(exc)[:200]
    ms = int((time.monotonic() - t0) * 1000)
    if r.status_code >= 400:
        return False, ms, {}, f"{r.status_code} {r.text[:260]}"
    try:
        return True, ms, usage_of(r.json()), ""
    except ValueError:
        return False, ms, {}, "not JSON"


def usage_of(j: Any) -> dict[str, int]:
    """{prompt_tokens, completion_tokens, total_tokens} from either dialect's answer; zeros when it says nothing."""
    u = (j or {}).get("usage") if isinstance(j, dict) else None
    if not isinstance(u, dict):
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    p = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
    c = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
    return {"prompt_tokens": p, "completion_tokens": c, "total_tokens": int(u.get("total_tokens") or (p + c))}


def _balance(gw: dict[str, Any], timeout: int) -> dict[str, Any]:
    """Whatever balance endpoint answers JSON with a number in it, else {}. Gateways differ; none is assumed.

    The gateways Wan pays for (api_credit.CREDIT_SLUGS) get the full reading instead: a normalised `credit` object (what is left,
    until when, status) and `tried`, every path asked with what it answered (api_credit.py)."""
    if gw["provider"] == "anthropic":
        return {}
    if gw["slug"] in api_credit.CREDIT_SLUGS:
        return api_credit.check(gw, timeout=min(timeout, 15))
    for path in BALANCE_PATHS:
        try:
            r = requests.get(
                f"{gw['base_url']}{path}", headers={"Authorization": f"Bearer {gw['key']}"}, timeout=min(timeout, 15)
            )
        except requests.RequestException:
            continue
        if r.status_code != 200:
            continue
        try:
            j = r.json()
        except ValueError:
            continue
        if isinstance(j, dict) and any(isinstance(v, (int, float)) for v in j.values()):
            return {"path": path, **{k: v for k, v in j.items() if isinstance(v, (int, float, str)) and len(str(v)) < 80}}
    return {}


def _kept(gw: dict[str, Any], balance: dict[str, Any], prev: dict[str, Any] | None) -> dict[str, Any]:
    """A credit reading that reached no endpoint keeps the last good figure (api_credit.keep_if_unreachable)."""
    return api_credit.keep_if_unreachable(balance, prev) if "credit" in balance else balance


def probe(gw: dict[str, Any], timeout: int = 30, prev: dict[str, Any] | None = None) -> dict[str, Any]:
    """`prev` is the gateway's last `balance`, so a reading that cannot reach the gateway keeps the last good credit figure."""
    row: dict[str, Any] = {
        "slug": gw["slug"],
        "name": gw["name"],
        "role": gw["role"],
        "base_url": gw["base_url"],
        "key_set": bool(gw["key"]),
        "key_last4": gw["key"][-4:] if gw["key"] else "",
        "model": gw["model"],
        "checked_at": datetime.now(UTC).isoformat(),
        "models": [],
        "balance": {},
        "error": "",
    }
    if not gw["key"]:
        row.update(reachable=False, key_ok=None, error=gw.get("blocked") or "no key set")
        return row
    models, http, ms, err = _models(gw, timeout)
    row.update(
        http=http,
        latency_ms=ms,
        models=models,
        reachable=http is not None,
        key_ok=None if http is None else http not in (401, 403),
        error=err,
    )
    if gw.get("role") == "provider" and models and gw["model"]:
        from . import ai_providers
        fixed = ai_providers.resolve_model(gw["model"], models)           # "Claude Opus 5.5" is asked as claude-opus-5-5
        if fixed != gw["model"]:
            log.info("%s: the saved model %r is asked as %r, the id its gateway lists", gw["slug"], gw["model"], fixed)
            gw = {**gw, "model": fixed}
            row["model"] = fixed
    # Google lists "models/gemini-3.6-flash" while the workers ask for "gemini-3.6-flash": compare without the prefix
    listed = {str(m).removeprefix("models/") for m in models or []}
    row["model_listed"] = (str(gw["model"]).removeprefix("models/") in listed) if models and gw["model"] else None
    if gw["role"] in IMAGE_ROLES:
        # a painter is "up" when it lists models with the key accepted; its chat endpoint is not its job
        row.update(chat_ok=bool(row["key_ok"]) and bool(models), chat_ms=ms)
        row["balance"] = _kept(gw, _balance(gw, timeout), prev) if row["key_ok"] else {}
        return row
    chat_ok, chat_ms, _usage, chat_err = _chat(gw, timeout)
    row.update(chat_ok=chat_ok, chat_ms=chat_ms)
    if chat_err and not row["error"]:
        row["error"] = chat_err
    if chat_ok:
        row["key_ok"] = True
    row["balance"] = _kept(gw, _balance(gw, timeout), prev) if row["key_ok"] else {}
    return row


def team(settings: LLMSettings, media: MediaSettings | None = None, github: LLMSettings | None = None,
         cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The gateways to probe: the configured ones, plus every text robot the router may choose (Wan, 24 Oct 2026:
    "why robot still offline"). Once the page's reader slot pointed at KiosAPI, rootsys was no longer the primary or the
    backup, so it was never probed again: its row aged past the page's 13-hour rule and read Offline while the router
    was writing with it. The router's own candidate list is the team, so the probe reads it too."""
    out = gateways(settings, media)
    if github is None:
        return out
    from . import ai_team
    seen = {g["slug"] for g in out}
    cands = ai_team.candidates(github, cfg or {})
    if (cfg or {}).get("motion"):
        cands += ai_team.candidates(github, cfg or {}, job="motion")
    for c in cands:
        if c["slug"] in seen:
            continue
        seen.add(c["slug"])
        # a candidate blocked for its HOST (config.blocked_host) never gets the key; one blocked only because its
        # model paints pictures is still a reachable robot and is probed like any other
        host_blocked = bool(c["blocked"]) and c["blocked"] != ai_team.cannot_write_text(c["base_url"], c["model"])
        out.append({"slug": c["slug"], "name": slug_of(c["base_url"])[1],
                    "role": "backup" if c["source"] == "backup" else "primary", "base_url": c["base_url"],
                    "key": "" if host_blocked else c["key"], "model": c["model"], "provider": c["provider"],
                    "blocked": c["blocked"] if host_blocked else ""})
    return out


def last_balances(store: Any) -> dict[str, dict[str, Any]]:
    """slug -> the `balance` the last check stored, so a check that cannot reach a gateway keeps its last good credit figure."""
    try:
        rows = store.table(db.API_STATUS).select("slug,balance").execute().data or []
    except Exception as exc:  # noqa: BLE001 - a missing figure is the lesser thing
        log.info("last balances not read: %s", str(exc)[:120])
        return {}
    return {r["slug"]: r["balance"] for r in rows if r.get("slug") and isinstance(r.get("balance"), dict)}


def run(store: Any, settings: LLMSettings, timeout: int = 30, media: MediaSettings | None = None,
        github: LLMSettings | None = None, cfg: dict[str, Any] | None = None,
        extra: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    rows = []
    from . import ai_team
    chosen = ai_team.read_models(store)
    previous = last_balances(store)
    api_credit.load_accounts(store)                     # so the full probe reads the same balance the credit run does
    off = ai_team.read_off(store)                       # switched off or removed on the API page: not asked, no token spent
    for gw in ai_team.apply_models([*team(settings, media, github, cfg), *(extra or [])], chosen):
        if gw["slug"] in off:
            continue
        prev = previous.get(gw["slug"])
        row = probe(gw, timeout, prev) if prev else probe(gw, timeout)
        rows.append(row)
        store.table(db.API_STATUS).upsert(row, on_conflict="slug").execute()
        if row.get("chat_ok"):
            store.table(db.API_USAGE).insert(
                {
                    "gateway": row["slug"],
                    "model": row["model"],
                    "area": "probe",
                    "ms": row.get("chat_ms") or 0,
                    "ok": True,
                    **{k: 0 for k in ("prompt_tokens", "completion_tokens", "total_tokens")},
                }
            ).execute()
        log.info(
            "%s: reachable=%s key_ok=%s models=%d chat_ok=%s %s",
            row["name"],
            row.get("reachable"),
            row.get("key_ok"),
            len(row["models"]),
            row.get("chat_ok"),
            row.get("error") or "",
        )
    bad = [r for r in rows if not r.get("chat_ok")]
    db.log_event(
        store,
        "warn" if bad else "info",
        "api",
        "api_probe",
        "API: " + ", ".join(f"{r['name']} {'OK' if r.get('chat_ok') else 'GAGAL'}" for r in rows)
        if rows
        else "API: tiada gateway dikonfigurasi",
        detail={
            r["slug"]: {"chat_ok": r.get("chat_ok"), "models": len(r["models"]), "error": r.get("error") or ""} for r in rows
        },
    )
    prune(store)
    return rows


def prune(store: Any, now: datetime | None = None) -> None:
    rows = store.table(db.SETTINGS).select("key,value").eq("key", SETTINGS_KEY).execute().data or []
    keep = int(((rows[0].get("value") or {}) if rows else {}).get("keep_days") or 90)
    cutoff = ((now or datetime.now(UTC)) - timedelta(days=keep)).isoformat()
    try:
        store.table(db.API_USAGE).delete().lt("created_at", cutoff).execute()
    except Exception as exc:  # noqa: BLE001 - pruning never fails a probe
        log.info("usage not pruned: %s", str(exc)[:120])


def attach(store: Any, area: str) -> None:
    """Make every AI call this run makes write a semasa_api_usage row. Never raises, never slows a call that failed."""

    def sink(rec: dict[str, Any]) -> None:
        try:
            slug, _name = slug_of(rec.get("base") or "")
            store.table(db.API_USAGE).insert(
                {
                    "gateway": slug,
                    "model": rec.get("model") or "",
                    "area": area,
                    "prompt_tokens": int(rec.get("prompt_tokens") or 0),
                    "completion_tokens": int(rec.get("completion_tokens") or 0),
                    "total_tokens": int(rec.get("total_tokens") or 0),
                    "ms": int(rec.get("ms") or 0),
                    "ok": bool(rec.get("ok")),
                    "error": str(rec.get("error") or "")[:200],
                }
            ).execute()
        except Exception as exc:  # noqa: BLE001 - the record is the lesser thing
            log.info("usage row not written: %s", str(exc)[:120])

    llm_mod.set_usage_sink(sink)


def _config(store: Any) -> tuple[dict[str, Any], LLMSettings, MediaSettings | None, list[dict[str, Any]]]:
    """(cfg, settings, media, extra): the page's AI slots over the GitHub configuration, the picture maker, and the gateways that
    are not in either (Gemini's next key, the providers Wan added). Shared by the full probe and the credit check."""
    cfg = ai_config.read(store)
    settings = ai_config.llm_settings(LLMSettings.load(), cfg)
    try:
        media = ai_config.media_settings(MediaSettings.load(), cfg)
    except Exception as exc:  # noqa: BLE001 - the image slot is optional to the probe
        log.info("media settings not loaded (%s); the picture maker is not probed", str(exc)[:120])
        media = None
    extra: list[dict[str, Any]] = []
    try:                                    # Gemini's next key, probed like any robot (supabase/061 may not be applied)
        from . import gemini_keys
        gem = gemini_keys.gateway(store)
        if gem:
            extra.append(gem)
    except Exception as exc:  # noqa: BLE001 - the other robots are probed all the same
        log.info("Gemini not probed: %s", str(exc)[:120])
    try:                                    # the providers Wan added (074 may not be applied): one row each, role "provider"
        from . import ai_providers
        provs = ai_providers.load(store)
        remember_providers(provs)
        extra += ai_providers.gateways(store, provs)
    except Exception as exc:  # noqa: BLE001
        log.info("AI providers not probed: %s", str(exc)[:120])
    return cfg, settings, media, extra


def credit_run(store: Any, gws: list[dict[str, Any]], timeout: float = 10, now: datetime | None = None) -> list[dict[str, Any]]:
    """The credit check alone (no models, no chat question): for each of Wan's three paid gateways this run holds a key for,
    read what is left and until when, and write it into that gateway's `balance`, leaving every other column of the row as the
    probe and the pulse wrote it. A gateway with no row yet (the 6-hourly probe has not met it) or no key is skipped, and said."""
    now = now or datetime.now(UTC)
    previous = last_balances(store)
    typed = api_credit.load_accounts(store)             # the account keys typed on the API credit page (supabase/096)
    if typed:
        log.info("account key typed in Semasa for: %s", ", ".join(typed))
    done = []
    for gw in gws:
        slug = gw["slug"]
        if slug not in api_credit.CREDIT_SLUGS or gw.get("provider") == "anthropic":
            continue
        if not gw.get("key"):
            log.info("%s: no key in this run, credit not read (%s)", slug, gw.get("blocked") or "no key set")
            continue
        bal = api_credit.check(gw, timeout=timeout, prev=previous.get(slug), now=now)
        hit = store.table(db.API_STATUS).update({"balance": bal}).eq("slug", slug).execute().data
        if not hit:
            log.info("%s: read, but there is no semasa_api_status row yet (the next full probe makes it)", slug)
        c = bal["credit"]
        log.info("%s: credit %s, left %s of %s, until %s, via %s%s", slug, c["status"], c["remaining"], c["total"],
                 c["expires_at"] or "-", c["source"] or "no endpoint", " (stale)" if c.get("stale") else "")
        done.append({"slug": slug, **c})
    return done


def credit_main() -> int:
    """`python -m semasa.api_status --credit-only`: cheap enough to run every 15 minutes (api-credit.yml)."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    store = db.client()
    cfg, settings, media, extra = _config(store)
    from . import ai_team
    off = ai_team.read_off(store)
    gws = [g for g in [*team(settings, media, LLMSettings.load(), cfg), *extra] if g["slug"] not in off]
    done = credit_run(store, gws, timeout=float(os.environ.get("CREDIT_TIMEOUT") or 10))
    for c in done:
        print(f"{c['slug']}: {c['status']} left={c['remaining']} total={c['total']} expires={c['expires_at'] or '-'} "
              f"source={c['source'] or 'none'}")
    if not done:
        print("no gateway of mireld / rootsys / kiosapi has a key in this run")
    from . import credit_alert
    for line in credit_alert.run(store):                # Telegram, once per change (Wan, 14 Dec 2026: "buat alert kredit")
        print(f"told on Telegram: {line}")
    return 0


def main() -> int:
    if "--credit-only" in sys.argv[1:]:
        return credit_main()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    store = db.client()
    cfg, settings, media, extra = _config(store)
    rows = run(store, settings, timeout=int(os.environ.get("LLM_TIMEOUT") or 30), media=media, github=LLMSettings.load(), cfg=cfg,
               extra=extra)
    # the probe just measured every robot: decide the order now, so the API tab shows the team the next run will use
    from . import ai_team
    live = ai_team.LIVE if ai_team.live_enabled() else None
    github = LLMSettings.load()
    ai_team.route(store, github, cfg, live=live)
    if (cfg or {}).get("motion"):                      # the motion writer has its own slot and its own decision
        ai_team.route(store, github, cfg, job="motion", live=live)
    try:                                    # Wan's ChatGPT login for Motion pictures: refresh it, record that it works
        from . import chatgpt_login
        login = chatgpt_login.Login(store)
        if login.connected() and "chatgpt" not in ai_team.read_off(store):
            print(login.check())
            row = login.probe_row()                 # ChatGPT as Wanshah 5 on the API page: its models and one real answer
            store.table(db.API_STATUS).upsert(row, on_conflict="slug").execute()
            print(f"ChatGPT: chat_ok={row.get('chat_ok')} model={row.get('model')} models={len(row['models'])} "
                  f"{row.get('error') or ''}")
        for line in chatgpt_login.check_accounts(store):     # the extra picture accounts (095): refreshed so they stay usable
            print(line)
    except Exception as exc:  # noqa: BLE001 - the check is a courtesy; the API tab's other rows must still be written
        log.info("ChatGPT login not checked: %s", str(exc)[:120])
    for r in rows:
        print(
            f"{r['name']}: reachable={r.get('reachable')} key_ok={r.get('key_ok')} chat_ok={r.get('chat_ok')} "
            f"models={len(r['models'])} model_listed={r.get('model_listed')} {r.get('error') or ''}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
