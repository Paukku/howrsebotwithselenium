# Target: tests/test_dragon_battle.py
"""The dragon battle against a fake page that follows the real HTML."""

import random

import pytest
from selenium.webdriver.common.by import By

from actions.divines import dragon_battle as db


class El:
    def __init__(self, classes="", on_click=None, shown=True):
        self.classes = classes
        self.on_click = on_click
        self.shown = shown

    def is_displayed(self):
        return self.shown

    def get_attribute(self, name):
        return self.classes if name == "class" else None


class FakeBattle:
    """hearts_lost: the number of hearts each round takes (0 = none). The popup comes after a
    round if `animation` is on."""

    def __init__(
        self, hearts=3, loses=(), animation=True, disabled=(), popup_sticks=False,
        skips_needed=1, hidden_after=False,
    ):
        self.alive = hearts
        self.total = hearts
        self.loses = list(loses)
        self.animation = animation
        self.popup = False
        self.popup_sticks = popup_sticks
        self.actions = []
        self.disabled = set(disabled)
        self.skips = 0
        self.skips_needed = skips_needed
        self.hidden_after = hidden_after  # the box stays in the page, hidden, after the animation
        self.done = False
        self.presses = 0

    def find_elements(self, by, value):
        if (by, value) == db.HEARTS:
            lost = self.total - self.alive
            return [El() for _ in range(self.alive)] + [El("life-dragon opacity-50")] * lost
        if (by, value) == db.FIGHT_POPUP:
            if self.popup:
                return [El()]
            return [El(shown=False)] if self.hidden_after and self.done else []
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
            self.presses += 1
            if self.presses >= self.skips_needed and not self.popup_sticks:
                self.skips += 1
                self.popup = False
                self.done = True
        elif element.on_click in db.ACTION_IDS:
            self.actions.append(element.on_click)
            self.alive = max(self.alive - (self.loses.pop(0) if self.loses else 0), 0)
            self.popup = self.animation
            self.presses = 0


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(db, "POPUP_WAIT", 0.01)
    monkeypatch.setattr(db, "POPUP_CLOSE_WAIT", 0.3)
    monkeypatch.setattr(db, "SKIP_INTERVAL", 0)
    monkeypatch.setattr(db, "sleep", lambda: None)
    monkeypatch.setattr(db, "STALE_PAUSE", 0)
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


def test_skip_is_pressed_again_until_the_animation_is_gone():
    page = FakeBattle(hearts=1, loses=[1], skips_needed=3)
    assert db.play_dragon_battle(page) == 1
    assert page.presses >= 3
    assert not db.popup_visible(page)


def test_a_hidden_box_that_stays_in_the_page_counts_as_closed(caplog):
    page = FakeBattle(hearts=2, loses=[1, 1], hidden_after=True)
    assert db.play_dragon_battle(page) == 2
    assert page.skips == 2
    assert "ei sulkeutunut" not in caplog.text  # it did not wait for the box to vanish


def test_a_popup_that_never_goes_away_is_given_up_with_a_warning(caplog):
    page = FakeBattle(hearts=2, loses=[1, 1], popup_sticks=True)
    db.play_dragon_battle(page)
    assert "ei sulkeutunut" in caplog.text

# --- the page replaces elements under the bot (StaleElementReferenceException)

from selenium.common.exceptions import StaleElementReferenceException  # noqa: E402


class StaleEl(El):
    """An element whose reads are stale `times` times, as when the animation redraws it."""

    def __init__(self, stale, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.stale = stale

    def is_displayed(self):
        if self.stale["left"] > 0:
            self.stale["left"] -= 1
            raise StaleElementReferenceException("stale")
        return super().is_displayed()

    def get_attribute(self, name):
        if self.stale["left"] > 0:
            self.stale["left"] -= 1
            raise StaleElementReferenceException("stale")
        return super().get_attribute(name)


class StalePage(FakeBattle):
    """The first `stale_reads` reads of a popup box or a heart are stale."""

    def __init__(self, stale_reads=1, **kwargs):
        super().__init__(**kwargs)
        self.stale = {"left": stale_reads}  # stale reads still to come, counted over the page

    def find_elements(self, by, value):
        found = super().find_elements(by, value)
        if (by, value) in (db.FIGHT_POPUP, db.HEARTS) and found:
            return [StaleEl(self.stale, e.classes, e.on_click, e.shown) for e in found]
        return found


def test_a_stale_popup_box_does_not_stop_the_battle():
    page = StalePage(hearts=2, loses=[1, 1])
    assert db.play_dragon_battle(page, rng=random.Random(1)) == 2
    assert page.alive == 0


def test_a_box_that_stays_stale_counts_as_a_visible_animation():
    page = StalePage(stale_reads=99, hearts=1)
    page.popup = True
    assert db.popup_visible(page) is True


def test_a_click_that_keeps_failing_ends_the_battle_after_two_rounds(caplog):
    class Broken(FakeBattle):
        def execute_script(self, script, element):
            raise StaleElementReferenceException("stale")

    page = Broken(hearts=3)
    assert db.play_dragon_battle(page) == 2
    assert "Taistelu ei edennyt" in caplog.text


def test_a_stale_read_is_tried_again():
    calls = []

    def read():
        calls.append(1)
        if len(calls) < 3:
            raise StaleElementReferenceException("stale")
        return "ok"

    assert db.retry_stale(read) == "ok"
    assert len(calls) == 3


def test_a_read_that_stays_stale_raises_after_the_last_try():
    def read():
        raise StaleElementReferenceException("stale")

    with pytest.raises(StaleElementReferenceException):
        db.retry_stale(read, tries=2)
