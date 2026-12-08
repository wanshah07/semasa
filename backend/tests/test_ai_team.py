"""The AI team router: who writes text, in what order, and why (semasa.ai_team)."""

from datetime import UTC, datetime, timedelta

from fakestore import FakeStore

from semasa import ai_config, ai_team, api_status, db
from semasa.config import LLMSettings, MediaSettings

NOW = datetime(2026, 10, 23, 6, 0, tzinfo=UTC)


def _github(**kw):
    base = dict(provider="openai", api_key="sk-root", base_url="https://rootsys.cloud/v1", model="gpt-4.1-mini", timeout=30,
                fallback_base_url="https://api.mireld.my/v1", fallback_key="mk-1", fallback_model="claude-sonnet-5.5")
    base.update(kw)
    return LLMSettings(**base)


def _media(**kw):
    base = dict(provider="openai", batch=1, max_attempts=1, poll_seconds=1, max_wait_image=60, max_wait_video=60,
                replicate_token=None, replicate_image_model="a/b", replicate_video_model="c/d",
                replicate_image_input_key="input_image", replicate_video_input_key="start_image", openai_key="kk-1",
                openai_base_url="https://api.openai.com/v1", openai_image_model="gpt-image-1", openai_video_model="sora-2",
                openai_image_size="1024x1024", openai_video_seconds="8", openai_video_size="1280x720")
    base.update(kw)
    return MediaSettings(**base)


def _probe(store, slug, *, chat_ok=True, chat_ms=800, age_h=1, error=""):
    store.tables.setdefault(db.API_STATUS, []).append({"slug": slug, "chat_ok": chat_ok, "chat_ms": chat_ms, "error": error,
                                                        "checked_at": (NOW - timedelta(hours=age_h)).isoformat()})


def _usage(store, slug, ms, ok=True, n=1, age_h=1, area="scrape"):
    for _ in range(n):
        store.tables.setdefault(db.API_USAGE, []).append({"gateway": slug, "ms": ms, "ok": ok, "area": area,
                                                           "created_at": (NOW - timedelta(hours=age_h)).isoformat()})


def _state(store):
    rows = [r for r in store.tables.get(db.SETTINGS, []) if r.get("key") == ai_team.STATE_KEY]
    return rows[0]["value"] if rows else None


def test_nothing_measured_keeps_the_configured_order():
    store = FakeStore()
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://rootsys.cloud/v1" and s.fallback_base_url == "https://api.mireld.my/v1"
    st = _state(store)["reader"]
    assert st["chosen"]["robot"] == "W1" and st["backup"]["robot"] == "W2" and st["why"] == "not measured yet"
    assert st["backup"]["name"] == "Wanshah 2"


def test_wans_priority_decides_who_writes_first_whatever_the_speed():
    """Wan, 8 Nov 2026: Rootsys > Mireld > KioskAPI > ChatGPT > Gemini. A slower robot higher up still goes first."""
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=2400)
    _probe(store, "mireld", chat_ms=600)
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://rootsys.cloud/v1" and s.api_key == "sk-root"
    assert s.fallback_base_url == "https://api.mireld.my/v1" and s.fallback_key == "mk-1"
    assert s.fallback_model == "claude-sonnet-5.5"
    assert _state(store)["reader"]["chosen"]["slug"] == "rootsys"
    ranks = [ai_team.priority_rank(x) for x in ("rootsys", "mireld", "kiosapi", "chatgpt", "gemini", "anything-else")]
    assert ranks == [0, 1, 2, 3, 4, 5]


def test_a_robot_that_fails_most_of_its_real_calls_loses_its_place_and_two_failures_are_not_enough():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=900)
    _usage(store, "rootsys", 9000, ok=False, n=3)          # failing in real work
    _usage(store, "mireld", 1000, n=3)
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://api.mireld.my/v1" and s.fallback_base_url == "https://rootsys.cloud/v1"
    # two failed calls are not enough to overrule the probe
    store2 = FakeStore()
    _probe(store2, "rootsys", chat_ms=300)
    _probe(store2, "mireld", chat_ms=900)
    _usage(store2, "rootsys", 9000, ok=False, n=2)
    assert ai_team.route(store2, _github(), {}, NOW).base_url == "https://rootsys.cloud/v1"
    # being slow is not being down: Wan's order stands
    store3 = FakeStore()
    _probe(store3, "rootsys", chat_ms=300)
    _probe(store3, "mireld", chat_ms=900)
    _usage(store3, "rootsys", 9000, n=3)
    _usage(store3, "mireld", 1000, n=3)
    assert ai_team.route(store3, _github(), {}, NOW).base_url == "https://rootsys.cloud/v1"


