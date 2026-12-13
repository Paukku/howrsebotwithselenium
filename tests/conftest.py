# Target: tests/conftest.py
"""Shared test helpers: fake Selenium objects and a no-op sleep.

The fakes let the tests exercise the bot's logic without a browser. Tests get
them through the `make_element` and `make_driver` fixtures.
"""

import time

import pytest
from selenium.common.exceptions import NoSuchElementException


class FakeElement:
    """Stands in for a Selenium WebElement."""

    def __init__(self, attributes=None, text="", displayed=True, children=None):
        self.attributes = attributes or {}
        self.text = text
        self.displayed = displayed
        self.children = children or []
        self.clicks = 0

    def get_attribute(self, name):
        return self.attributes.get(name)

    def find_elements(self, by, value):
        return list(self.children)

    def is_displayed(self):
        return self.displayed

    def click(self):
        self.clicks += 1


class FakeDriver:
    """Stands in for a Selenium WebDriver.

    `elements` maps a locator, (by, value), to a list of FakeElements. A locator
    that is not in the mapping returns `fallback` (an empty list by default). The
    fallback is handy when a test does not care about the exact selector string.
    """

    def __init__(self, elements=None, fallback=None, current_url="https://example.test/horse?id=1"):
        self.elements = elements or {}
        self.fallback = fallback or []
        self.current_url = current_url
        self.scripts = []
        self.refreshes = 0
        self.quits = 0
        self.visited = []
        self.screenshots = []

    def find_elements(self, by, value):
        return list(self.elements.get((by, value), self.fallback))

    def find_element(self, by, value):
        found = self.find_elements(by, value)
        if not found:
            raise NoSuchElementException(f"{by}={value}")
        return found[0]

    def execute_script(self, script, *args):
        self.scripts.append((script, args))

    def get(self, url):
        self.visited.append(url)

    def refresh(self):
        self.refreshes += 1

    def save_screenshot(self, path):
        self.screenshots.append(path)
        return True

    def quit(self):
        self.quits += 1


@pytest.fixture
def make_element():
    return FakeElement


@pytest.fixture
def make_driver():
    return FakeDriver


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    """Never wait for real in tests.

    Selenium's WebDriverWait polls with time.sleep too, so a test must not use a
    real WebDriverWait with a fake driver. Patch the wait instead.
    """
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
