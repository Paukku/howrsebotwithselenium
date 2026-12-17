# Target: tests/test_specialisation.py
"""Tests for making a training horse western (actions/training/specialisation.py).

A fake horse changes when a step is run, so that whole routes can be followed.
"""

import logging

import pytest
from selenium.common.exceptions import TimeoutException

from actions.training import specialisation as spec
from actions.training.specialisation_plan import Step

CLASSIC = {"saddle": "classic", "pad": "classic", "bridle": "classic"}
WESTERN = {"saddle": "western", "pad": "western", "bridle": "western"}


class FakeHorse:
    def __init__(self, specialization=None, equipped=False, gear=None, keeps_gear=True):
        self.specialization = specialization
        self.equipped = equipped
        self.gear = gear or {}
        self.keeps_gear = keeps_gear  # does the gear stay on when the horse becomes western
        self.done = []

    def equip_classic(self, driver):
        self.done.append("equip classic")
        if self.specialization is None:
            self.specialization = "classic"
        self.equipped = True

    def change_to_western(self, driver):
        self.done.append("change to western")
        self.specialization = "western"
        self.equipped = self.equipped and self.keeps_gear

    def specialise_western(self, driver):
        self.done.append("specialise western")
        self.specialization = "western"

    def equip_western(self, driver):
        self.done.append("equip western")
        self.equipped = True


@pytest.fixture(autouse=True)
def the_bot_never_asks(monkeypatch):
    def asked(*args, **kwargs):
        raise AssertionError("the bot must not ask anything")

    monkeypatch.setattr("builtins.input", asked)


@pytest.fixture
def horse_on_page(monkeypatch, make_driver):
    """Shows a FakeHorse to the code. Returns a function: given the horse, runs make_western."""
    reloads = []

    def run(horse, without=()):
        monkeypatch.setattr(spec, "get_specialization", lambda d: horse.specialization)
        monkeypatch.setattr(spec, "is_equipped", lambda d: horse.equipped)
        monkeypatch.setattr(spec, "get_stable_gear_items", lambda d: horse.gear)
        monkeypatch.setattr(spec, "reload_horse_page", lambda d: reloads.append("reload"))
        monkeypatch.setitem(spec.AUTOMATED, Step.EQUIP_CLASSIC, horse.equip_classic)
        monkeypatch.setitem(spec.AUTOMATED, Step.CHANGE_TO_WESTERN, horse.change_to_western)
        monkeypatch.setitem(spec.AUTOMATED, Step.SPECIALISE_WESTERN, horse.specialise_western)
        monkeypatch.setitem(spec.AUTOMATED, Step.EQUIP_WESTERN, horse.equip_western)
        for step in without:  # steps that are taken away, to see what happens without them
            monkeypatch.delitem(spec.AUTOMATED, step)
        result = spec.make_western(make_driver())
        run.reloads = reloads
        return result

    return run


# --- the rules the way they were given


def test_a_western_horse_with_gear_is_left_as_it_is(horse_on_page):
    horse = FakeHorse("western", equipped=True)

    assert horse_on_page(horse) is True
    assert horse.done == []


def test_a_classic_horse_with_gear_is_changed_to_western(horse_on_page):
    horse = FakeHorse("classic", equipped=True)

    assert horse_on_page(horse) is True
    assert horse.done == ["change to western"]
    assert horse.specialization == "western"


def test_a_horse_that_is_not_specialised_gets_classic_gear_and_then_becomes_western(horse_on_page):
    horse = FakeHorse(None, gear=CLASSIC)

    assert horse_on_page(horse) is True
    assert horse.done == ["equip classic", "change to western"]
    assert (horse.specialization, horse.equipped) == ("western", True)


def test_the_page_is_reloaded_after_every_step(horse_on_page):
    horse = FakeHorse(None, gear=CLASSIC)

    horse_on_page(horse)

    assert horse_on_page.reloads == ["reload", "reload"]