def test_a_robot_the_probe_found_down_goes_last_but_is_still_a_backup():
    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=100, error="402 overage limit")
    _probe(store, "mireld", chat_ms=1500)
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://api.mireld.my/v1" and s.fallback_base_url == "https://rootsys.cloud/v1"
    assert _state(store)["reader"]["order"][1]["why"].startswith("down: 402")


def test_a_stale_probe_says_nothing_about_now():
    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=100, age_h=30)
    _probe(store, "mireld", chat_ms=1500, age_h=30)
    assert ai_team.route(store, _github(), {}, NOW).base_url == "https://rootsys.cloud/v1"


def test_more_than_half_failed_calls_is_down():
    store = FakeStore()
    _usage(store, "rootsys", 500, ok=False, n=4)
    _usage(store, "rootsys", 500, ok=True, n=2)
    _usage(store, "mireld", 3000, ok=True, n=3)
    assert ai_team.route(store, _github(), {}, NOW).base_url == "https://api.mireld.my/v1"


def test_a_pin_goes_first_while_healthy_and_its_model_is_used():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=3000)
    store.tables[db.SETTINGS] = [{"key": "ai_team", "value": {"pins": {"reader": {"gateway": "mireld", "model": "gpt-4.1"}}}}]
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://api.mireld.my/v1" and s.model == "gpt-4.1"
    assert _state(store)["reader"]["why"].startswith("pinned")


def test_a_pinned_robot_that_is_down_is_switched_away_from():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ok=False, chat_ms=10, error="502")
    store.tables[db.SETTINGS] = [{"key": "ai_team", "value": {"pins": {"reader": {"gateway": "mireld"}}}}]
    s = ai_team.route(store, _github(), {}, NOW)
    assert s.base_url == "https://rootsys.cloud/v1"
    assert "switched away" in _state(store)["reader"]["order"][-1]["why"]


def test_an_image_gateway_on_the_reader_slot_never_writes_text():
    """Screenshot 54, 23 Oct 2026: the reader slot was kiosapi.com + gpt-image-2 and every text call answered 400."""
    store = FakeStore()
    cfg = {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-image-2",
                      "api_key": "kk-1", "key_host": "kiosapi.com"}}
    s = ai_team.route(store, _github(), cfg, NOW)
    assert s.base_url == "https://rootsys.cloud/v1" and s.api_key == "sk-root" and not s.blocked
    st = _state(store)["reader"]
    assert st["skipped"][0]["robot"] == "W3" and "image model" in st["skipped"][0]["why"]
    assert [o["slug"] for o in st["order"]] == ["rootsys", "mireld"]


def test_an_image_model_on_a_text_host_is_skipped_too():
    cands = ai_team.candidates(_github(model="flux-1-schnell"), {})
    assert "image model" in cands[0]["blocked"] and not cands[1]["blocked"]


def test_the_pages_reader_key_is_a_candidate_with_its_own_key():
    store = FakeStore()
    _probe(store, "openai", chat_ms=200)
    _probe(store, "rootsys", chat_ms=900)
    cfg = {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
                      "api_key": "sk-page", "key_host": "api.openai.com"}}
    s = ai_team.route(store, _github(), cfg, NOW)
    assert s.base_url == "https://rootsys.cloud/v1", "Wan's order: rootsys first, a robot he has not ranked after the ranked ones"
    assert s.fallback_base_url == "https://api.mireld.my/v1", "the backup is the next of Wan's order, Mireld"
    page = next(x for x in s.chain if x["slug"] == "openai")
    assert page["key"] == "sk-page" and page["model"] == "gpt-4o-mini", "the page's key is still its own candidate"
    # a key saved for another host is not carried to this one
    cfg["reader"]["key_host"] = "evil.example"
    assert ai_team.route(store, _github(), cfg, NOW).base_url == "https://rootsys.cloud/v1"


def test_no_usable_robot_keeps_the_blocked_reason_for_why_off():
    store = FakeStore()
    cfg = {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-image-2",
                      "api_key": "kk-1", "key_host": "kiosapi.com"}}
    s = ai_team.route(store, _github(api_key=None, fallback_key=None), cfg, NOW)
    assert "image model" in s.blocked
    assert _state(store)["reader"]["chosen"] is None


def test_an_anthropic_robot_is_never_the_openai_dialect_backup():
    store = FakeStore()
    _probe(store, "mireld", chat_ms=100)
    _probe(store, "anthropic", chat_ms=900)
    g = _github(provider="anthropic", base_url="https://api.anthropic.com", model="claude-haiku-4-5")
    s = ai_team.route(store, g, {}, NOW)
    assert s.base_url == "https://api.mireld.my/v1" and s.fallback_base_url == ""


