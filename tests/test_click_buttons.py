# Target: tests/test_click_buttons.py
"""Tests for the click helpers by button id and for the actions that use them."""

import logging

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By

from actions.care import care_actions, care_utils
from actions.training import training
from utils import waits


def fake_click_that(result, calls):
    """A replacement for waits.click_when_ready: records the call, then returns or raises."""

    def click(driver, locator, timeout=10, **options):
        calls.append((locator, timeout, options))
        if isinstance(result, Exception):
            raise result

    return click


# --- click_button_by_id: for buttons that may legitimately be missing


def test_a_clickable_button_is_clicked_and_true_is_returned(monkeypatch):
    calls = []
    monkeypatch.setattr(waits, "click_when_ready", fake_click_that(None, calls))

    assert care_utils.click_button_by_id(object(), "boutonPanser") is True
    assert calls == [((By.ID, "boutonPanser"), 3, {"use_js": True})]


def test_a_button_that_does_not_become_clickable_returns_false_and_says_which(
    monkeypatch, caplog
):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(waits, "click_when_ready", fake_click_that(TimeoutException(), []))

    assert care_utils.click_button_by_id(object(), "boutonPanser") is False
    assert "boutonPanser" in caplog.text


def test_other_errors_are_not_hidden(monkeypatch):
    error = StaleElementReferenceException()
    monkeypatch.setattr(waits, "click_when_ready", fake_click_that(error, []))

    with pytest.raises(StaleElementReferenceException):
        care_utils.click_button_by_id(object(), "boutonPanser")


# --- click_required_button_by_id: for buttons that have to be there


def test_a_required_button_is_clicked(monkeypatch):
    calls = []
    monkeypatch.setattr(care_utils, "click_when_ready", fake_click_that(None, calls))

    care_utils.click_required_button_by_id(object(), "boutonBalade-foret")

    assert calls == [((By.ID, "boutonBalade-foret"), 3, {"use_js": True})]


def test_a_missing_required_button_raises_an_error_that_names_it(monkeypatch):
    monkeypatch.setattr(care_utils, "click_when_ready", fake_click_that(TimeoutException(), []))

    with pytest.raises(TimeoutException, match="boutonBalade-foret"):
        care_utils.click_required_button_by_id(object(), "boutonBalade-foret")


# --- the care actions tell whether they were done


@pytest.mark.parametrize(
    "action, button_id",
    [
        ("grooming", "boutonPanser"),
        ("sleeping", "boutonCoucher"),
        ("give_water", "boutonBoire"),
        ("give_carrot", "boutonCarotte"),
        ("stroke", "boutonCaresser"),
        ("give_mash", "boutonMash"),
    ],
)
@pytest.mark.parametrize("clicked", [True, False])
def test_a_care_action_returns_whether_the_button_was_clicked(monkeypatch, action, button_id, clicked):
    seen = []
    monkeypatch.setattr(
        care_actions, "click_button_by_id", lambda driver, id: seen.append(id) or clicked
    )

    assert getattr(care_actions, action)(object()) is clicked
    assert seen == [button_id]


# --- walks and training: the button has to be there


def test_the_forest_walk_needs_its_button_but_not_the_rainbow_one(monkeypatch):
    required, optional = [], []
    monkeypatch.setattr(training, "click_required_button_by_id", lambda d, id: required.append(id))
    monkeypatch.setattr(training, "click_button_by_id", lambda d, id: optional.append(id))

    training.forest_walk(object())

    assert required == ["boutonBalade-foret"]
    assert optional == ["boutonBalade-foret-rainbow"]


@pytest.mark.parametrize(
    "walk, button_id",
    [("mountain_walk", "boutonBalade-montagne"), ("beach_walk", "boutonBalade-plage")],
)
def test_the_other_walks_need_their_button(monkeypatch, walk, button_id):
    required = []
    monkeypatch.setattr(training, "click_required_button_by_id", lambda d, id: required.append(id))
    monkeypatch.setattr(training, "click_button_by_id", lambda d, id: pytest.fail("not optional"))

    getattr(training, walk)(object())

    assert required == [button_id]


def test_a_walk_that_cannot_be_clicked_is_an_error_not_a_silent_skip(monkeypatch):
    monkeypatch.setattr(care_utils, "click_when_ready", fake_click_that(TimeoutException(), []))

    with pytest.raises(TimeoutException, match="boutonBalade-montagne"):
        training.mountain_walk(object())


def test_skill_training_clicks_the_button_of_the_skill(monkeypatch):
    clicked = []
    monkeypatch.setattr(training, "click_required_button_by_id", lambda d, id: clicked.append(id))

    training.select_auto_training(object(), "ravi")

    assert clicked == ["training-trot-submit"]


def test_an_unknown_training_is_rejected_before_anything_is_clicked(monkeypatch):
    monkeypatch.setattr(training, "click_required_button_by_id", lambda d, id: pytest.fail("click"))

    with pytest.raises(ValueError):
        training.select_auto_training(object(), "tanssi")


# --- change_specialization: every step has to work


@pytest.fixture
def specialisation(monkeypatch):
    steps = []
    monkeypatch.setattr(care_utils, "click_when_ready", lambda d, locator, *a, **k: steps.append(locator))
    monkeypatch.setattr(care_utils, "click_required_button_by_id", lambda d, id: steps.append(id))
    return steps


def test_the_specialisation_steps_are_done_in_order(monkeypatch, specialisation):
    monkeypatch.setattr(
        care_utils, "click_link_by_text", lambda d, text: specialisation.append(text) or True
    )

    care_utils.change_specialization(object())

    assert [step if isinstance(step, str) else step[1] for step in specialisation] == [
        "div.options-button button",
        "Muokkaa profiilia",
        "horseNameRespecialisationWestern",
        "#horseName button[type='submit']",
    ]


def test_a_missing_profile_link_stops_before_anything_is_changed(monkeypatch, specialisation):
    monkeypatch.setattr(care_utils, "click_link_by_text", lambda d, text: False)

    with pytest.raises(RuntimeError, match="Muokkaa profiilia"):
        care_utils.change_specialization(object())

    assert len(specialisation) == 1  # only the menu was opened