def test_a_horse_that_is_not_specialised_becomes_western_first_in_a_western_stable(horse_on_page):
    horse = FakeHorse(None, gear=WESTERN)

    assert horse_on_page(horse) is True
    assert horse.done == ["specialise western", "equip western"]
    assert (horse.specialization, horse.equipped) == ("western", True)


def test_a_western_horse_without_gear_gets_the_western_gear_of_the_stable(horse_on_page):
    horse = FakeHorse("western", equipped=False, gear=WESTERN)

    assert horse_on_page(horse) is True
    assert horse.done == ["equip western"]


def test_a_classic_horse_without_gear_gets_classic_gear_and_is_changed(horse_on_page):
    horse = FakeHorse("classic", equipped=False, gear=CLASSIC)

    assert horse_on_page(horse) is True
    assert horse.done == ["equip classic", "change to western"]


def test_a_classic_horse_without_gear_in_a_western_stable_is_changed_and_then_equipped(horse_on_page):
    horse = FakeHorse("classic", equipped=False, gear=WESTERN, keeps_gear=True)

    assert horse_on_page(horse) is True
    assert horse.done == ["change to western", "equip western"]


# --- a step that fails does not stop the run


@pytest.mark.parametrize("error", [TimeoutException("button"), RuntimeError("link missing")])
def test_a_step_that_fails_is_an_error_in_the_log_and_the_horse_does_not_compete(
    monkeypatch, horse_on_page, caplog, error
):
    horse = FakeHorse("classic", equipped=True)

    def failing(driver):
        raise error

    monkeypatch.setattr(horse, "change_to_western", failing)

    assert horse_on_page(horse) is False
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert errors[0].exc_info is not None  # the traceback is in the log


def test_other_errors_are_not_hidden(monkeypatch, horse_on_page):
    horse = FakeHorse("classic", equipped=True)

    def bug(driver):
        raise ValueError("a bug")

    monkeypatch.setattr(horse, "change_to_western", bug)

    with pytest.raises(ValueError):
        horse_on_page(horse)


# --- the situations that cannot be handled: no asking, the horse just does not compete


def test_a_horse_that_loses_its_gear_when_it_becomes_western_does_not_compete(
    horse_on_page, caplog
):
    horse = FakeHorse(None, gear=CLASSIC, keeps_gear=False)

    assert horse_on_page(horse) is False
    assert horse.done == ["equip classic", "change to western"]
    assert any(r.levelno == logging.WARNING for r in caplog.records)


@pytest.mark.parametrize(
    "horse",
    [
        FakeHorse(None, gear={}),  # not specialised, the stable offers nothing
        FakeHorse(None, gear={"saddle": "classic", "bridle": "classic"}),  # no saddle pad
        FakeHorse("classic", equipped=False, gear={}),
        FakeHorse("western", equipped=False, gear=CLASSIC),
    ],
)
def test_an_unclear_situation_is_a_warning_and_nothing_is_done(horse_on_page, caplog, horse):
    assert horse_on_page(horse) is False
    assert horse.done == []
    assert any("Epäselvä tilanne" in r.getMessage() for r in caplog.records)


def test_a_step_that_is_not_automated_is_a_warning_and_the_horse_does_not_compete(
    horse_on_page, caplog
):
    horse = FakeHorse(None, gear=WESTERN)

    assert horse_on_page(horse, without=[Step.SPECIALISE_WESTERN]) is False
    assert horse.done == []
    assert any("ei ole vielä automatisoitu" in r.getMessage() for r in caplog.records)


def test_every_step_is_automated():
    assert set(spec.AUTOMATED) == set(Step)


def test_a_step_that_changes_nothing_is_not_repeated_forever(monkeypatch, horse_on_page):
    horse = FakeHorse(None, gear=CLASSIC)
    calls = []
    monkeypatch.setattr(horse, "equip_classic", lambda driver: calls.append("equip"))

    assert horse_on_page(horse) is False
    assert calls == ["equip"]  # tried once, and the unchanged state stopped it