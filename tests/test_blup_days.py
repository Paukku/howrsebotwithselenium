# Target: tests/test_blup_days.py
"""Tests for the BLUP schedules and for how a schedule's tasks are run.

The schedules are data, so a typo in one (for example "kouluu") would otherwise
only show up in the middle of a long run.
"""

import importlib
import pkgutil
import re

import pytest

from actions.blup import blup
from actions.blup.blup_days.blup_days import BLUP_DAYS

AGE_FORMAT = re.compile(r"\d+y\d+m")


# --- the schedules


def test_there_are_schedules():
    assert BLUP_DAYS
    assert all(schedule for schedule in BLUP_DAYS.values())


@pytest.mark.parametrize("breed", list(BLUP_DAYS))
def test_ages_have_the_expected_format(breed):
    bad = [age for age in BLUP_DAYS[breed] if not AGE_FORMAT.fullmatch(age)]
    assert not bad, f"{breed}: ages that are not like '3y10m': {bad}"


@pytest.mark.parametrize("breed", list(BLUP_DAYS))
def test_every_age_has_a_list_of_task_names(breed):
    for age, tasks in BLUP_DAYS[breed].items():
        assert isinstance(tasks, list), f"{breed} {age}: tasks must be a list"
        assert all(isinstance(task, str) and task.strip() for task in tasks), (
            f"{breed} {age}: empty or non-text task in {tasks}"
        )


@pytest.mark.parametrize("breed", list(BLUP_DAYS))
def test_every_task_is_known(breed):
    unknown = [
        (age, task)
        for age, tasks in BLUP_DAYS[breed].items()
        for task in tasks
        if not blup.is_known_task(task)
    ]
    assert not unknown, f"{breed}: unknown tasks (age, task): {unknown}"


@pytest.mark.parametrize("breed", list(BLUP_DAYS))
def test_competition_tasks_have_a_positive_amount(breed):
    bad = []
    for age, tasks in BLUP_DAYS[breed].items():
        for task in tasks:
            parts = task.split()
            if parts[0] in blup.COMPETITION_TASKS:
                if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) < 1:
                    bad.append((age, task))
    assert not bad, f"{breed}: competition tasks must look like 'estekisat 3': {bad}"


@pytest.mark.parametrize("breed", list(BLUP_DAYS))
def test_other_tasks_take_no_arguments(breed):
    bad = [
        (age, task)
        for age, tasks in BLUP_DAYS[breed].items()
        for task in tasks
        if task.split()[0] not in blup.COMPETITION_TASKS and len(task.split()) != 1
    ]
    assert not bad, f"{breed}: tasks with unexpected extra words: {bad}"


def test_every_breed_schedule_in_the_package_is_registered():
    package = importlib.import_module("actions.blup.blup_days")
    registered = list(BLUP_DAYS.values())
    missing = []

    for module_info in pkgutil.iter_modules(list(package.__path__)):
        if not module_info.name.startswith("blup_days_"):
            continue
        module = importlib.import_module(f"actions.blup.blup_days.{module_info.name}")
        schedules = [
            value
            for value in vars(module).values()
            if isinstance(value, dict) and value and all(AGE_FORMAT.fullmatch(k) for k in value)
        ]
        assert schedules, f"{module_info.name}: no schedule found in the module"
        missing += [module_info.name for schedule in schedules if schedule not in registered]

    assert not missing, f"Schedules that are not in BLUP_DAYS: {missing}"


# --- running a task


def test_run_task_rejects_an_unknown_task():
    with pytest.raises(ValueError):
        blup.run_task(object(), "kouluu")


def test_run_task_calls_a_simple_task_with_the_driver(monkeypatch):
    calls = []
    monkeypatch.setitem(blup.SIMPLE_TASKS, "metsä", lambda driver: calls.append(driver))

    blup.run_task("driver", "metsä")

    assert calls == ["driver"]


def test_run_task_gives_the_owner_to_tasks_that_need_it(monkeypatch):
    calls = []
    monkeypatch.setitem(
        blup.OWNER_TASKS, "metsätalli", lambda driver, owner: calls.append((driver, owner))
    )

    blup.run_task("driver", "metsätalli", owner="Testaaja")

    assert calls == [("driver", "Testaaja")]


def test_a_task_that_needs_the_owner_fails_clearly_without_one():
    with pytest.raises(ValueError, match="own_stable_owner"):
        blup.run_task("driver", "metsätalli")


def test_run_task_trains_the_named_skill(monkeypatch):
    calls = []
    monkeypatch.setattr(blup, "select_auto_training", lambda driver, skill: calls.append(skill))

    blup.run_task("driver", "koulu")

    assert calls == ["koulu"]


def test_run_task_passes_the_competition_amount_as_a_number(monkeypatch):
    calls = []
    monkeypatch.setitem(
        blup.COMPETITION_TASKS, "estekisat", lambda driver, amount: calls.append(amount)
    )

    blup.run_task("driver", "estekisat 3")

    assert calls == [3]


def test_manual_competitions_wait_for_enter(monkeypatch):
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt="": prompts.append(prompt) or "")

    blup.run_task("driver", "RAVIKISAT")

    assert len(prompts) == 1