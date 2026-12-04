# Target: tests/test_reserved_stable.py
"""Tests for moving a horse to a reserved or searched stable (actions/care/center.py)."""

import inspect
from itertools import product

import pytest
from selenium.common.exceptions import TimeoutException

from actions.care import center
from actions.training.horse_decision import HorseState, choose_stable, plan_horse

# The name of move_to_stable's owner parameter (the one that is not driver or stable).
# Passing the owner by keyword works whatever the parameter is called.
OWNER_PARAM = next(
    name
    for name in inspect.signature(center.move_to_stable).parameters
    if name not in ("driver", "stable")
)


def move(driver, stable, owner="owner_mark"):
    center.move_to_stable(driver, stable, **{OWNER_PARAM: owner})


def fail_if_called(*args, **kwargs):
    raise AssertionError("the page must not be touched")


def horse_state(**overrides):
    values = dict(
        age_months=100,
        energy=100,
        in_center=False,
        stable=None,
        forest_walks_left=False,
        mountain_walks_left=False,
        incomplete_skills=[],
        trainable_skills=[],
        can_compete_for_skills=False,
    )
    values.update(overrides)
    return HorseState(**values)


def all_stable_names_the_decision_can_return():
    """Every stable name plan_horse can put in `move_to`, found by trying all situations."""
    names = set()
    for in_center, forest, mountain, incomplete, trainable in product([True, False], repeat=5):
        state = horse_state(
            in_center=in_center,
            stable="forest",
            forest_walks_left=forest,
            mountain_walks_left=mountain,
            incomplete_skills=["ravi"] if incomplete else [],
            trainable_skills=["ravi"] if trainable else [],
        )
        plan = plan_horse(state)
        if plan.move_to:
            names.add(plan.move_to)
    return names


# --- change_to_reserved_stable


def test_an_empty_owner_raises_before_the_page_is_touched(monkeypatch, make_driver):
    monkeypatch.setattr(center, "try_click", fail_if_called)
    monkeypatch.setattr(center, "click_when_ready", fail_if_called)

    for owner in ("", None):
        with pytest.raises(ValueError):
            center.change_to_reserved_stable(make_driver(), owner)


def test_nothing_is_clicked_when_the_horse_is_already_in_a_stable(monkeypatch, make_driver):
    # No registration link means the horse is in a stable already
    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: False)
    monkeypatch.setattr(center, "click_when_ready", fail_if_called)

    center.change_to_reserved_stable(make_driver(), "owner_mark")


def test_registers_through_the_reserved_tab_and_the_owners_free_place(monkeypatch, make_driver):
    clicked = []
    monkeypatch.setattr(
        center, "try_click", lambda driver, locator, *a, **k: clicked.append(locator) or True
    )
    monkeypatch.setattr(
        center, "click_when_ready", lambda driver, locator, *a, **k: clicked.append(locator)
    )

    center.change_to_reserved_stable(make_driver(), "owner_mark")

    registration, reserved_tab, free_place = clicked
    assert registration == center.REGISTRATION_LINK
    assert reserved_tab == center.RESERVED_TAB
    _, xpath = free_place
    assert "'owner_mark'" in xpath
    assert "Vapaana" in xpath


def test_the_error_names_the_owner_and_lists_the_owners_on_the_page(
    monkeypatch, make_driver, make_element
):
    clicks = []

    def click_when_ready(driver, locator, *args, **kwargs):
        clicks.append(locator)
        if len(clicks) == 2:  # the reserved tab works, the owner's free place is missing
            raise TimeoutException()

    monkeypatch.setattr(center, "try_click", lambda *args, **kwargs: True)
    monkeypatch.setattr(center, "click_when_ready", click_when_ready)
    owners = [make_element(text="Joku Muu"), make_element(text="Toinen Omistaja")]

    with pytest.raises(RuntimeError) as error:
        center.change_to_reserved_stable(make_driver(fallback=owners), "owner_mark")

    message = str(error.value)
    assert "owner_mark" in message
    assert "Joku Muu" in message
    assert "Toinen Omistaja" in message


def test_change_to_own_stable_passes_the_owner_on(monkeypatch, make_driver):
    calls = []
    monkeypatch.setattr(
        center, "change_to_reserved_stable", lambda driver, owner: calls.append(owner)
    )

    center.change_to_own_stable(make_driver(), owner="Testaaja")

    assert calls == ["Testaaja"]


# --- move_to_stable


def test_move_to_stable_uses_the_saved_search_of_every_searched_stable(monkeypatch, make_driver):
    searches = []
    monkeypatch.setattr(
        center, "search_right_stable", lambda driver, name, days: searches.append((name, days))
    )
    monkeypatch.setattr(center, "change_to_reserved_stable", fail_if_called)

    for stable, saved_search in center.STABLE_SEARCHES.items():
        searches.clear()
        move(make_driver(), stable)
        assert searches == [saved_search], stable


def test_the_reserved_stable_uses_the_configured_owner_not_the_stable_name(
    monkeypatch, make_driver
):
    # The name the decision logic gives to a fully trained horse
    reserved_name = choose_stable(horse_state())
    owners = []
    monkeypatch.setattr(
        center, "change_to_reserved_stable", lambda driver, owner: owners.append(owner)
    )
    monkeypatch.setattr(center, "search_right_stable", fail_if_called)

    move(make_driver(), reserved_name, owner="owner_mark")

    assert owners == ["owner_mark"]  # not the internal name, which is not an owner


def test_move_to_stable_handles_every_stable_name_the_decision_can_return(
    monkeypatch, make_driver
):
    # Contract between plan_horse and move_to_stable: a name that one returns and the
    # other does not know would only show up in the middle of a long run.
    monkeypatch.setattr(center, "search_right_stable", lambda *args, **kwargs: None)
    monkeypatch.setattr(center, "change_to_reserved_stable", lambda *args, **kwargs: None)

    names = all_stable_names_the_decision_can_return()
    assert names, "the decision logic never asks for a stable move"
    for name in sorted(names):
        move(make_driver(), name)  # raises KeyError for a name that is not handled


def test_the_owner_has_to_be_given_by_keyword(monkeypatch, make_driver):
    # Regression: the owner and the stable name were mixed up when passed by position
    monkeypatch.setattr(center, "change_to_reserved_stable", fail_if_called)
    monkeypatch.setattr(center, "search_right_stable", fail_if_called)
    with pytest.raises(TypeError):
        center.move_to_stable(make_driver(), "forest", "owner_mark")


def test_an_unknown_stable_name_is_an_error(make_driver):
    with pytest.raises(KeyError):
        move(make_driver(), "beach")
