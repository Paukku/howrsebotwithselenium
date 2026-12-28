# Target: tests/test_divines_actions.py
"""The reward buttons of the divines."""

from actions.divines import divines_actions


def test_the_first_enabled_button_is_clicked_and_the_rest_are_left(monkeypatch):
    clicked = []

    def fake(driver, button_id):
        clicked.append(button_id)
        return button_id == "first"

    monkeypatch.setattr(divines_actions, "click_if_enabled", fake)
    assert divines_actions.click_first_enabled(None, ("first", "second")) is True
    assert clicked == ["first"]


def test_the_next_button_is_tried_when_the_first_is_missing(monkeypatch):
    clicked = []

    def fake(driver, button_id):
        clicked.append(button_id)
        return button_id == "second"

    monkeypatch.setattr(divines_actions, "click_if_enabled", fake)
    assert divines_actions.click_first_enabled(None, ("first", "second")) is True
    assert clicked == ["first", "second"]


def test_no_enabled_button_means_nothing_is_claimed(monkeypatch):
    monkeypatch.setattr(divines_actions, "click_if_enabled", lambda driver, button_id: False)
    assert divines_actions.click_first_enabled(None, ("first", "second")) is False