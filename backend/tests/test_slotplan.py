"""Wan, 25 Dec 2026: "start trial": three posts a day for two weeks. The everyday slots come back by themselves."""
from datetime import UTC, datetime

from semasa import autofill, ideas, rollforward, slotplan

TRIAL = {"from": "2026-12-27", "to": "2027-01-09", "slots": ["19:00", "11:45", "16:00"]}
BRAND = {"regulab": {"slots": ["08:00", "11:45", "16:00", "19:00", "21:00"], "trial": TRIAL}, "linkedin": {"slots": ["06:00"]}}
NOW = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)          # 25 Dec, 12:00 MYT


def test_the_trial_slots_rule_between_its_dates_only():
    on = [slotplan.slots_on(BRAND, "regulab", d) for d in ("2026-12-26", "2026-12-27", "2027-01-09", "2027-01-10")]
    assert [len(x) for x in on] == [5, 3, 3, 5] and on[1] == ["11:45", "16:00", "19:00"]
    assert slotplan.slots_on(BRAND, "linkedin", "2026-12-28") == ["06:00"], "another stream is not in it"


def test_a_trial_that_cannot_be_read_is_no_trial():
    for bad in (None, "x", {}, {**TRIAL, "slots": []}, {**TRIAL, "slots": "11:45"}, {**TRIAL, "slots": ["25:00"]},
                {**TRIAL, "to": "2026-12-01"}, {**TRIAL, "from": "27/12"}):
        assert slotplan.slots_on({"regulab": {"slots": ["08:00"], "trial": bad}}, "regulab", "2026-12-28") == ["08:00"]
    assert slotplan.slots_on({}, "regulab", "2026-12-28") == ["08:00", "13:00", "21:00"]


def test_autofill_sees_no_gap_in_a_slot_the_trial_leaves_empty():
    got = autofill.gaps("regulab", BRAND, {("2026-12-27", "11:45")}, 2, NOW)
    assert [(d, s) for d, s, _ in got] == [("2026-12-26", s) for s in BRAND["regulab"]["slots"]] + [
        ("2026-12-27", "16:00"), ("2026-12-27", "19:00")]


def test_the_next_free_slot_is_a_trial_slot_while_it_runs_and_an_everyday_one_after():
    full = {(f"2026-12-{d}", s) for d in (25, 26) for s in BRAND["regulab"]["slots"]}
    assert ideas.next_free_position("regulab", None, BRAND, full, NOW) == ("2026-12-27", "11:45")
    assert rollforward.next_position({"stream": "regulab"}, BRAND, full, NOW) == ("2026-12-27", "11:45")
    later = datetime(2027, 1, 9, 4, 0, tzinfo=UTC)
    assert ideas.next_free_position("regulab", None, BRAND, set(), later) == ("2027-01-10", "08:00")
