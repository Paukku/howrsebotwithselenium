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


# --- the extra action of a single horse


def test_a_horse_with_an_extra_gets_it(monkeypatch):
    done = []
    monkeypatch.setitem(divines_actions.HORSE_EXTRAS, "water", lambda driver: done.append("water"))
    assert divines_actions.run_horse_extra(None, {"group": "Gemstone", "extra": "water"}) is True
    assert done == ["water"]


def test_a_horse_without_an_extra_gets_nothing():
    assert divines_actions.run_horse_extra(None, {"group": "Gemstone"}) is False
    assert divines_actions.run_horse_extra(None, None) is False


def test_an_unknown_extra_is_a_warning_and_nothing_is_done(caplog):
    assert divines_actions.run_horse_extra(None, {"extra": "dance"}) is False
    assert "dance" in caplog.text


def test_every_extra_used_in_divines_json_is_known():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "data" / "divines.json"
    horses = json.loads(path.read_text(encoding="utf-8"))
    unknown = {h["extra"] for h in horses.values() if h.get("extra")} - set(divines_actions.HORSE_EXTRAS)
    assert not unknown