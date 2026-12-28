# Target: tests/test_train_horses.py
"""Tests for the training run (actions/training/train_horses.py).

The work on the page is replaced with recorders, so these tests check the order of the
steps and the decisions: what is done for which horse, and how much may be spent.
"""

import logging

import pytest

from actions.training import train_horses
from actions.training.horse_decision import Action, HorseState, Plan

DONE_STABLE = {"owner": "Pizkunen", "days": 30, "max_price": 600}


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


# A fully trained horse that is not in a stable: it goes to the "done" stable
FULLY_TRAINED = horse_state()
OLD_HORSE = horse_state(age_months=298)


@pytest.fixture
def start(monkeypatch, make_driver):
    """Returns a function that runs run_training for the given horse states.

    The function returns (result, events, driver). The events list shows what was done.
    """

    caps = []

    def run(states, done_stable=DONE_STABLE, amount=None, price=600, stable_max_price=200):
        events = []
        caps.clear()
        remaining = iter(states)
        driver = make_driver()

        def record(name):
            return lambda *args, **kwargs: events.append(name)

        monkeypatch.setattr(train_horses, "read_state", lambda d: next(remaining))
        monkeypatch.setattr(train_horses, "set_automates", record("automates"))
        monkeypatch.setattr(train_horses, "grooming", record("grooming"))
        monkeypatch.setattr(train_horses, "give_water", record("water"))
        monkeypatch.setattr(train_horses, "feeding", record("feeding"))
        monkeypatch.setattr(train_horses, "check_energy", record("energy check"))
        monkeypatch.setattr(train_horses, "sleeping", record("sleeping"))
        monkeypatch.setattr(train_horses, "go_to_next_horse", record("next horse"))
        monkeypatch.setattr(
            train_horses, "run_action", lambda d, plan: events.append(("action", plan.action))
        )
        monkeypatch.setattr(
            train_horses,
            "move_to_stable",
            lambda d, stable, done_stable, search_max_price: (
                events.append(("move", stable, done_stable))
                or caps.append(search_max_price)
                or price
            ),
        )
        horses = amount if amount is not None else len(states)
        result = train_horses.run_training(driver, horses, 123, "automated", done_stable, stable_max_price)
        return result, events, driver

    run.caps = caps
    return run


# --- the steps for one horse


def test_a_horse_is_cared_for_in_the_usual_order(start):
    state = horse_state(in_center=True, stable="forest", forest_walks_left=True)

    result, events, driver = start([state])

    assert result == 1
    assert events == [
        "automates", "automates", "automates",
        "grooming",
        ("action", Action.FOREST_WALKS),
        "water", "feeding", "energy check", "sleeping",
    ]
    assert driver.visited[-1].endswith("cheval?id=123")


def test_the_next_horse_is_opened_between_horses_but_not_after_the_last(start):
    in_forest = horse_state(in_center=True, stable="forest", forest_walks_left=True)

    _, events, _ = start([in_forest, in_forest, in_forest])

    assert events.count("next horse") == 2
    assert events[-1] == "sleeping"


def test_a_horse_with_little_energy_is_only_cared_for(start):
    tired = horse_state(energy=30, forest_walks_left=True)

    _, events, _ = start([tired])

    assert ("action", Action.CARE_ONLY) in events
    assert not any(isinstance(event, tuple) and event[0] == "move" for event in events)
    assert "feeding" in events and "sleeping" in events


def test_the_run_ends_at_the_first_horse_that_is_old_enough(start, caplog):
    caplog.set_level(logging.INFO)
    young = horse_state(in_center=True, stable="forest", forest_walks_left=True)

    result, events, _ = start([young, OLD_HORSE, young], amount=3)

    assert result == 1  # one horse was processed
    assert events.count("sleeping") == 1
    assert "käsiteltiin 1 hevosta" in caplog.text


# --- the done stable and the money


def test_a_fully_trained_horse_is_moved_with_the_done_stable_setting(start):
    result, events, _ = start([FULLY_TRAINED])

    assert ("move", "done", DONE_STABLE) in events
    assert result == 1


