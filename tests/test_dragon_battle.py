# Target: tests/test_dragon_battle.py
"""The dragon battle against a fake page that follows the real HTML."""

import random

import pytest
from selenium.webdriver.common.by import By

from actions.care import dragon_battle as db


class El:
    def __init__(self, classes="", on_click=None):
        self.classes = classes
        self.on_click = on_click
        self.clicks = 0

    def get_attribute(self, name):
        return self.classes if name == "class" else None


class FakeBattle:
    """hearts_lost: the number of hearts each round takes (0 = none). The popup comes after a
    round if `animation` is on."""

    def __init__(self, hearts=3, loses=(), animation=True, disabled=(), popup_sticks=False):
        self.alive = hearts
        self.total = hearts
        self.loses = list(loses)
        self.animation = animation
        self.popup = False
        self.popup_sticks = popup_sticks
        self.actions = []
        self.disabled = set(disabled)
        self.skips = 0

    def find_elements(self, by, value):
        if (by, value) == db.HEARTS:
            lost = self.total - self.alive
            return [El() for _ in range(self.alive)] + [El("life-dragon opacity-50")] * lost
        if (by, value) == db.FIGHT_POPUP:
            return [El()] if self.popup else []
        if (by, value) == db.SKIP_BUTTON:
            return [El("skip", on_click="skip")] if self.popup else []
        if by == By.ID and value in db.ACTION_IDS:
            classes = "action"
            if value in self.disabled:
                classes += " action-disabled"
            return [El(classes, on_click=value)]
        return []

    def execute_script(self, script, element):
        if element.on_click == "skip":
            self.skips += 1
            if not self.popup_sticks:
                self.popup = False
        elif element.on_click in db.ACTION_IDS:
            self.actions.append(element.on_click)
            self.alive = max(self.alive - (self.loses.pop(0) if self.loses else 0), 0)
            self.popup = self.animation


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(db, "POPUP_WAIT", 0.01)
    monkeypatch.setattr(db, "POPUP_CLOSE_WAIT", 0.01)
    monkeypatch.setattr(db, "sleep", lambda: None)
    closed = []
    monkeypatch.setattr(db, "close_popup_if_present", lambda driver: closed.append(1))
    return closed


def test_rounds_are_played_until_the_hearts_run_out():
    page = FakeBattle(hearts=3, loses=[1, 0, 1, 1])
    assert db.play_dragon_battle(page, rng=random.Random(1)) == 4
    assert page.alive == 0
    assert page.skips == 4  # the animation is skipped after every round


def test_a_battle_without_hearts_is_not_played():
    page = FakeBattle(hearts=3)
    page.alive = 0
    assert db.play_dragon_battle(page) == 0
    assert page.actions == []


def test_a_page_without_a_battle_does_nothing():
    class Empty:
        def find_elements(self, by, value):
            return []

    assert db.play_dragon_battle(Empty()) == 0


def test_all_three_actions_get_used_by_the_random_choice():
    page = FakeBattle(hearts=1, loses=[0] * 40 + [1], animation=True)
    db.MAX_ROUNDS, original = 41, db.MAX_ROUNDS
    try:
        db.play_dragon_battle(page, rng=random.Random(3))
    finally:
        db.MAX_ROUNDS = original
    assert set(page.actions) == set(db.ACTION_IDS)


def test_a_disabled_action_is_never_chosen():
    page = FakeBattle(hearts=1, loses=[0] * 10 + [1], disabled=["boutonDragonHeal"])
    db.play_dragon_battle(page, rng=random.Random(5))
    assert "boutonDragonHeal" not in page.actions
    assert page.actions


def test_no_usable_action_ends_the_battle_without_a_click():
    page = FakeBattle(hearts=2, disabled=db.ACTION_IDS)
    assert db.play_dragon_battle(page) == 0
    assert page.actions == []


def test_the_reward_popup_is_closed_after_every_round(quick):
    page = FakeBattle(hearts=2, loses=[1, 1])
    db.play_dragon_battle(page)
    assert len(quick) == 2


def test_without_an_animation_the_battle_still_ends_when_nothing_changes():
    page = FakeBattle(hearts=3, loses=[0, 0, 0, 0], animation=False)
    assert db.play_dragon_battle(page) == db.MAX_STALLS
    assert page.skips == 0


def test_a_battle_without_an_animation_goes_on_while_hearts_are_lost():
    page = FakeBattle(hearts=2, loses=[1, 1], animation=False)
    assert db.play_dragon_battle(page) == 2


def test_a_battle_never_goes_past_the_round_limit(monkeypatch):
    monkeypatch.setattr(db, "MAX_ROUNDS", 5)
    page = FakeBattle(hearts=3, loses=[0] * 50, animation=True)
    assert db.play_dragon_battle(page) == 5