# Target: tests/test_compete.py
"""Tests for the COMPETE action (actions/training/compete.py)."""

import pytest

from actions.competitions import compete

TRAIL = {"Nopeus": 5.0}
REINING = {"Laukka": 9.0}


class Events(list):
  """What was done to the horse, in order. `show` sets what the page shows for the horse.

  `entered` is how many competition entries go through; None means all of them.
  """

  show = None
  entered = None


@pytest.fixture
def horse(monkeypatch):
  events = Events()
  monkeypatch.setattr(compete, "equip_classic_gear", lambda driver: events.append("equip"))
  monkeypatch.setattr(compete, "get_horse_age", lambda driver: events.append("page ready"))
  monkeypatch.setattr(compete, "do_task", lambda driver: events.append("task"))
  monkeypatch.setattr(
    compete,
    "competition",
    lambda driver, times, selectors, name, **kwargs: (
      events.append(("compete", times, selectors))
      or (times if events.entered is None else events.entered)
    ),
  )

  def show(specialization=None, equipped=True, gear_style="classic", gains=None, can_compete=True):
    monkeypatch.setattr(compete, "get_specialization", lambda driver: specialization)
    monkeypatch.setattr(compete, "is_equipped", lambda driver: equipped)
    monkeypatch.setattr(compete, "get_stable_gear_items", lambda driver: gear_style)
    monkeypatch.setattr(compete, "can_compete_for_skills", lambda driver: can_compete)
    monkeypatch.setattr(compete, "usable_competition_gains", lambda driver: gains or {})

  events.show = show
  return events


# --- prepare_for_competitions


def test_a_classic_horse_with_gear_is_ready(horse, make_driver):
  horse.show("classic", equipped=True)

  assert compete.prepare_for_competitions(make_driver()) is True
  assert "equip" not in horse


def test_a_western_horse_with_gear_is_ready_and_nothing_is_changed(horse, make_driver):
  horse.show("western", equipped=True, gear_style=None)

  assert compete.prepare_for_competitions(make_driver()) is True
  assert horse == []


def test_a_western_horse_without_gear_is_skipped_because_western_gear_is_not_supported(
  horse, make_driver
):
  horse.show("western", equipped=False)

  assert compete.prepare_for_competitions(make_driver()) is False
  assert "equip" not in horse


def test_a_horse_that_is_not_specialised_is_made_classic_and_the_page_is_reloaded(
  horse, make_driver
):
  horse.show(None, equipped=True, gear_style="classic")
  driver = make_driver()

  assert compete.prepare_for_competitions(driver) is True
  assert horse == ["equip", "page ready"]
  assert driver.refreshes == 1


def test_a_stable_with_other_than_classic_gear_is_not_used_for_a_horse_that_is_not_specialised(
  horse, make_driver
):
  horse.show(None, equipped=True, gear_style=None)

  assert compete.prepare_for_competitions(make_driver()) is False
  assert "equip" not in horse


# --- run_compete


def test_a_horse_that_can_gain_skills_competes(horse, make_driver):
  horse.show("classic", gains={"trot": {"Ravi": 4.0}})

  compete.run_compete(make_driver())

  assert [e for e in horse if e == "task"] == []
  assert horse[0][0] == "compete"


def test_a_horse_without_competitions_that_give_skills_does_the_task(horse, make_driver):
  horse.show("western", can_compete=False, gains={"trail-class": {}, "reining": {}})

  compete.run_compete(make_driver())

  assert horse == ["task"]


def test_a_horse_that_cannot_be_prepared_does_the_task(horse, make_driver):
  horse.show("western", equipped=False, can_compete=True, gains={"reining": REINING})

  compete.run_compete(make_driver())

  assert horse == ["task"]


# --- compete: one discipline, five times


def test_only_one_discipline_is_entered_five_times(horse, make_driver):
  horse.show("western", gains={"trail-class": TRAIL, "reining": REINING})

  done = compete.compete(make_driver(), 5)

  competes = [e for e in horse if isinstance(e, tuple)]
  assert len(competes) == 1
  assert competes[0][1] == 5
  assert done == 5


def test_the_discipline_with_the_larger_gain_is_chosen(horse, make_driver):
  horse.show("western", gains={"trail-class": TRAIL, "reining": REINING})

  compete.compete(make_driver(), 5)

  assert horse[0][2] == ["a.competition-reining"]  # 9.0 is more than 5.0


def test_the_rainbow_variant_is_used_when_it_gives_the_same(horse, make_driver):
  horse.show("western", gains={"trail-class": TRAIL, "trail-class-rainbow": TRAIL})

  compete.compete(make_driver(), 5)

  assert horse[0][2] == ["a.competition-trail-class-rainbow"]


def test_nothing_is_entered_when_no_competition_gives_skills(horse, make_driver):
  horse.show("western", gains={"trail-class": {}, "reining": {}})

  assert compete.compete(make_driver(), 5) == 0
  assert horse == []


def test_the_task_is_done_when_no_competition_entry_went_through(horse, make_driver):
  # For example when Howrse says that no competition is active
  horse.show("western", gains={"reining": REINING})
  horse.entered = 0

  compete.run_compete(make_driver())

  assert horse[0][0] == "compete"
  assert horse[-1] == "task"


def test_the_task_is_not_added_when_some_entries_went_through(horse, make_driver):
  horse.show("western", gains={"reining": REINING})
  horse.entered = 2

  compete.run_compete(make_driver())

  assert "task" not in horse
