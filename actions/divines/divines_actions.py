import logging
from functools import partial

from ..care.care_actions import give_carrot, give_water
from ..care.care_utils import click_button_by_id, click_button_by_text, click_if_enabled
from .divines_care import nordic_and_space_care, solar_system_care
from .divines_functions import (
  scratch_divine,
  spice_horse,
  take_japanese_ufo,
)
from .dragon_battle import play_dragon_battle
from .gem_actions import take_ufo
from .grid_game import play_grid_game
from ..care.play import toy_care
from .reindeer import reindeer_care
from .wind import care_wind_horse


def click_first_enabled(driver, button_ids):
  """Click the first of the buttons that exists and is enabled. Returns True if one was clicked."""
  return any(click_if_enabled(driver, button_id) for button_id in button_ids)


logger = logging.getLogger(__name__)

DIVINE_ACTIONS = {
  "UltraPowerForce": partial(click_button_by_id, button_id="boutonMash"),
  "Fire": partial(click_button_by_id, button_id="boutonCarotte"),
  "Fairy Tales": partial(click_button_by_id, button_id="boutonFairyTalesRead"),
  "Musketeers": partial(click_button_by_id, button_id="boutonMusketeerAsk"),
  "Celtic": partial(click_button_by_id, button_id="boutonDivination"),
  "Tea": partial(click_button_by_id, button_id="boutonBoire"),
  "Maori": partial(click_button_by_text, text="Tarkkaile"),
  "Stellar": play_grid_game,
  "Sherlock Holmes": play_grid_game,
  "Dragon": play_dragon_battle,  # check the group name in divines.json

  "Egyptian": scratch_divine,
  "Shark": scratch_divine,
  "Japanese": take_japanese_ufo,
  "Spice": spice_horse,
  
}

REWARD_BUTTONS = {
  "Fire": partial(click_if_enabled,  button_id="boutonFireKdow"),
  "Tea": partial(click_if_enabled, button_id="boutonTeaKdow"),
  "Spice": partial(click_if_enabled, button_id="boutonSpiceKdow"),
  "Marble": partial(click_if_enabled, button_id="boutonRocksKdow"),
  "Stellar": partial(click_if_enabled, button_id="boutonStellarKdow"),
  "Hrim": partial(click_if_enabled, button_id="doRosee" ),
  "Celtic": partial(click_button_by_text, text="Hae palkinto"),
  "Fairy Tales": partial(click_button_by_text, text="Hae palkinto"),
  "Art": partial(click_button_by_text, text="Lunasta"),
  "Mystic": partial(click_button_by_text, text="Hanki"),
  "Metallic": partial(click_if_enabled, button_id="boutonMetalsKdow"),
  "Musketeers": partial(click_button_by_text, text="Hanki"),
  "Maori": partial(click_button_by_text, text="Hae palkinto"),
  "Space": partial(click_button_by_text, text="Hae palkinto"),
  "Mordic": partial(click_button_by_text, text="Hae palkinto"),
  "UltraPowerForce": partial(
    click_first_enabled, button_ids=("boutonMechaTransfer", "boutonMechaKdow")
  ),
  "Greek": partial(click_button_by_text, text="Hanki"),
  "Vegetable": partial(click_button_by_text, text="Hanki"),
  "Toy": partial(click_button_by_text, text="Hanki"),
  }

DIVINE_CARE = {
  "Vegetable": partial(click_button_by_id, button_id="boutonCarotte"),
  "Toy": toy_care,
  "Solar System": solar_system_care,
  "Nordic": nordic_and_space_care,
  "Space": nordic_and_space_care,
  "Reindeer": reindeer_care,
  "Wind": care_wind_horse,
}

# Extra actions of a single horse. A horse of divines.json asks for one with "extra", for
# example {"group": "Gemstone", "extra": "water"} for a quartz. Normal care is done too.
HORSE_EXTRAS = {
  "water": give_water,
  "carrot": give_carrot,
  "ufo": take_ufo,  # amethyst and onyx: the reward ufo comes when the horse is cared for
}


def run_horse_extra(driver, horse):
  """Do the extra action the horse asks for. Returns False if it has none."""
  name = horse.get("extra") if horse else None
  if not name:
    return False
  action = HORSE_EXTRAS.get(name)
  if action is None:
    logger.warning("Tuntematon extra-toiminto %r hevoselle: ohitetaan", name)
    return False
  action(driver)
  return True


NO_COMPETITION_DIVINES = {
  "Solar System",
  "Nordic",
  "Space",
  "Reindeer",
  "Wind",
}