def test_a_store_that_cannot_be_read_changes_nothing():
    class Broken:
        def table(self, *_a):
            raise RuntimeError("down")
    s = ai_team.route(Broken(), _github(), {}, NOW)
    assert s.base_url == "https://rootsys.cloud/v1" and s.fallback_base_url == "https://api.mireld.my/v1"


def test_llm_for_and_media_for_go_through_the_router(monkeypatch):
    store = FakeStore()
    _probe(store, "mireld", chat_ms=100)
    _probe(store, "rootsys", chat_ms=900)
    monkeypatch.setattr(LLMSettings, "load", classmethod(lambda cls: _github()))
    assert ai_config.llm_for(store).base_url == "https://rootsys.cloud/v1", "Wan's order, not the faster Mireld"
    pin = {"image_gen": {"gateway": "kiosapi", "model": "gpt-image-2"}}
    store.tables[db.SETTINGS] = [{"key": "ai_team", "value": {"pins": pin}}]
    m = _media(openai_base_url="https://kiosapi.com/v1")
    assert ai_team.route_media(store, m).openai_image_model == "gpt-image-2"
    m = _media(openai_base_url="https://api.openai.com/v1")
    assert ai_team.route_media(store, m).openai_image_model == "gpt-image-1", "a pin for KiosAPI does not move OpenAI"


def test_the_probe_lists_the_painter_without_a_chat_question(monkeypatch):
    posted = []

    class R:
        def __init__(self, status, body):
            self.status_code, self._b, self.text = status, body, str(body)

        def json(self):
            return self._b

    monkeypatch.setattr(api_status.requests, "get",
                        lambda url, **k: R(200, {"data": [{"id": "gpt-image-2"}]}) if url.endswith("/models") else R(404, {}))
    monkeypatch.setattr(api_status.requests, "post", lambda url, **k: posted.append(url) or R(400, "not supported"))
    m = _media(openai_base_url="https://kiosapi.com/v1", openai_image_model="gpt-image-2")
    gws = api_status.gateways(_github(fallback_key=None), m)
    assert [(g["slug"], g["role"]) for g in gws] == [("rootsys", "primary"), ("kiosapi", "image")]
    row = api_status.probe(gws[1])
    assert row["chat_ok"] is True and row["model_listed"] is True and row["error"] == "" and posted == []


def test_kiosapi_may_write_text_with_a_text_model_and_takes_its_place_in_wans_order():
    """Wan's reader slot is kiosapi.com + gpt-5.6-sol: a chat model on a gateway that also draws pictures. Judging by the host
    skipped his own text model; the model's name is what decides."""
    store = FakeStore()
    _probe(store, "kiosapi", chat_ms=300)
    _probe(store, "rootsys", chat_ms=2400)
    cfg = {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-5.6-sol",
                      "api_key": "kk-1", "key_host": "kiosapi.com"}}
    s = ai_team.route(store, _github(), cfg, NOW)
    assert s.base_url == "https://rootsys.cloud/v1", "rootsys and Mireld come before KiosAPI"
    kios = next(x for x in s.chain if x["slug"] == "kiosapi")
    assert kios["model"] == "gpt-5.6-sol" and kios["key"] == "kk-1" and kios["robot"] == "W3"
    st = _state(store)["reader"]
    assert [o["slug"] for o in st["order"]] == ["rootsys", "mireld", "kiosapi"] and st["skipped"] == []


def test_the_motion_job_asks_the_motion_api_first_then_the_team():
    store = FakeStore()
    _probe(store, "mireld", chat_ms=100)
    _probe(store, "rootsys", chat_ms=200)
    _probe(store, "kiosapi", chat_ms=900)
    cfg = {"motion": {"slot": "motion", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-5.6-sol",
                      "api_key": "kk-1", "key_host": "kiosapi.com"}}
    s = ai_team.route(store, _github(), cfg, NOW, job="motion")
    assert s.base_url == "https://kiosapi.com/v1" and s.model == "gpt-5.6-sol", "its own API first even though slower"
    assert s.fallback_base_url == "https://rootsys.cloud/v1", "after it, Wan's order: rootsys then Mireld"
    st = _state(store)["motion"]
    assert st["chosen"]["slug"] == "kiosapi" and [o["slug"] for o in st["order"]] == ["kiosapi", "rootsys", "mireld"]
    # the reader job ignores the motion slot
    assert ai_team.route(store, _github(), cfg, NOW).base_url == "https://rootsys.cloud/v1"
    assert _state(store)["reader"]["order"][0]["slug"] == "rootsys"
    # the motion API down: the team answers
    _probe(store, "kiosapi", chat_ok=False, chat_ms=50, error="402 overage")
    store.tables[db.API_STATUS] = [r for r in store.tables[db.API_STATUS] if not (r["slug"] == "kiosapi" and r["chat_ok"])]
    assert ai_team.route(store, _github(), cfg, NOW, job="motion").base_url == "https://rootsys.cloud/v1"


