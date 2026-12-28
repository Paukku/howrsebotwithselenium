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

# --- visiting the player page of the sapphire

HORSE_URL = "https://www.howrse.fi/elevage/chevaux/cheval?id=1"
PLAYER_URL = "https://www.howrse.fi/joueur/fiche/?id=1355472"


class PlayerLink:
    def __init__(self, page, fails=False):
        self.page = page
        self.fails = fails

    def click(self):
        if self.fails:
            raise TimeoutException("covered")
        self.page.current_url = PLAYER_URL


class PlayerPage:
    def __init__(self, link=True, fails=False):
        self.current_url = HORSE_URL
        self.link = PlayerLink(self, fails) if link else None
        self.visited = []

    def find_elements(self, by, value):
        return [self.link] if self.link else []

    def get(self, url):
        self.visited.append(url)
        self.current_url = url


@pytest.fixture
def player_page(monkeypatch):
    monkeypatch.setattr(gem_actions, "sleep", lambda: None)

    def ready(driver, locator, timeout=10):
        found = driver.find_elements(*locator)
        if locator == gem_actions.HORSE_NAME:
            return object()
        if not found:
            raise TimeoutException("nothing")
        return found[0]

    monkeypatch.setattr(gem_actions, "wait_clickable", ready)


def test_the_player_page_is_visited_and_the_horse_page_opened_again(player_page):
    page = PlayerPage()
    assert gem_actions.visit_player_page(page) is True
    assert page.visited == [HORSE_URL]
    assert page.current_url == HORSE_URL


def test_no_link_means_nothing_is_done(player_page, caplog):
    page = PlayerPage(link=False)
    assert gem_actions.visit_player_page(page) is False
    assert page.visited == []


def test_a_link_that_cannot_be_clicked_is_a_warning_and_the_page_stays(player_page, caplog):
    page = PlayerPage(fails=True)
    assert gem_actions.visit_player_page(page) is False
    assert page.visited == []
    assert "Pelaajan sivulle ei päästy" in caplog.text


def test_the_link_is_the_one_in_the_row_that_waits_for_you():
    by, xpath = gem_actions.PLAYER_LINK
    assert "odottaa sinua pelaajan sivulla" in xpath
    assert "/joueur/fiche/" in xpath
