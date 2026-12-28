import logging
from selenium.webdriver.common.by import By

from ..care.care_actions import feeding, give_carrot, give_mash, give_water, grooming, stroke
from ..care.care_utils import set_automates
from .divines_functions import (
  check_right_special_walk,
  click_button_by_text,
  close_popup_if_present,
  take_right_special_walk,
  take_walk,
)

logger = logging.getLogger(__name__)



def solar_system_care(driver, horse, feed):
  walk = horse.get("walk")
  if not walk:
    return

  set_automates(driver, "walk", enabled=True)
  take_right_special_walk(driver)
  default_care(driver, feed, full_oats=True)
  take_right_special_walk(driver)

def nordic_and_space_care(driver, horse, feed ):
  special_walk_round(driver, horse)
  default_care(driver, feed, full_oats=True)
  special_walk_round(driver, horse)

GAUGES = {"Nordic": "block-mondes-nordiques", "Space": "block-alien-gauge"}
WALK_PASSES = 2  # after a reward the walks are checked again this many times at most


def special_walk_round(driver, horse):
  """Walk, claim the reward as soon as the gauge is full, and walk on if there is energy left.

  After a reward the page is checked again for the walk that gives plus points, and that
  walk is taken as long as it can be.
  """
  divine_type = horse.get("group")
  gauge_id = GAUGES.get(divine_type)
  if gauge_id is None:
    logger.warning("Tuntematon erikoislenkkihevonen: %s", divine_type)
    return

  for _ in range(WALK_PASSES):
    walk_pass(driver, divine_type, gauge_id)
    if not claim_reward(driver):
      return  # nothing to claim, so the gauge is not full: the walks are done for now


def claim_reward(driver):
  """Claim the reward if there is one. Returns True if it was claimed."""
  if not click_button_by_text(driver, text="Hae palkinto"):
    return False
  close_popup_if_present(driver)
  return True


def walk_pass(driver, divine_type, gauge_id):
  points_needed = get_points_needed(driver, gauge_id)
  logger.info(f"Points needed for {divine_type} divine: {points_needed}")
  set_automates(driver, "walk", enabled=True)

  if points_needed <= 0:
    return  # the gauge is full already: only the reward is left

  if points_needed < 9:
    walk = check_right_special_walk(driver)
    if not walk:
      return

    set_automates(driver, "walk", enabled=False)
    divineslider = f"walk{walk}Slider"
    divineSubmit = walk

    if points_needed <= 3:
      take_walk(driver, divineslider, divineSubmit, walk, 1)
    else:
      take_walk(driver, divineslider, divineSubmit, walk, 2)
  else:
    take_right_special_walk(driver)

def default_care(driver, feed, full_oats=False):
  grooming(driver)
  stroke(driver)
  stroke(driver)
  give_water(driver)
  give_carrot(driver)
  give_mash(driver)
  feeding(driver, feed, full_oats)

def get_points_needed(driver, gauge_id):
  gauge = driver.find_element(
    By.ID,
    gauge_id
  )

  current = int(
    gauge.get_attribute("data-progression")
  )

  goal_text = driver.find_element(
    By.CSS_SELECTOR,
    f"#{gauge_id}-goal span"
  ).text

  goal = int(goal_text.split()[0])

  return goal - current