def test_the_spending_of_the_run_is_added_up_and_shown(start, caplog):
    caplog.set_level(logging.INFO)
    start([FULLY_TRAINED, FULLY_TRAINED], price=600)

    assert "Equusta käytetty tämän ajon aikana: 1200" in caplog.text


def test_without_a_budget_every_horse_gets_its_place(start):
    result, events, _ = start([FULLY_TRAINED] * 3, price=600)

    assert result == 3
    assert [e for e in events if isinstance(e, tuple) and e[0] == "move"] == [
        ("move", "done", DONE_STABLE)
    ] * 3


def test_the_run_stops_before_a_place_that_could_exceed_the_budget(start, caplog):
    caplog.set_level(logging.INFO)
    setting = {**DONE_STABLE, "budget": 1000}

    result, events, _ = start([FULLY_TRAINED] * 3, done_stable=setting, price=600)

    moves = [e for e in events if isinstance(e, tuple) and e[0] == "move"]
    assert len(moves) == 1  # 600 spent, and 600 + 600 would be above 1000
    assert result == 1
    assert "budjetti" in caplog.text
    assert "Equusta käytetty tämän ajon aikana: 600" in caplog.text
    # Stopping because of the budget is a warning, the final total is plain information
    assert any(r.levelno == logging.WARNING and "budjetti" in r.getMessage() for r in caplog.records)


def test_horses_that_do_not_need_the_done_stable_ignore_the_budget(start):
    setting = {**DONE_STABLE, "budget": 0}
    walking = horse_state(in_center=True, stable="forest", forest_walks_left=True)

    result, _, _ = start([walking, walking], done_stable=setting)

    assert result == 2


@pytest.mark.parametrize(
    "setting",
    [
        {"owner": "Pizkunen", "days": 30},
        {"owner": "", "days": 30, "max_price": 600},
        {"owner": "Pizkunen", "days": 7, "max_price": 600},
        {"owner": "Pizkunen", "days": 30, "max_price": -5},
    ],
)
def test_a_bad_done_stable_setting_stops_the_run_before_the_browser_is_used(
    monkeypatch, make_driver, setting
):
    driver = make_driver()
    monkeypatch.setattr(train_horses, "read_state", lambda d: pytest.fail("must not read"))

    with pytest.raises(ValueError):
        train_horses.run_training(driver, 5, 123, "automated", setting, 200)

    assert driver.visited == []


# --- run_action


@pytest.mark.parametrize(
    "action, function",
    [
        (Action.FOREST_WALKS, "forest_walk"),
        (Action.MOUNTAIN_WALKS, "mountain_walk"),
        (Action.COMPETE, "run_compete"),
    ],
)
def test_run_action_calls_the_function_of_the_action(monkeypatch, action, function):
    calls = []
    monkeypatch.setattr(train_horses, function, lambda driver: calls.append(function))

    train_horses.run_action("driver", Plan(action))

    assert calls == [function]


def test_run_action_trains_the_skill_of_the_plan(monkeypatch):
    calls = []
    monkeypatch.setattr(train_horses, "train_skill", lambda driver, skill: calls.append(skill))

    train_horses.run_action("driver", Plan(Action.TRAIN_SKILL, skill="ravi"))

    assert calls == ["ravi"]


def test_run_action_does_nothing_for_care_only(monkeypatch):
    for name in ("forest_walk", "mountain_walk", "run_compete", "train_skill"):
        monkeypatch.setattr(train_horses, name, lambda *args: pytest.fail("must not act"))

    train_horses.run_action("driver", Plan(Action.CARE_ONLY))


def test_run_action_rejects_an_action_it_cannot_run():
    with pytest.raises(ValueError):
        train_horses.run_action("driver", Plan(Action.STOP))


# --- energy