class FakeLive:
    """A stand-in for ai_team.Live: `works` is {(slug, model): ms}; any other model answers 502. Counts every question."""

    def __init__(self, works, listed=None):
        self.works, self.listed, self.asked, self.listings = works, listed or {}, [], 0

    def chat(self, c, model, timeout=12):
        self.asked.append((c["slug"], model))
        ms = self.works.get((c["slug"], model))
        return (True, ms, "") if ms is not None else (False, 40, "502 Service temporarily unavailable")

    def models(self, c, timeout=12):
        self.listings += 1
        return self.listed.get(c["slug"], [])


def _pin(store, job, gateway, model=""):
    store.tables[db.SETTINGS] = [{"key": "ai_team", "value": {"pins": {job: {"gateway": gateway, "model": model}}}}]


def test_a_pinned_model_is_asked_itself_and_beats_the_probe_of_another_model():
    # Wan, 31 Oct 2026: "why I cannot change the model". rootsys's probe model (kimi-k3.1-pro) answered 502, so the router wrote
    # the whole gateway off and the pin to glm-5.3 on it was thrown away without a single question.
    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=40, error="502 Service temporarily unavailable")
    _probe(store, "mireld", chat_ms=20510)
    _pin(store, "reader", "rootsys", "glm-5.3")
    live = FakeLive({("rootsys", "glm-5.3"): 900})
    s = ai_team.route(store, _github(), {}, NOW, live=live)
    assert s.base_url == "https://rootsys.cloud/v1" and s.model == "glm-5.3", "the pinned model is the one that writes"
    assert live.asked == [("rootsys", "glm-5.3")], "only the pinned model was asked: nothing else was needed"
    st = _state(store)["reader"]
    assert st["chosen"]["model"] == "glm-5.3" and st["why"].startswith("pinned") and "900 ms" in st["why"]
    assert st["live"]["answers"]["rootsys|glm-5.3"]["ok"] is True


def test_a_pinned_model_that_does_not_answer_live_is_switched_away_from_and_says_why():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=2000)
    _pin(store, "reader", "rootsys", "glm-5.3")
    live = FakeLive({})
    s = ai_team.route(store, _github(), {}, NOW, live=live)
    assert s.base_url == "https://api.mireld.my/v1", "the pinned robot is skipped, the next one writes"
    why = [o["why"] for o in _state(store)["reader"]["order"] if o["slug"] == "rootsys"][0]
    assert "pinned model glm-5.3 answered 502" in why and "switched away" in why


def test_auto_searches_the_live_model_list_when_the_configured_model_is_down():
    # Wan: "make sure for auto model search is live"
    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=40, error="502")
    _probe(store, "mireld", chat_ms=5000)
    _usage(store, "rootsys", 800, ok=True, n=2)
    store.tables[db.API_USAGE][0].update(model="glm-5.3", area="scrape")
    store.tables[db.API_USAGE][1].update(model="glm-5.3", area="scrape")
    listed = {"rootsys": ["glm-5.3", "text-embedding-3", "gpt-image-2", "kimi-k3.1-pro"]}
    live = FakeLive({("rootsys", "glm-5.3"): 700}, listed=listed)
    s = ai_team.route(store, _github(model="kimi-k3.1-pro"), {}, NOW, live=live)
    assert s.base_url == "https://rootsys.cloud/v1" and s.model == "glm-5.3", "a working model was found live, not given up on"
    assert live.asked == [("rootsys", "kimi-k3.1-pro"), ("rootsys", "glm-5.3")], "the configured model, then what answered before"
    st = _state(store)["reader"]
    assert st["live"]["found"] == {"rootsys": "glm-5.3"} and "found by a live search" in st["why"]


def test_auto_goes_to_the_gateways_own_list_when_nothing_has_answered_before_and_skips_pictures_and_embeddings():
    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=40, error="502")
    _probe(store, "mireld", chat_ms=5000)
    listed = {"rootsys": ["gpt-image-2", "text-embedding-3", "glm-5.2", "glm-5.3"]}
    live = FakeLive({("rootsys", "glm-5.3"): 650}, listed=listed)
    s = ai_team.route(store, _github(model="kimi-k3.1-pro"), {}, NOW, live=live)
    assert live.listings == 1 and s.model == "glm-5.3"
    assert [m for _, m in live.asked] == ["kimi-k3.1-pro", "glm-5.2", "glm-5.3"], "never a picture or embedding model, at most 3"
    assert _state(store)["reader"]["live"]["searched"]["rootsys"] == ["kimi-k3.1-pro", "glm-5.2", "glm-5.3"]


