"""The registry of divine groups in divines_actions.DIVINE_GROUPS."""

import json
from pathlib import Path

from actions.care import care
from actions.divines.divines_actions import DIVINE_GROUPS, DivineGroup

DIVINES = json.loads((Path(__file__).parent.parent / "data" / "divines.json").read_text("utf-8"))
JSON_GROUPS = {horse["group"] for horse in DIVINES.values()}


def test_every_group_of_divines_json_is_in_the_registry():
    assert JSON_GROUPS - set(DIVINE_GROUPS) == set()


def test_the_registry_has_no_group_that_divines_json_does_not_know():
    # a typo in a group name (like "Mordic") would be a rule that never runs
    assert set(DIVINE_GROUPS) - JSON_GROUPS == set()


def test_a_group_with_skip_normal_care_has_a_care_routine():
    for name, horse in DIVINES.items():
        rules = horse.get("rules", [])
        if "skip_normal_care" in rules and "skip_divine_care" not in rules:
            group = DIVINE_GROUPS[horse["group"]]
            assert group.care or group.finds_own_stable, f"{name} ({horse['group']})"


def test_every_entry_is_a_divine_group_with_callables():
    for name, group in DIVINE_GROUPS.items():
        assert isinstance(group, DivineGroup), name
        for part in (group.action, group.reward, group.care):
            assert part is None or callable(part), name


def test_groups_without_competitions_are_the_ones_with_their_own_care():
    assert {n for n, g in DIVINE_GROUPS.items() if not g.competes} == {
        "Nordic", "Space", "Solar System", "Reindeer", "Wind",
    }


class Calls:
    def __init__(self):
        self.calls = []

    def make(self, name, result=True):
        def fn(driver):
            self.calls.append(name)
            return result
        return fn


def test_the_action_comes_before_the_reward_and_a_claimed_reward_closes_the_popup(monkeypatch):
    log = Calls()
    monkeypatch.setattr(care, "close_popup_if_present", lambda d: log.calls.append("popup"))
    group = DivineGroup(action=log.make("action"), reward=log.make("reward", True))
    care.do_divine_action(None, group)
    assert log.calls == ["action", "reward", "popup"]


def test_an_unclaimed_reward_does_not_close_a_popup(monkeypatch):
    log = Calls()
    monkeypatch.setattr(care, "close_popup_if_present", lambda d: log.calls.append("popup"))
    care.do_divine_action(None, DivineGroup(reward=log.make("reward", False)))
    assert log.calls == ["reward"]


def test_a_group_with_nothing_special_does_nothing():
    care.do_divine_action(None, DivineGroup())


def test_an_ordinary_horse_has_no_group():
    assert care.get_group(None) is None


def test_an_unknown_group_is_cared_for_as_an_ordinary_one():
    assert care.get_group({"group": "NoSuchGroup"}) == DivineGroup()


def test_a_known_group_is_found_by_the_name_in_divines_json():
    assert care.get_group({"group": "Dragon"}) is DIVINE_GROUPS["Dragon"]
