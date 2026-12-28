# Target: tests/test_gem_actions.py
"""The reward ufo of the gemstone horses."""

import pytest
from selenium.common.exceptions import TimeoutException

from actions.divines import gem_actions


class Ufo:
    def __init__(self, vanishes=True):
        self.shown = True
        self.vanishes = vanishes
        self.clicks = 0

    def is_displayed(self):
        return self.shown


class Page:
    def __init__(self, ufo=None):
        self.ufo = ufo
        self.clicked = []

    def find_elements(self, by, value):
        return [self.ufo] if self.ufo is not None and self.ufo.shown else []

    def execute_script(self, script, element):
        element.clicks += 1
        self.clicked.append(element)
        if element.vanishes:
            element.shown = False


@pytest.fixture
def popups(monkeypatch):
    closed = []
    monkeypatch.setattr(gem_actions, "click_outside_popup", lambda driver: closed.append(1))
    monkeypatch.setattr(gem_actions, "sleep", lambda: None)
    monkeypatch.setattr(gem_actions, "UFO_GONE_WAIT", 0.01)
    return closed


def with_ufo(monkeypatch, page):
    def ready(driver, locator, timeout=10):
        found = page.find_elements(*locator)
        if not found:
            raise TimeoutException("no ufo")
        return found[0]

    monkeypatch.setattr(gem_actions, "wait_clickable", ready)


def test_the_ufo_is_clicked_and_its_popup_closed(monkeypatch, popups):
    page = Page(Ufo())
    with_ufo(monkeypatch, page)
    assert gem_actions.take_ufo(page) is True
    assert page.ufo.clicks == 1
    assert popups == [1]


def test_the_first_ufo_is_the_default_one():
    assert gem_actions.GEM_UFO_ID == "Ufo_0"


def test_a_missing_ufo_is_a_warning_not_an_error(monkeypatch, popups, caplog):
    page = Page(None)
    with_ufo(monkeypatch, page)
    assert gem_actions.take_ufo(page) is False
    assert popups == []
    assert "Ufo_0" in caplog.text


def test_a_ufo_that_stays_does_not_close_any_popup(monkeypatch, popups):
    page = Page(Ufo(vanishes=False))
    with_ufo(monkeypatch, page)
    assert gem_actions.take_ufo(page) is False
    assert popups == []