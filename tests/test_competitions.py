# Target: tests/test_competitions.py  (run from the repo root: python -m pytest)

import pytest

import actions.competitions.competitions as comp


class FakeElement:
    def __init__(self, displayed=True, text=""):
        self.displayed = displayed
        self.text = text
        self.clicks = 0

    def is_displayed(self):
        return self.displayed

    def click(self):
        self.clicks += 1


class FakeDriver:
    def __init__(self, elements_by_selector):
        self.elements_by_selector = elements_by_selector
        self.refreshes = 0
        self.scripts = []

    def find_elements(self, by, selector):
        return self.elements_by_selector.get(selector, [])

    def refresh(self):
        self.refreshes += 1

    def execute_script(self, script, *args):
        self.scripts.append(args)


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


# --- closing the Howrse error message


class Node:
    """A tiny stand-in for an element in a page tree, for find_close_control."""

    def __init__(self, parent=None, controls=()):
        self.parent = parent
        self.controls = list(controls)

    def find_element(self, by, value):
        if self.parent is None:
            raise comp.WebDriverException("no parent")
        return self.parent

    def find_elements(self, by, value):
        return self.controls


def test_close_control_search_starts_from_the_nearest_container():
    near, far = FakeElement(), FakeElement()
    top = Node(controls=[far])
    popup = Node(parent=Node(parent=top, controls=[near]))

    assert comp.find_close_control(popup) is near


def test_close_control_search_skips_hidden_controls_and_gives_up_at_the_top():
    hidden = FakeElement(displayed=False)
    popup = Node(parent=Node(controls=[hidden]))

    assert comp.find_close_control(popup) is None


def popup_with_message(text="Et voi jatkaa..."):
    return FakeElement(text=text)


def test_no_error_message_means_nothing_to_close(monkeypatch):
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: None)

    assert comp.close_error_popup(FakeDriver({})) is None


def test_the_first_way_that_works_is_the_last_one_tried(monkeypatch):
    tried = []
    ways = [
        ("first", lambda driver, popup: tried.append("first")),
        ("second", lambda driver, popup: tried.append("second")),
    ]
    monkeypatch.setattr(comp, "DISMISSALS", ways)
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: popup_with_message())
    monkeypatch.setattr(comp, "error_is_gone", lambda driver, timeout=2: True)
    driver = FakeDriver({})

    assert comp.close_error_popup(driver) == "Et voi jatkaa..."
    assert tried == ["first"]
    assert driver.refreshes == 0


def test_a_way_that_does_not_exist_or_does_not_help_is_followed_by_the_next(monkeypatch):
    tried = []

    def missing(driver, popup):
        tried.append("missing")
        raise LookupError("no such control")

    ways = [
        ("missing", missing),
        ("useless", lambda driver, popup: tried.append("useless")),
        ("works", lambda driver, popup: tried.append("works")),
    ]
    monkeypatch.setattr(comp, "DISMISSALS", ways)
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: popup_with_message())
    gone = iter([False, True])  # after "useless", after "works"
    monkeypatch.setattr(comp, "error_is_gone", lambda driver, timeout=2: next(gone))
    driver = FakeDriver({})

    assert comp.close_error_popup(driver)
    assert tried == ["missing", "useless", "works"]
    assert driver.refreshes == 0


def test_the_page_is_reloaded_when_no_way_works(monkeypatch):
    monkeypatch.setattr(comp, "DISMISSALS", [("useless", lambda driver, popup: None)])
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: popup_with_message())
    gone = iter([False, True])  # after the way, after the reload
    monkeypatch.setattr(comp, "error_is_gone", lambda driver, timeout=2: next(gone))
    driver = FakeDriver({})

    assert comp.close_error_popup(driver)
    assert driver.refreshes == 1


def test_a_message_that_cannot_be_closed_is_reported_with_the_html_around_it(monkeypatch):
    monkeypatch.setattr(comp, "DISMISSALS", [])
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: popup_with_message())
    monkeypatch.setattr(comp, "error_is_gone", lambda driver, timeout=2: False)
    monkeypatch.setattr(comp, "describe_error_box", lambda driver, popup: "<div id='box'></div>")

    with pytest.raises(RuntimeError) as error:
        comp.close_error_popup(FakeDriver({}))

    assert "Et voi jatkaa..." in str(error.value)
    assert "<div id='box'></div>" in str(error.value)


def test_short_reason_keeps_only_the_first_line():
    error = comp.ElementClickInterceptedException("element click intercepted\nStacktrace: ...")
    assert "element click intercepted" in comp.short_reason(error)
    assert "Stacktrace" not in comp.short_reason(error)


def test_the_popup_close_selector_accepts_any_kind_of_element():
    selector = comp.POPUP_CLOSE[1]
    assert "button" not in selector  # the close control may be a link, a span, a div ...
    assert "popupview__close" in selector


def test_the_topmost_visible_popup_close_control_is_clicked():
    hidden, lower, topmost = FakeElement(displayed=False), FakeElement(), FakeElement()
    driver = FakeDriver({comp.POPUP_CLOSE[1]: [hidden, lower, topmost]})

    comp.click_popup_close_button(driver, popup=None)

    assert driver.scripts == [(topmost,)]


def test_a_missing_popup_close_control_is_reported_to_the_ladder():
    driver = FakeDriver({comp.POPUP_CLOSE[1]: [FakeElement(displayed=False)]})

    with pytest.raises(LookupError):
        comp.click_popup_close_button(driver, popup=None)


def test_the_message_and_the_way_it_was_closed_are_logged(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.INFO)
    monkeypatch.setattr(comp, "DISMISSALS", [("escape key", lambda driver, popup: None)])
    monkeypatch.setattr(comp, "find_error_popup", lambda driver, timeout=1: FakeElement(text="Et voi jatkaa..."))
    monkeypatch.setattr(comp, "error_is_gone", lambda driver, timeout=2: True)

    comp.close_error_popup(FakeDriver({}))

    messages = [(r.levelname, r.getMessage()) for r in caplog.records]
    assert ("WARNING", "Howrse-virheilmoitus: Et voi jatkaa...") in messages
    assert ("INFO", "Virheilmoitus suljettu: escape key") in messages