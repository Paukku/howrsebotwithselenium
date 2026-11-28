# Target: tests/test_competitions.py  (run from the repo root: python -m pytest)

import actions.competitions.competitions as comp


class FakeElement:
    def __init__(self, displayed=True):
        self.displayed = displayed
        self.clicks = 0

    def is_displayed(self):
        return self.displayed

    def click(self):
        self.clicks += 1


class FakeDriver:
    def __init__(self, elements_by_selector):
        self.elements_by_selector = elements_by_selector

    def find_elements(self, by, selector):
        return self.elements_by_selector.get(selector, [])


RAINBOW = "a.competition-dressage-rainbow"
NORMAL = "a.competition-dressage"


def test_prefers_the_rainbow_link_when_both_are_visible():
    rainbow, normal = FakeElement(), FakeElement()
    driver = FakeDriver({RAINBOW: [rainbow], NORMAL: [normal]})
    assert comp.find_visible(driver, [RAINBOW, NORMAL]) is rainbow


def test_skips_a_hidden_rainbow_link_on_other_days():
    hidden_rainbow, normal = FakeElement(displayed=False), FakeElement()
    driver = FakeDriver({RAINBOW: [hidden_rainbow], NORMAL: [normal]})
    assert comp.find_visible(driver, [RAINBOW, NORMAL]) is normal


def test_returns_none_when_nothing_is_visible():
    driver = FakeDriver({RAINBOW: [FakeElement(displayed=False)]})
    assert comp.find_visible(driver, [RAINBOW, NORMAL]) is None


def test_click_competition_succeeds(monkeypatch):
    monkeypatch.setattr(comp, "sleep", lambda: None)
    monkeypatch.setattr(comp, "close_error_popup", lambda driver, **kwargs: None)
    button = FakeElement()
    driver = FakeDriver({NORMAL: [button]})

    assert comp.click_competition(driver, [RAINBOW, NORMAL], "Koulukisa") is True
    assert button.clicks == 1


def test_click_competition_fails_when_an_error_popup_appears_after_the_click(monkeypatch):
    monkeypatch.setattr(comp, "sleep", lambda: None)
    popups = iter([None, "Hevosella ei ole tarpeeksi energiaa"])  # before, after the click
    monkeypatch.setattr(comp, "close_error_popup", lambda driver, **kwargs: next(popups))
    driver = FakeDriver({NORMAL: [FakeElement()]})

    assert comp.click_competition(driver, [NORMAL], "Koulukisa") is False


def test_click_competition_gives_up_when_the_link_never_appears(monkeypatch):
    monkeypatch.setattr(comp, "sleep", lambda: None)
    monkeypatch.setattr(comp, "close_error_popup", lambda driver, **kwargs: None)
    driver = FakeDriver({})

    assert comp.click_competition(driver, [NORMAL], "Koulukisa", max_wait=0) is False
    assert comp.click_competition(driver, [NORMAL], "Koulukisa", retry=False) is False
