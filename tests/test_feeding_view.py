# Target: tests/test_feeding_view.py
"""Tests for the feeding view (actions/care/feeding.py): what is set, and the waits."""

import pytest
from selenium.common.exceptions import TimeoutException

from actions.care import feeding


@pytest.fixture
def view(monkeypatch):
    """Replaces the page work with recorders. Set `values` to what the view shows."""

    class View(list):
        values = {"fourrage": (5, 5), "avoine": (3, 3)}
        waits_ok = True

    events = View()

    monkeypatch.setattr(feeding, "sleep", lambda: None)
    monkeypatch.setattr(feeding, "get_feed_values", lambda driver, kind: events.values[kind])
    monkeypatch.setattr(
        feeding, "select_slider_value", lambda driver, slider, value: events.append((slider, value))
    )

    def wait_for_view(driver, timeout=10):
        events.append("view open")
        if not events.waits_ok:
            raise TimeoutException("the view did not open")

    monkeypatch.setattr(feeding, "wait_for_feeding_view", wait_for_view)
    monkeypatch.setattr(feeding, "press_feed_button", lambda driver, timeout=10: events.append("fed"))
    return events


# --- what is set


def test_nothing_is_set_or_pressed_when_the_horse_needs_nothing(view):
    assert feeding.feed_horse(object()) is False
    assert view == ["view open"]


def test_hay_is_raised_to_the_target(view):
    view.values = {"fourrage": (2, 6), "avoine": (3, 3)}

    assert feeding.feed_horse(object()) is True
    assert view == ["view open", ("haySlider", 6), "fed"]


def test_oats_are_set_one_above_the_target(view):
    view.values = {"fourrage": (5, 5), "avoine": (1, 4)}

    assert feeding.feed_horse(object()) is True
    assert view == ["view open", ("oatsSlider", 5), "fed"]


def test_full_oats_means_fifteen_whatever_the_target(view):
    assert feeding.feed_horse(object(), full_oats=True) is True
    assert view == ["view open", ("oatsSlider", 15), "fed"]


def test_hay_and_oats_are_set_before_the_button_is_pressed(view):
    view.values = {"fourrage": (1, 6), "avoine": (1, 4)}

    feeding.feed_horse(object())

    assert view == ["view open", ("haySlider", 6), ("oatsSlider", 5), "fed"]


# --- the waits


def test_the_view_is_waited_for_before_anything_is_read(view):
    view.waits_ok = False
    view.values = {}  # reading the values would fail with a KeyError

    with pytest.raises(TimeoutException):
        feeding.feed_horse(object())

    assert view == ["view open"]


def test_automated_feeding_waits_for_the_view_and_then_presses_the_button(view):
    feeding.automated_feed(object())

    assert view == ["view open", "fed"]


def test_the_wait_for_the_view_asks_for_a_clickable_feed_button(monkeypatch):
    seen = {}

    class FakeWait:
        def __init__(self, driver, timeout):
            seen["timeout"] = timeout

        def until(self, condition):
            seen["condition"] = condition
            return True

    monkeypatch.setattr(feeding, "WebDriverWait", FakeWait)

    feeding.wait_for_feeding_view(object(), timeout=7)

    assert seen["timeout"] == 7
    assert seen["condition"] is not None


def test_pressing_the_button_waits_until_the_view_has_closed(monkeypatch):
    events = []
    monkeypatch.setattr(
        feeding, "click_when_ready", lambda driver, locator, **kwargs: events.append(("click", locator))
    )

    class FakeWait:
        def __init__(self, driver, timeout):
            pass

        def until(self, condition):
            events.append("waited for the view to close")
            return True

    monkeypatch.setattr(feeding, "WebDriverWait", FakeWait)

    feeding.press_feed_button(object())

    assert events == [("click", feeding.FEED_BUTTON), "waited for the view to close"]


def test_a_view_that_does_not_close_is_an_error_so_that_the_feeding_can_be_retried(monkeypatch):
    monkeypatch.setattr(feeding, "click_when_ready", lambda *args, **kwargs: None)

    class NeverCloses:
        def __init__(self, driver, timeout):
            pass

        def until(self, condition):
            raise TimeoutException("still open")

    monkeypatch.setattr(feeding, "WebDriverWait", NeverCloses)

    with pytest.raises(TimeoutException):
        feeding.press_feed_button(object())