def test_a_gateway_known_to_work_is_not_asked_and_an_answer_is_remembered_for_ten_minutes():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=2000)
    live = FakeLive({})
    ai_team.route(store, _github(), {}, NOW, live=live)
    assert live.asked == [], "a fresh, healthy probe needs no live question"
    # now rootsys is down: the first decision asks, the second (5 minutes later) reuses the answers
    store2 = FakeStore()
    _probe(store2, "rootsys", chat_ok=False, chat_ms=40, error="502")
    _probe(store2, "mireld", chat_ms=2000)
    live2 = FakeLive({})
    ai_team.route(store2, _github(model="kimi-k3.1-pro"), {}, NOW, live=live2)
    first = len(live2.asked)
    assert first >= 1
    ai_team.route(store2, _github(model="kimi-k3.1-pro"), {}, NOW + timedelta(minutes=5), live=live2)
    assert len(live2.asked) == first, "the same questions are not asked again inside ten minutes"
    ai_team.route(store2, _github(model="kimi-k3.1-pro"), {}, NOW + timedelta(minutes=11), live=live2)
    assert len(live2.asked) > first, "after ten minutes they are asked again"


def test_a_live_check_that_breaks_never_breaks_the_decision():
    class Broken(FakeLive):
        def chat(self, c, model, timeout=12):
            raise RuntimeError("socket on fire")

    store = FakeStore()
    _probe(store, "rootsys", chat_ok=False, chat_ms=40, error="502")
    _probe(store, "mireld", chat_ms=2000)
    s = ai_team.route(store, _github(), {}, NOW, live=Broken({}))
    assert s.base_url == "https://api.mireld.my/v1", "the measured order stands"


def test_live_questions_are_off_under_test_and_on_otherwise(monkeypatch):
    assert ai_team.live_enabled() is False
    monkeypatch.delenv("AI_TEAM_LIVE")
    assert ai_team.live_enabled() is True


def test_probe_and_pulse_rows_are_checks_not_work_and_never_rank_a_robot():
    """The 5-minute edge-function pulse writes a usage row every time it asks; 576 five-token answers in 48 h would make a
    gateway read as fast (or as failing) whatever its real work did."""
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=900)
    _usage(store, "rootsys", 50, ok=False, n=20, area="pulse")      # a pulse that kept failing
    _usage(store, "mireld", 10, ok=True, n=20, area="pulse")         # a pulse that answered fast
    _usage(store, "mireld", 10, ok=True, n=3, area="probe")
    hl = ai_team.health(store, NOW)
    assert hl["rootsys"]["calls"] == 0 and hl["mireld"]["calls"] == 0 and hl["mireld"]["models_ok"] == []
    assert ai_team.route(store, _github(), {}, NOW).base_url == "https://rootsys.cloud/v1", "the probe decides, as before"


# --- the full chain (feature C, 8 Nov 2026: every backend AI call falls over to another live robot) -------------------

def _kios_reader():
    return {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-5.6-sol",
                       "api_key": "kk-1", "key_host": "kiosapi.com"}}


def test_chain_is_the_whole_team_healthy_pin_first_and_a_down_robot_last():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "kiosapi", chat_ms=2000)
    _probe(store, "mireld", chat_ok=False, chat_ms=10, error="502")
    _pin(store, "reader", "kiosapi", "gpt-5.6-sol")
    links = ai_team.chain(store, _github(), _kios_reader(), NOW)
    assert [c["slug"] for c in links] == ["kiosapi", "rootsys", "mireld"]
    assert links[0]["pinned"] and links[0]["healthy"] and not links[-1]["healthy"]
    assert links[0]["vision_model"] == "gpt-5.6-sol", "KiosAPI reads pictures with its own model"
    assert links[1]["vision_model"] == "" and links[2]["vision_model"] == "", "rootsys and Mireld are text robots here"
    assert all(c["key"] for c in links)
    st = _state(store)["reader"]
    assert st["chain"] == ["kiosapi", "rootsys", "mireld"] and st["chosen"]["slug"] == "kiosapi"


def test_route_carries_the_chain_and_keeps_its_two_writer_shape():
    store = FakeStore()
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "kiosapi", chat_ms=2000)
    _probe(store, "mireld", chat_ms=900)
    s = ai_team.route(store, _github(), _kios_reader(), NOW)
    assert s.base_url == "https://rootsys.cloud/v1" and s.fallback_base_url == "https://api.mireld.my/v1"
    assert [c["slug"] for c in s.chain] == ["rootsys", "mireld", "kiosapi"]
    assert s.chain[0]["key"] == "sk-root" and s.chain[2]["key"] == "kk-1"
    from semasa.llm import LLM
    assert [x["label"] for x in LLM(s).links] == ["primary", "backup", "kiosapi"]


