# Target: tests/test_divines_care.py
"""The special walks of the Nordic and Space divines: the reward is claimed when it is ready."""

import pytest

from actions.divines import divines_care as dc


@pytest.fixture
def page(monkeypatch):
    """points: the points still needed, read before every walk pass. rewards: what the claim gives."""
    state = {"points": [5], "rewards": [True], "walk": "oceans"}
    events = []

    monkeypatch.setattr(dc, "get_points_needed", lambda d, gauge: state["points"].pop(0) if len(state["points"]) > 1 else state["points"][0])
    monkeypatch.setattr(dc, "check_right_special_walk", lambda d: state["walk"])
    monkeypatch.setattr(dc, "set_automates", lambda d, n, enabled: events.append(("automate", enabled)))
    monkeypatch.setattr(dc, "take_walk", lambda d, slider, submit, walk, hours: events.append(("walk", walk, hours)))
    monkeypatch.setattr(dc, "take_right_special_walk", lambda d: events.append("auto walk"))
    monkeypatch.setattr(dc, "close_popup_if_present", lambda d: events.append("popup closed"))

    def claim(driver, text):
        got = state["rewards"].pop(0) if state["rewards"] else False
        events.append(("claim", got))
        return got

    monkeypatch.setattr(dc, "click_button_by_text", claim)
    return state, events


def test_a_few_points_are_walked_by_hand_and_the_reward_is_claimed(page):
    state, events = page
    state["points"] = [2, 2]
    state["rewards"] = [True, False]
    dc.special_walk_round(None, {"group": "Nordic"})
    assert ("walk", "oceans", 1) in events
    assert ("claim", True) in events


def test_after_a_reward_the_walks_are_checked_again(page):
    state, events = page
    state["points"] = [2, 5]  # after the reward the gauge needs 5 more
    state["rewards"] = [True, False]
    dc.special_walk_round(None, {"group": "Space"})
    walks = [e for e in events if isinstance(e, tuple) and e[0] == "walk"]
    assert walks == [("walk", "oceans", 1), ("walk", "oceans", 2)]
    assert events.count("popup closed") == 1


def test_without_a_reward_there_is_no_second_pass(page):
    state, events = page
    state["points"] = [5]
    state["rewards"] = [False]
    dc.special_walk_round(None, {"group": "Nordic"})
    assert [e for e in events if isinstance(e, tuple) and e[0] == "walk"] == [("walk", "oceans", 2)]


def test_there_are_never_more_passes_than_the_limit(page):
    state, events = page
    state["points"] = [5]
    state["rewards"] = [True] * 10
    dc.special_walk_round(None, {"group": "Nordic"})
    assert len([e for e in events if isinstance(e, tuple) and e[0] == "claim"]) == dc.WALK_PASSES


def test_a_full_gauge_only_claims(page):
    state, events = page
    state["points"] = [0]
    state["rewards"] = [True, False]
    dc.special_walk_round(None, {"group": "Nordic"})
    assert not [e for e in events if isinstance(e, tuple) and e[0] == "walk"]
    assert ("claim", True) in events


def test_many_points_are_left_to_the_automation(page):
    state, events = page
    state["points"] = [30]
    state["rewards"] = [False]
    dc.special_walk_round(None, {"group": "Space"})
    assert "auto walk" in events
    assert ("automate", True) in events


def test_no_plus_walk_means_no_walk_but_the_reward_is_still_tried(page):
    state, events = page
    state["points"] = [5]
    state["walk"] = False
    state["rewards"] = [False]
    dc.special_walk_round(None, {"group": "Nordic"})
    assert not [e for e in events if isinstance(e, tuple) and e[0] == "walk"]
    assert ("claim", False) in events


def test_an_unknown_group_does_nothing(page):
    state, events = page
    dc.special_walk_round(None, {"group": "Mordic"})
    assert events == []