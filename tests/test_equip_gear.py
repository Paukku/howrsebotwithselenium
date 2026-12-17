# Target: tests/test_equip_gear.py
"""Tests for equipping gear and specialising a horse (actions/care/care_actions.py)."""

import pytest
from selenium.webdriver.common.by import By

from actions.care import care_actions


@pytest.fixture
def clicks(monkeypatch):
    """Records the clicks. `link_is_there` says whether the "Varusta hevonen" link exists."""

    class Clicks(list):
        link_is_there = True

    recorded = Clicks()

    def try_click(driver, locator, *args, **kwargs):
        recorded.append(("try", locator))
        return recorded.link_is_there if locator == care_actions.EQUIP_LINK else True

    monkeypatch.setattr(care_actions, "try_click", try_click)
    monkeypatch.setattr(
        care_actions, "click_when_ready", lambda driver, locator, *a, **k: recorded.append(("click", locator))
    )
    return recorded


def ids_clicked(clicks):
    return [locator[1] for kind, locator in clicks if kind == "click" and locator[0] == By.ID]


@pytest.mark.parametrize(
    "style, word", [("classic", "classique"), ("western", "western")]
)
def test_the_gear_of_the_style_is_equipped_in_a_fixed_order(clicks, style, word):
    care_actions.equip_gear(object(), style)

    assert clicks == [
        ("try", care_actions.EQUIP_LINK),
        ("click", (By.ID, f"modele-tapis-{word}-1x")),
        ("click", care_actions.SADDLE_TAB),
        ("click", (By.ID, f"modele-selle-{word}-3x")),
        ("click", care_actions.BRIDLE_TAB),
        ("click", (By.ID, f"modele-bride-{word}-3x")),
        ("click", care_actions.CONFIRM_GEAR),
    ]


def test_nothing_is_changed_when_the_equip_link_is_missing(clicks):
    clicks.link_is_there = False

    care_actions.equip_gear(object(), "western")

    assert clicks == [("try", care_actions.EQUIP_LINK)]


def test_an_unknown_style_is_rejected_before_anything_is_clicked(clicks):
    with pytest.raises(KeyError):
        care_actions.equip_gear(object(), "tanssi")

    assert clicks == []


def test_a_classic_horse_that_is_not_specialised_is_specialised_first(clicks):
    care_actions.equip_classic_gear(object())

    assert clicks[0] == ("try", care_actions.SPECIALISATION_SUBMIT)
    assert ids_clicked(clicks) == [
        "modele-tapis-classique-1x",
        "modele-selle-classique-3x",
        "modele-bride-classique-3x",
    ]


def test_western_gear_is_equipped_without_a_specialisation_step(clicks):
    care_actions.equip_western_gear(object())

    assert ("try", care_actions.SPECIALISATION_SUBMIT) not in clicks
    assert ids_clicked(clicks) == [
        "modele-tapis-western-1x",
        "modele-selle-western-3x",
        "modele-bride-western-3x",
    ]


def test_the_western_specialisation_form_is_submitted(clicks):
    care_actions.specialise_western(object())

    assert clicks == [("click", (By.CSS_SELECTOR, "#specialisationWestern button[type='submit']"))]