def test_chain_excludes_gemini_for_the_reader_and_includes_it_for_an_allowed_job():
    from semasa import gemini_keys
    store = FakeStore(**{gemini_keys.TABLE: [{"id": "g1", "api_key": "AIza-1", "enabled": True, "status": "new",
                                               "cooldown_until": None, "last_ok_at": None, "calls": 0, "failures": 0}]})
    _probe(store, "rootsys", chat_ms=300)
    _probe(store, "mireld", chat_ms=900)
    assert "gemini" not in [c["slug"] for c in ai_team.chain(store, _github(), {}, NOW)], "reader is not a Gemini job"
    links = ai_team.chain(store, _github(), {}, NOW, job="ideas")
    assert [c["slug"] for c in links][-1] == "gemini" and links[-1]["key"] == "AIza-1"
    assert links[-1]["vision_model"] == links[-1]["model"], "Gemini reads pictures"
    assert links[-1]["base_url"] == gemini_keys.BASE, "the key goes to Google's host only"


def test_chain_keeps_an_anthropic_robot_as_a_link_where_route_cannot_make_it_the_backup():
    store = FakeStore()
    _probe(store, "mireld", chat_ms=100)
    _probe(store, "anthropic", chat_ms=900)
    g = _github(provider="anthropic", base_url="https://api.anthropic.com", model="claude-haiku-4-5")
    links = ai_team.chain(store, g, {}, NOW)
    assert [(c["slug"], c["provider"]) for c in links] == [("mireld", "openai"), ("anthropic", "anthropic")]
    s = ai_team.route(store, g, {}, NOW)
    assert s.fallback_base_url == "" and [c["slug"] for c in s.chain] == ["mireld", "anthropic"]


def test_chain_with_no_usable_robot_is_empty_and_says_why():
    store = FakeStore()
    cfg = {"reader": {"slot": "reader", "provider": "openai", "base_url": "https://kiosapi.com/v1", "model": "gpt-image-2",
                      "api_key": "kk-1", "key_host": "kiosapi.com"}}
    assert ai_team.chain(store, _github(api_key=None, fallback_key=None), cfg, NOW) == []
    assert "image model" in _state(store)["reader"]["why"]


def test_chatgpt_joins_the_chain_for_a_worker_job_with_its_login_as_the_key_and_a_refused_model_keeps_it_out():
    from semasa import chatgpt_login as cl
    store = FakeStore(**{cl.TABLE: [{"id": "main", "auth": {"tokens": {"access_token": "a", "refresh_token": "r"}},
                                     "enabled": True, "model": "gpt-5.5"}]})
    links = ai_team.chain(store, _github(), {}, NOW, job="ideas")
    gpt = next(c for c in links if c["slug"] == "chatgpt")
    assert gpt["provider"] == "chatgpt" and isinstance(gpt["key"], cl.Login) and gpt["vision_model"] == "gpt-5.5"
    s = ai_team.route(store, _github(), {}, NOW, job="ideas")
    assert any(x["slug"] == "chatgpt" and x["provider"] == "chatgpt" for x in s.chain)
    refused = FakeStore(**{cl.TABLE: store.tables[cl.TABLE]})
    refused.tables[db.API_STATUS] = [{"slug": "chatgpt", "chat_ok": False, "checked_at": (NOW - timedelta(hours=1)).isoformat(),
                                      "error": "ChatGPT refused the model (400): The 'gpt-5.5' model is not supported when using "
                                               "Codex with a ChatGPT account."}]
    assert not any(c["slug"] == "chatgpt" for c in ai_team.chain(refused, _github(), {}, NOW, job="ideas"))
    assert any(c["slug"] == "chatgpt" for c in ai_team.chain(store, _github(), {}, NOW, job="reader")), "the reader job too"
    chat = ai_team.chain(store, _github(), {}, NOW, job="chat")
    assert not any(c["slug"] == "chatgpt" for c in chat), "chat is the edge function's"


# ------------------------------------------------ Wanshah 2 (Mireld) as a picture maker (Wan, 9 Nov 2026)
def _pin_picture(store, gateway, model):
    pins = {"image_gen": {"gateway": gateway, "model": model}}
    store.tables.setdefault(db.SETTINGS, []).append({"key": "ai_team", "value": {"pins": pins}})


def test_mireld_is_a_robot_that_can_draw():
    assert "make_image" in ai_team.ROBOTS["mireld"]["does"]


def test_a_picture_pin_on_mireld_draws_through_mireld_with_mirelds_own_key():
    store = FakeStore()
    _pin_picture(store, "mireld", "gpt-image-2.5")
    s = ai_team.route_media(store, _media(openai_base_url="https://kiosapi.com/v1", openai_key="kk-kios"), _github(), {})
    assert s.provider == "openai" and s.openai_base_url == "https://api.mireld.my/v1"
    assert s.openai_key == "mk-1" and s.openai_image_model == "gpt-image-2.5"
    assert s.openai_key != "kk-kios", "the other gateway's key never follows to Mireld"


