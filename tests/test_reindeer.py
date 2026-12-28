# Target: tests/test_reindeer.py
"""The care round of the reindeer and the walk automation around it."""

import pytest

from actions.divines import reindeer


@pytest.fixture
def order(monkeypatch):
    order = []
    for name in ("grooming", "stroke", "give_water", "give_carrot", "give_mash"):
        monkeypatch.setattr(reindeer, name, lambda driver, n=name: order.append(n))
    monkeypatch.setattr(
        reindeer, "feeding", lambda driver, feed, full_oats=False: order.append(("feeding", feed, full_oats))
    )
    monkeypatch.setattr(
        reindeer, "run_slider", lambda driver, slider, at_most=None: order.append(("ride", at_most)) or 0
    )
    monkeypatch.setattr(
        reindeer, "set_automates", lambda driver, name, enabled: order.append(("automate", name, enabled))
    )
    monkeypatch.setattr(reindeer, "WALK_AUTOMATION", reindeer.WalkAutomation())
    return order


def test_a_reindeer_is_cared_for_in_the_wanted_order(order):
    reindeer.reindeer_care(None, {}, "normal")
    assert order == [
        "grooming",
        ("automate", "walk", False),
        ("ride", 4),  # two hours
        ("feeding", "normal", True),  # full oats
        ("ride", None),  # the longest ride
        "stroke", "stroke", "give_water", "give_carrot", "give_mash",
        ("ride", None),
    ]


def test_the_automation_is_turned_off_only_once_for_many_reindeer(order):
    reindeer.reindeer_care(None, {}, "normal")
    reindeer.reindeer_care(None, {}, "normal")
    assert order.count(("automate", "walk", False)) == 1


def test_the_automation_goes_back_on_after_the_reindeer(order):
    reindeer.reindeer_care(None, {}, "normal")
    reindeer.WALK_AUTOMATION.restore(None)
    assert order[-1] == ("automate", "walk", True)


def test_restoring_does_nothing_if_the_automation_was_never_turned_off(order):
    reindeer.WALK_AUTOMATION.restore(None)
    assert order == []


def test_the_automation_is_restored_only_once(order):
    reindeer.reindeer_care(None, {}, "normal")
    reindeer.WALK_AUTOMATION.restore(None)
    reindeer.WALK_AUTOMATION.restore(None)
    assert order.count(("automate", "walk", True)) == 1