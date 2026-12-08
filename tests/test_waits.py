# Target: tests/test_waits.py
"""Tests for the explicit wait and click helpers."""

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By

from utils import waits

LOCATOR = (By.ID, "button")


def test_wait_clickable_returns_what_the_wait_returns(monkeypatch):
    seen = {}

    class FakeWait:
        def __init__(self, driver, timeout):
            seen["timeout"] = timeout

        def until(self, condition):
            return "the-element"

    monkeypatch.setattr(waits, "WebDriverWait", FakeWait)

    assert waits.wait_clickable(object(), LOCATOR, timeout=7) == "the-element"
    assert seen["timeout"] == 7


def test_click_when_ready_clicks_and_then_pauses(monkeypatch, make_element, make_driver):
    element, driver, events = make_element(), make_driver(), []
    monkeypatch.setattr(waits, "wait_clickable", lambda driver, locator, timeout: element)

    waits.click_when_ready(driver, LOCATOR, pause=lambda: events.append("pause"))

    assert element.clicks == 1
    assert driver.scripts == []
    assert events == ["pause"]


def test_click_when_ready_can_click_with_javascript(monkeypatch, make_element, make_driver):
    element, driver = make_element(), make_driver()
    monkeypatch.setattr(waits, "wait_clickable", lambda driver, locator, timeout: element)

    waits.click_when_ready(driver, LOCATOR, use_js=True, pause=None)

    assert element.clicks == 0
    assert driver.scripts == [("arguments[0].click();", (element,))]


def test_click_when_ready_works_without_a_pause(monkeypatch, make_element, make_driver):
    element = make_element()
    monkeypatch.setattr(waits, "wait_clickable", lambda driver, locator, timeout: element)

    waits.click_when_ready(make_driver(), LOCATOR, pause=None)

    assert element.clicks == 1


def test_click_when_ready_raises_when_the_element_never_becomes_clickable(monkeypatch, make_driver):
    def never_clickable(driver, locator, timeout):
        raise TimeoutException()

    monkeypatch.setattr(waits, "wait_clickable", never_clickable)

    with pytest.raises(TimeoutException):
        waits.click_when_ready(make_driver(), LOCATOR)


def test_try_click_returns_true_and_passes_the_options_on(monkeypatch):
    calls = []

    def fake_click(driver, locator, timeout, **options):
        calls.append((locator, timeout, options))

    monkeypatch.setattr(waits, "click_when_ready", fake_click)

    assert waits.try_click(object(), LOCATOR, timeout=2, use_js=True) is True
    assert calls == [(LOCATOR, 2, {"use_js": True})]


def test_try_click_returns_false_on_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise TimeoutException()

    monkeypatch.setattr(waits, "click_when_ready", timeout)

    assert waits.try_click(object(), LOCATOR) is False


def test_try_click_does_not_hide_other_errors(monkeypatch):
    def broken(*args, **kwargs):
        raise ValueError("a bug")

    monkeypatch.setattr(waits, "click_when_ready", broken)

    with pytest.raises(ValueError):
        waits.try_click(object(), LOCATOR)
