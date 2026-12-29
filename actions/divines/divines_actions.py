import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from selenium.common.exceptions import WebDriverException

from actions.care.care_actions import give_carrot, give_water
from actions.care.care_utils import click_button_by_id, click_button_by_text, click_if_enabled
from actions.divines.divines_care import nordic_and_space_care, solar_system_care
from actions.divines.divines_functions import (
  scratch_divine,
  spice_horse,
  take_japanese_ufo,
)
from actions.divines.dragon_battle import play_dragon_battle
from actions.divines.gem_actions import take_ufo, visit_player_page
from actions.divines.grid_game import play_grid_game
from actions.divines.play import toy_care
from actions.divines.reindeer import reindeer_care


def click_first_enabled(driver, button_ids):
  """Click the first of the buttons that exists and is enabled. Returns True if one was clicked."""
  return any(click_if_enabled(driver, button_id) for button_id in button_ids)


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DivineGroup:
  """Everything the bot does for one divine group. The empty default means nothing special."""

  action: Callable | None = None  # done first on the horse page: play, read, scratch, ...
  reward: Callable | None = None  # claims the reward (the popup is closed after it)
  care: Callable | None = None  # care(driver, horse, feed), used with the rule skip_normal_care
  competes: bool = True  # False: the group has no competitions
  finds_own_stable: bool = False  # True: the group's care looks for its own stable (wind horses)


def button(button_id):
  return partial(click_button_by_id, button_id=button_id)


def enabled_button(button_id):
  return partial(click_if_enabled, button_id=button_id)


def text_button(text):
  return partial(click_button_by_text, text=text)


# Every group of data/divines.json must be here, also those with nothing special: a test fails
# for a missing or an unknown group, so a new group is always a deliberate choice.
DIVINE_GROUPS = {
  "Art": DivineGroup(reward=text_button("Lunasta")),
  "Celtic": DivineGroup(action=button("boutonDivination"), reward=text_button("Hae palkinto")),
  "Chinese": DivineGroup(),
  "Christmas": DivineGroup(),
  "Crossover": DivineGroup(),
  "Dessert": DivineGroup(),
  "Dragon": DivineGroup(action=play_dragon_battle),
  "Egyptian": DivineGroup(action=scratch_divine),
  "Etria": DivineGroup(),
  "Fairy Tales": DivineGroup(
    action=button("boutonFairyTalesRead"), reward=text_button("Hae palkinto")
  ),
  "Fire": DivineGroup(action=button("boutonCarotte"), reward=enabled_button("boutonFireKdow")),
  "Gemstone": DivineGroup(),  # on hold: the extras of single horses are in divines.json
  "Grail": DivineGroup(),
  "Greek": DivineGroup(reward=text_button("Hanki")),
  "Hrim": DivineGroup(reward=enabled_button("doRosee")),
  "Japanese": DivineGroup(action=take_japanese_ufo),
  "Love": DivineGroup(),
  "Maori": DivineGroup(action=text_button("Tarkkaile"), reward=text_button("Hae palkinto")),
  "Marble": DivineGroup(reward=enabled_button("boutonRocksKdow")),
  "Metallic": DivineGroup(reward=enabled_button("boutonMetalsKdow")),
  "Mushroom": DivineGroup(),
  "Musketeers": DivineGroup(action=button("boutonMusketeerAsk"), reward=text_button("Hanki")),
  "Mystic": DivineGroup(reward=text_button("Hanki")),
  "Nordic": DivineGroup(care=nordic_and_space_care, competes=False),
  "Prehistoric": DivineGroup(),
  "Rainbow": DivineGroup(),
  "Reindeer": DivineGroup(care=reindeer_care, competes=False),
  "Sherlock Holmes": DivineGroup(action=play_grid_game),
  "Solar System": DivineGroup(care=solar_system_care, competes=False),
  "Space": DivineGroup(
    care=nordic_and_space_care, reward=text_button("Hae palkinto"), competes=False
  ),
  "Spice": DivineGroup(action=spice_horse, reward=enabled_button("boutonSpiceKdow")),
  "Stellar": DivineGroup(action=play_grid_game, reward=enabled_button("boutonStellarKdow")),
  "Tea": DivineGroup(action=button("boutonBoire"), reward=enabled_button("boutonTeaKdow")),
  "Toy": DivineGroup(care=toy_care, reward=text_button("Hanki")),
  "UltraPowerForce": DivineGroup(
    action=button("boutonMash"),
    reward=partial(click_first_enabled, button_ids=("boutonMechaTransfer", "boutonMechaKdow")),
  ),
  "Vegetable": DivineGroup(reward=text_button("Hanki")),
  "Water": DivineGroup(),
  "Wind": DivineGroup(competes=False, finds_own_stable=True),
  "Zodiac": DivineGroup(),
}

# Actions of a single horse, named in data/divines.json:
#   "first": done before anything else on the horse page (before the stable and the care)
#   "after_grooming": done right after the horse is groomed
#   "extra": done after the normal care
# For example {"group": "Gemstone", "extra": "water"} for a quartz.
HORSE_FIRST = {
  "ufo": take_ufo,  # gypse is a ufo on its own page: it has to be caught first
  "visit_page": visit_player_page,  # sapphire: visit the player it waits at
}

HORSE_AFTER_GROOMING = {
  "ufo": take_ufo,  # amethyst and onyx: the reward ufo comes when the horse is groomed
}

HORSE_EXTRAS = {
  "water": give_water,
  "carrot": give_carrot,
  "ufo": take_ufo,  # amethyst and onyx: the reward ufo comes when the horse is cared for
}


def run_named(actions, key, driver, horse):
  """Do the action the horse asks for with the field `key`. Returns False if it has none."""
  name = horse.get(key) if horse else None
  if not name:
    return False
  action = actions.get(name)
  if action is None:
    logger.warning("Tuntematon %s-toiminto %r hevoselle: ohitetaan", key, name)
    return False
  try:
    action(driver)
  except WebDriverException as error:
    # One horse's special action must not stop the care of all the other horses
    logger.warning("Toiminto %s=%r epäonnistui: %s", key, name, type(error).__name__)
    return False
  return True


def run_horse_first(driver, horse):
  return run_named(HORSE_FIRST, "first", driver, horse)


def run_horse_after_grooming(driver, horse):
  return run_named(HORSE_AFTER_GROOMING, "after_grooming", driver, horse)


def run_horse_extra(driver, horse):
  return run_named(HORSE_EXTRAS, "extra", driver, horse)