def test_a_picture_pin_on_a_robot_with_no_key_here_leaves_the_saved_provider():
    store = FakeStore()
    _pin_picture(store, "mireld", "gpt-image-2.5")
    keyless = _github(fallback_key=None)
    s = ai_team.route_media(store, _media(openai_base_url="https://kiosapi.com/v1", openai_key="kk-kios"), keyless, {})
    assert s.openai_base_url == "https://kiosapi.com/v1" and s.openai_key == "kk-kios" and s.openai_image_model == "gpt-image-1"


def test_a_picture_pin_on_the_current_gateway_only_changes_the_model():
    store = FakeStore()
    _pin_picture(store, "kiosapi", "gpt-image-2.5")
    s = ai_team.route_media(store, _media(openai_base_url="https://kiosapi.com/v1", openai_key="kk-kios"), _github(), {})
    assert s.openai_base_url == "https://kiosapi.com/v1" and s.openai_key == "kk-kios" and s.openai_image_model == "gpt-image-2.5"


# ------------------------------------------- a robot's own default model (Wan, 9 Nov 2026: "allow me to adjust model mireld")
def _chosen(store, models):
    store.tables.setdefault(db.SETTINGS, []).append({"key": ai_team.SETTINGS_KEY, "value": {"pins": {}, "models": models}})


def test_the_chosen_default_model_replaces_the_configured_one_in_the_chain():
    store = FakeStore()
    _chosen(store, {"mireld": "claude-fable-5.1"})
    links = ai_team.chain(store, _github(), {}, NOW)
    by = {c["slug"]: c for c in links}
    assert by["mireld"]["model"] == "claude-fable-5.1"
    assert by["rootsys"]["model"] == "gpt-4.1-mini", "a robot with no choice keeps its configured model"


def test_no_choice_or_a_blank_one_changes_nothing():
    store = FakeStore()
    _chosen(store, {"mireld": "  ", "rootsys": 5})
    assert ai_team.read_models(store) == {}
    by = {c["slug"]: c for c in ai_team.chain(store, _github(), {}, NOW)}
    assert by["mireld"]["model"] == "claude-sonnet-5.5"


def test_a_block_that_was_about_the_old_model_goes_with_it_but_a_host_block_stays():
    image_block = ai_team.cannot_write_text("x", "gpt-image-2")
    cands = [{"slug": "kiosapi", "base_url": "https://kiosapi.com/v1", "model": "gpt-image-2", "blocked": image_block},
             {"slug": "mireld", "base_url": "https://api.mireld.my/v1", "model": "kimi-k3", "blocked": "host not allowed"}]
    out = ai_team.apply_models(cands, {"kiosapi": "gpt-5.6-sol", "mireld": "claude-fable-5.1"})
    assert out[0]["model"] == "gpt-5.6-sol" and out[0]["blocked"] == ""
    assert out[1]["model"] == "claude-fable-5.1" and out[1]["blocked"] == "host not allowed"


def test_the_probe_asks_the_chosen_model(monkeypatch):
    store = FakeStore()
    _chosen(store, {"mireld": "claude-fable-5.1"})
    asked = []

    def fake_probe(gw, timeout):
        asked.append((gw["slug"], gw["model"]))
        return {"slug": gw["slug"], "name": gw["slug"], "model": gw["model"], "reachable": True, "key_ok": True, "chat_ok": True,
                "chat_ms": 100, "checked_at": NOW.isoformat(), "models": [], "error": ""}
    monkeypatch.setattr(api_status, "probe", fake_probe)
    api_status.run(store, _github(), github=_github(), cfg={})
    assert ("mireld", "claude-fable-5.1") in asked


# ------------------------------------------------ Wanshah 1 reads pictures (Wan, 11 Nov 2026)
def _pin_reader_of_pictures(store, gateway, model):
    pins = {"image_reader": {"gateway": gateway, "model": model}}
    store.tables.setdefault(db.SETTINGS, []).append({"key": "ai_team", "value": {"pins": pins}})


def test_wanshah_1_reads_pictures_with_the_model_pinned_for_it_and_never_with_its_writer_model():
    assert "read_image" in ai_team.ROBOTS["rootsys"]["does"]
    store = FakeStore()
    plain = ai_team.route(store, _github(), {}, NOW)
    link = next(x for x in plain.chain if x["slug"] == "rootsys")
    assert link["vision_model"] == "", "a text model that was never shown to see is not sent a picture"
    assert not plain.vision_reader_model
    _pin_reader_of_pictures(store, "rootsys", "kimi-k3.1-pro")
    s = ai_team.route(store, _github(), {}, NOW)
    assert (s.vision_base_url, s.vision_key, s.vision_reader_model) == ("https://rootsys.cloud/v1", "sk-root", "kimi-k3.1-pro")
    assert s.model != "kimi-k3.1-pro", "the pin changes the picture reader only, the writer is untouched"
    assert s.vision_key != "mk-1", "Mireld's key never goes to rootsys"


