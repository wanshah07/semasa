"""The API page's list reaches every worker (Wan, 28 Dec 2026: "let me remove, off/on, and organize the API interface")."""

from fakestore import FakeStore
from test_ai_team import NOW, _github, _media, _probe

from semasa import ai_team, api_status, chatgpt_login, credit_alert, db, gemini_keys, health, media_generator, telegram_tools
from semasa.llm import LLM

ROOT, MIRELD = "https://rootsys.cloud/v1", "https://api.mireld.my/v1"


def _store(**team):
    s = FakeStore(**{db.SETTINGS: [{"key": "ai_team", "value": team},
                                   {"key": "gemini", "value": {"enabled": True, "images": True}}],
                     "semasa_gemini_keys": [{"id": "g", "api_key": "AIza-1", "enabled": True, "status": "ok"}],
                     "semasa_chatgpt_auth": [{"id": "main", "enabled": True, "auth": {"tokens": {"refresh_token": "rt"}}}],
                     "semasa_chatgpt_accounts": [{"id": "acc1", "enabled": True, "auth": {"tokens": {"refresh_token": "r2"}}}]})
    _probe(s, "rootsys")
    _probe(s, "mireld")
    return s


def _writers(s):
    return [c["slug"] for c in ai_team.chain(s, _github(), {}, NOW)]


def test_the_order_wan_arranged_decides_who_is_asked_first():
    assert _writers(_store())[:2] == ["rootsys", "mireld"], "until he arranges it: as before"
    assert _writers(_store(order=["mireld", "rootsys"]))[:2] == ["mireld", "rootsys"]
    down = _store(order=["mireld", "rootsys"])
    down.tables[db.API_STATUS][1].update(chat_ok=False, error="429")
    assert _writers(down)[0] == "rootsys", "one that does not answer is still passed over"
    pinned = _store(order=["mireld", "rootsys"], pins={"reader": {"gateway": "rootsys", "model": ""}})
    assert _writers(pinned)[0] == "rootsys", "a pin for one job still wins for that job"


def test_an_api_switched_off_or_removed_is_asked_by_no_writer():
    pin = {"reader": {"gateway": "rootsys"}}
    for team in ({"off": ["rootsys"]}, {"removed": ["rootsys"]}, {"off": ["rootsys"], "pins": pin}):
        s = ai_team.route(_store(**team), _github(), {}, NOW)
        assert s.base_url == MIRELD and all(c["base_url"] != ROOT for c in s.chain) and s.fallback_base_url != ROOT, team


def test_with_everything_off_no_key_is_used_and_the_reason_is_said():
    s = ai_team.route(_store(off=["rootsys", "mireld", "chatgpt", "gemini"]), _github(), {}, NOW)
    assert not s.api_key and not s.fallback_key and not s.chain
    assert LLM(s).why_off() == ai_team.OFF_WHY


def test_a_picture_reader_that_is_off_is_not_read_with():
    s = ai_team.without_off(_github(vision_provider="openai", vision_base_url="https://kiosapi.com/v1", vision_key="k",
                                    vision_reader_model="m"), frozenset({"kiosapi"}))
    assert not s.vision_key and not s.vision_base_url and s.api_key == "sk-root"


def test_pictures_leave_a_switched_off_maker_out():
    kios = _media(openai_base_url="https://kiosapi.com/v1")
    on, off = _store(), _store(off=["kiosapi", "gemini", "chatgpt"])
    assert {"chatgpt", "openai"} <= set(media_generator.provider_chain(kios, "openai", store=on, explicit=False))
    assert not any(media_generator.has_credentials(n, kios, off) for n in ("openai", "gemini", "chatgpt"))
    assert ai_team.route_media(off, kios).openai_key is None and ai_team.route_media(on, kios).openai_key == "kk-1"
    assert chatgpt_login.picture_logins(off, NOW) == [] and len(chatgpt_login.picture_logins(on, NOW)) == 2
    assert chatgpt_login.candidate(off, "reader", NOW) is None and not gemini_keys.load_settings(off)["enabled"]
    alone = _store(off=["chatgpt"])
    alone.tables["semasa_chatgpt_auth"] = []
    assert chatgpt_login.picture_logins(alone, NOW) == [], "an extra account does not draw either"


def test_a_switched_off_api_is_not_checked_and_raises_no_alarm(monkeypatch):
    asked = []
    monkeypatch.setattr(api_status, "probe", lambda gw, *a: asked.append(gw["slug"]) or {
        "slug": gw["slug"], "name": gw["slug"], "models": [], "model": "", "chat_ok": True})
    s = _store(off=["rootsys"])
    api_status.run(s, _github(), github=_github(), cfg={})
    assert "rootsys" not in asked and "mireld" in asked
    s.tables[db.API_STATUS] = [{"slug": x, "name": x, "key_set": True, "key_ok": False, "chat_ok": False, "balance": {}}
                               for x in ("rootsys", "mireld")]
    assert [p for p in health.check_gateways(s) if "rootsys" in str(p)] == [] and len(health.check_gateways(s)) == 1
    assert [r["slug"] for r in credit_alert._rows(s)] == ["mireld"]


def test_telegram_shows_off_as_off_hides_removed_and_offers_neither():
    s = _store(off=["rootsys"], removed=["mireld"])
    for r in s.tables[db.API_STATUS]:
        r.update(name=r["slug"], model="m", role="primary")
    text, buttons = telegram_tools.robot_reply(s)
    assert "Wanshah 1 · dimatikan" in text and "Wanshah 2" not in text
    assert [b["callback_data"] for row in buttons for b in row] == ["pin:auto"]
    assert telegram_tools.pin_job(s, "rootsys")[0] == "unknown"


def test_a_list_that_cannot_be_read_or_is_nonsense_is_everything_on():
    class Broken:
        def table(self, _name):
            raise RuntimeError("down")
    assert ai_team.read_off(Broken()) == frozenset() and ai_team.read_order(None) == ()
    assert ai_team.read_off(_store(off="rootsys", removed=[None, 3, "Bad Slug", "mireld"])) == {"mireld"}
