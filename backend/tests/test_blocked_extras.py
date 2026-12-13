"""13 Dec 2026 (Wan: "block all recalls"): a blocked topic is blocked in a day's extra too. The history film "27 Disember
1999: Burger King ... recall" reached a video slot after recalls were blocked, because DayExtras never read the list."""
from __future__ import annotations

from fakestore import FakeStore

from semasa import autofill

RECALL = {"id": "h1", "title": "27 Disember 1999: Burger King and the CPSC recall Pokemon balls", "summary": "", "url": "h://1"}
OTHER = {"id": "f1", "title": "Soalan lazim: label halal", "summary": "", "url": "f://1"}


def _extras(monkeypatch, blocked):
    monkeypatch.setattr(autofill, "plan_for", lambda date: ["history", "faq"])
    st = FakeStore(semasa_ideas=[], semasa_posts=[], semasa_settings=[], semasa_watch=[], semasa_faqs=[])
    ex = autofill.DayExtras(st, blocked=blocked)
    monkeypatch.setattr(ex, "_present", lambda date: set())
    monkeypatch.setattr(ex, "_resolve", lambda token, date: dict(RECALL if token == "history" else OTHER))
    return ex


def test_a_blocked_extra_is_skipped_for_the_next_one_of_the_day(monkeypatch):
    ex = _extras(monkeypatch, ("recall", "recalls"))
    assert ex.item("regulab", "2026-12-27")["id"] == "f1"


def test_with_nothing_blocked_the_extra_is_used_as_before(monkeypatch):
    ex = _extras(monkeypatch, ())
    assert ex.item("regulab", "2026-12-27")["id"] == "h1"


def test_run_hands_the_blocked_list_to_the_extras(monkeypatch):
    seen = {}

    class Spy(autofill.DayExtras):
        def __init__(self, store, history_on=True, evergreen_on=True, blocked=()):
            seen["blocked"] = tuple(blocked)
            super().__init__(store, history_on, evergreen_on, blocked)
    monkeypatch.setattr(autofill, "DayExtras", Spy)
    st = FakeStore(semasa_ideas=[], semasa_posts=[], semasa_settings=[], semasa_watch=[], semasa_faqs=[], semasa_log=[],
                   semasa_motions=[], isu_semasa_trends=[])
    autofill.run(st, {"autofill": {"enabled": True, "streams": ["regulab"], "blocked_topics": ["recall"]}, "brand": {}})
    assert seen["blocked"] == ("recall",)