def test_a_page_picture_reader_does_not_leave_the_first_link_with_the_page_readers_model():
    # 7 Dec 2026: the page's writer slot named a RootSys model ("admingay"), the team put Claude first, and because a page
    # picture reader was also set, the first link kept the RootSys model name: Anthropic answered 404 on every picture read.
    cfg = {"reader": {"provider": "openai", "base_url": "https://old.example/v1", "model": "page-reader-model"},
           "image_reader": {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o",
                            "api_key": "sk-img", "key_host": "api.openai.com"}}
    s = ai_team.route(FakeStore(), _github(), cfg, NOW)
    assert s.vision_reader_model == "gpt-4o", "the page's own picture reader is still the first one asked"
    assert s.model != "page-reader-model", "the team moved the writer off the page's model"
    assert s.vision_model == s.model, "the first link reads a picture with its own model, not the page reader's"


def test_a_picture_pin_with_no_model_on_wanshah_1_reads_nothing_until_a_model_is_picked():
    store = FakeStore()
    _pin_reader_of_pictures(store, "rootsys", "")
    assert not ai_team.route(store, _github(), {}, NOW).vision_reader_model


# ------------------------------------------------ reasoning effort per model (Wan, 11 Nov 2026)
def _efforts(store, efforts):
    store.tables.setdefault(db.SETTINGS, []).append({"key": "ai_team", "value": {"efforts": efforts}})


def test_the_effort_chosen_for_a_model_reaches_the_settings_as_host_and_model():
    store = FakeStore()
    _efforts(store, {"rootsys|gpt-4.1-mini": "High", "mireld|claude-sonnet-5.5": "xhigh", "mireld|gpt-x": "low",
                     "rootsys|junk": "ludicrous", "kiosapi|gpt-image-2": "low"})
    s = ai_team.route(store, _github(), {}, NOW)
    assert dict(s.efforts) == {"rootsys.cloud|gpt-4.1-mini": "high", "api.mireld.my|claude-sonnet-5.5": "xhigh"}, \
        "only models a call can reach, only the four known levels"


def test_no_effort_chosen_means_nothing_is_set():
    assert ai_team.route(FakeStore(), _github(), {}, NOW).efforts == ()


def test_the_effort_of_the_pinned_picture_reader_model_is_kept():
    store = FakeStore()
    store.tables.setdefault(db.SETTINGS, []).append({"key": "ai_team", "value": {
        "pins": {"image_reader": {"gateway": "rootsys", "model": "kimi-k3.1-pro"}},
        "efforts": {"rootsys|kimi-k3.1-pro": "medium"}}})
    assert dict(ai_team.route(store, _github(), {}, NOW).efforts) == {"rootsys.cloud|kimi-k3.1-pro": "medium"}


# ---- ChatGPT is asked live through its login, never as an OpenAI gateway (24 Nov 2026) -------------------------------

def test_the_live_question_for_chatgpt_goes_through_the_login_and_never_to_chat_completions(monkeypatch):
    from semasa import api_status

    class Login:
        def __init__(self, answer="OK", exc=None):
            self.answer, self.exc, self.asked = answer, exc, []

        def write(self, system, user, *, model, timeout):
            self.asked.append((model, timeout))
            if self.exc:
                raise self.exc
            return self.answer

        def models(self):
            return ["gpt-6.2-sol", "gpt-6.1-sol"]

    def boom(*a, **k):
        raise AssertionError("ChatGPT must not be asked as an OpenAI gateway")

    monkeypatch.setattr(api_status, "_chat", boom)
    monkeypatch.setattr(api_status, "_models", boom)
    login = Login()
    c = {"provider": "chatgpt", "base_url": "https://chatgpt.com/backend-api/codex", "key": login, "slug": "chatgpt"}
    ok, ms, err = ai_team.LIVE.chat(c, "gpt-6.2-sol")
    assert ok is True and err == "" and isinstance(ms, int)
    assert login.asked == [("gpt-6.2-sol", 30)]                       # the login's own road, with time to answer
    assert ai_team.LIVE.models(c) == ["gpt-6.2-sol", "gpt-6.1-sol"]
    refused = Login(exc=RuntimeError("the account refuses this model"))
    ok, _ms, err = ai_team.LIVE.chat({**c, "key": refused}, "gpt-x")
    assert ok is False and "refuses" in err
    assert ai_team.LIVE.chat({**c, "key": Login(answer="  ")}, "gpt-6.2-sol")[0] is False      # an empty answer is not live
