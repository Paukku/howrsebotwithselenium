# Target: tests/test_feeding.py
"""Tests for feeding a horse (actions/care/care_actions.py)."""

import logging

import pytest
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)

from actions.care import care_actions


@pytest.fixture
def feeding_page(monkeypatch):
    """Replaces the page work with recorders. Returns the list of what happened.

    `start_button_works` says whether the feeding button can be clicked. `failures` is a list
    of errors that the food step raises, one for each attempt, until it is empty.
    """

    class Page(list):
        start_button_works = True
        failures = []

    events = Page()
    events.failures = []

    def click(driver, button_id):
        events.append(("click", button_id))
        return events.start_button_works

    def food_step(name):
        def run(driver, *args, **kwargs):
            events.append((name, kwargs))
            if events.failures:
                raise events.failures.pop(0)

        return run

    monkeypatch.setattr(care_actions, "click_button_by_id", click)
    monkeypatch.setattr(care_actions, "feed_horse", food_step("feed_horse"))
    monkeypatch.setattr(care_actions, "automated_feed", food_step("automated_feed"))
    monkeypatch.setattr(care_actions, "reload_horse_page", lambda driver: events.append("reload"))
    monkeypatch.setattr(care_actions, "sleep", lambda: None)
    return events


# --- when nothing has to be fed


def test_feeding_can_be_skipped(feeding_page):
    assert care_actions.feeding(object(), "normal", skip_feeding=True) is True
    assert feeding_page == []


def test_without_a_feeding_mode_the_horse_is_fed_by_hand(feeding_page):
    assert care_actions.feeding(object(), None) is True
    assert feeding_page == []


def test_a_feeding_button_that_cannot_be_clicked_means_nothing_to_feed(feeding_page):
    feeding_page.start_button_works = False

    assert care_actions.feeding(object(), "normal") is True
    assert feeding_page == [("click", "boutonNourrir")]  # and no second step


# --- the modes


def test_normal_feeding(feeding_page):
    assert care_actions.feeding(object(), "normal") is True
    assert feeding_page == [("click", "boutonNourrir"), ("feed_horse", {})]


def test_automated_feeding(feeding_page):
    assert care_actions.feeding(object(), "automated") is True
    assert feeding_page == [("click", "boutonNourrir"), ("automated_feed", {})]


def test_full_oats_wins_over_the_mode(feeding_page):
    assert care_actions.feeding(object(), "automated", full_oats=True) is True
    assert feeding_page == [("click", "boutonNourrir"), ("feed_horse", {"full_oats": True})]


def test_an_unknown_mode_is_a_mistake_in_the_config_not_a_page_problem(feeding_page):
    with pytest.raises(ValueError, match="tanssi"):
        care_actions.feeding(object(), "tanssi")

    assert feeding_page == [("click", "boutonNourrir")]  # no reloads, no retries


# --- the feeding view that does not come up


@pytest.mark.parametrize(
    "error",
    [
        TimeoutException("the view did not open"),
        NoSuchElementException("no feed button"),
        StaleElementReferenceException("the page reloaded"),
        ElementClickInterceptedException("something covers the button"),
    ],
)
def test_a_page_problem_is_retried_after_reloading_the_page(feeding_page, error):
    feeding_page.failures = [error]

    assert care_actions.feeding(object(), "normal") is True

    assert feeding_page == [
        ("click", "boutonNourrir"),
        ("feed_horse", {}),  # fails
        "reload",
        ("click", "boutonNourrir"),  # the whole feeding starts again from the beginning
        ("feed_horse", {}),
    ]


def test_a_horse_that_cannot_be_fed_is_an_error_in_the_log_and_not_a_crash(feeding_page, caplog):
    feeding_page.failures = [TimeoutException()] * 5

    assert care_actions.feeding(object(), "normal") is False

    attempts = [e for e in feeding_page if isinstance(e, tuple) and e[0] == "feed_horse"]
    assert len(attempts) == care_actions.FEEDING_ATTEMPTS
    assert feeding_page.count("reload") == care_actions.FEEDING_ATTEMPTS - 1  # not after the last
    assert [r.levelno for r in caplog.records].count(logging.ERROR) == 1


def test_each_failed_attempt_is_a_warning(feeding_page, caplog):
    feeding_page.failures = [TimeoutException()] * 5

    care_actions.feeding(object(), "normal")

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == care_actions.FEEDING_ATTEMPTS


def test_a_bug_is_not_hidden_by_the_retries(feeding_page):
    feeding_page.failures = [KeyError("a bug")]

    with pytest.raises(KeyError):
        care_actions.feeding(object(), "normal")

    assert "reload" not in feeding_page