@pytest.mark.parametrize(
    "skill, energy, carrot",
    [
        ("ravi", 50, True),
        ("laukka", 98, True),
        ("este", 10, True),
        ("ravi", 99, False),
        ("kestävyys", 50, False),
        ("nopeus", 10, False),
    ],
)
def test_the_carrot_is_given_before_the_demanding_trainings_only(monkeypatch, skill, energy, carrot):
    events = []
    monkeypatch.setattr(train_horses, "get_energy", lambda driver: energy)
    monkeypatch.setattr(train_horses, "give_carrot", lambda driver: events.append("carrot"))
    monkeypatch.setattr(
        train_horses, "select_auto_training", lambda driver, name: events.append(("train", name))
    )

    train_horses.train_skill("driver", skill)

    assert events == (["carrot"] if carrot else []) + [("train", skill)]


@pytest.mark.parametrize("energy, stroked", [(19, True), (20, False), (100, False)])
def test_a_tired_horse_is_stroked(monkeypatch, energy, stroked):
    events = []
    monkeypatch.setattr(train_horses, "get_energy", lambda driver: energy)
    monkeypatch.setattr(train_horses, "stroke", lambda driver: events.append("stroke"))

    train_horses.check_energy("driver")

    assert events == (["stroke"] if stroked else [])


# --- read_state


def test_read_state_puts_what_the_readers_find_into_the_state(monkeypatch, make_driver):
    monkeypatch.setattr(train_horses, "get_horse_age", lambda driver: "5y0m")
    monkeypatch.setattr(train_horses, "get_energy", lambda driver: 80)
    monkeypatch.setattr(train_horses, "get_stable", lambda driver: "mountain")
    monkeypatch.setattr(train_horses, "walks_left", lambda driver, walk: walk == "forest")
    monkeypatch.setattr(train_horses, "get_incomplete_skills", lambda driver: ["ravi"])
    monkeypatch.setattr(train_horses, "get_trainable_skills", lambda driver: ["laukka"])
    monkeypatch.setattr(train_horses, "can_compete_for_skills", lambda driver: True)

    state = train_horses.read_state(make_driver())

    assert state == HorseState(
        age_months=60,
        energy=80,
        in_center=True,
        stable="mountain",
        forest_walks_left=True,
        mountain_walks_left=False,
        incomplete_skills=["ravi"],
        trainable_skills=["laukka"],
        can_compete_for_skills=True,
    )


def test_a_horse_that_is_not_in_a_center_has_no_stable(monkeypatch, make_driver):
    monkeypatch.setattr(train_horses, "get_horse_age", lambda driver: "5y0m")
    monkeypatch.setattr(train_horses, "get_energy", lambda driver: 80)
    monkeypatch.setattr(train_horses, "get_stable", lambda driver: None)
    monkeypatch.setattr(train_horses, "walks_left", lambda driver, walk: False)
    monkeypatch.setattr(train_horses, "get_incomplete_skills", lambda driver: [])
    monkeypatch.setattr(train_horses, "get_trainable_skills", lambda driver: [])
    monkeypatch.setattr(train_horses, "can_compete_for_skills", lambda driver: False)

    state = train_horses.read_state(make_driver())

    assert state.in_center is False
    assert state.stable is None


# --- the saved searches (forest, mountain) cost equus too


def test_a_stable_move_gets_the_search_limit_of_the_setting(start):
    walking = horse_state(forest_walks_left=True, stable=None)
    start([walking], stable_max_price=200)
    assert start.caps == [200]


def test_the_search_limit_never_exceeds_what_the_budget_has_left(start):
    walking = horse_state(forest_walks_left=True, stable=None)
    setting = {**DONE_STABLE, "budget": 150}
    start([walking], done_stable=setting, stable_max_price=200)
    assert start.caps == [150]


def test_a_bad_search_limit_stops_the_run_before_the_browser_is_used(make_driver):
    driver = make_driver()
    for bad in (-1, "200", None, True):
        with pytest.raises(ValueError, match="stable_max_price"):
            train_horses.run_training(driver, 5, 123, "automated", DONE_STABLE, bad)
    assert driver.visited == []