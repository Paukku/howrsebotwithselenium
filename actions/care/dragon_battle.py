# Target: actions/care/dragon_battle.py
"""The daily dragon battle of the dragon divines.

A dragon has a few hearts. Every action (heal, defend, attack) is a round of the battle,
and a lost heart is shown as `life-dragon opacity-50`. When no heart is left the battle
cannot be played any more. After every round an animation popup covers the page until it
is skipped. When the gauge fills up the reward comes as a popup by itself.
"""

import logging
import random
import time

from selenium.webdriver.common.by import By

from utils.random_time import short_sleep as sleep

from .divines_functions import close_popup_if_present

logger = logging.getLogger(__name__)

HEARTS = (By.CSS_SELECTOR, "#fightDragon .life-dragon")
LOST_HEART = "opacity-50"
FIGHT_POPUP = (By.ID, "dragonFightBox")
SKIP_BUTTON = (By.CSS_SELECTOR, "#dragonFightBox .js-fightanim__button__skip")
ACTION_IDS = ("boutonDragonHeal", "boutonDragonDefend", "boutonDragonAttack")
DISABLED = "action-disabled"

MAX_ROUNDS = 30  # safety net against a battle that never ends
MAX_STALLS = 2  # rounds in a row where nothing seemed to happen
POPUP_WAIT = 4  # seconds to wait for the animation popup after an action
POPUP_CLOSE_WAIT = 15  # seconds the animation may take to go away, "Ohita" pressed again and again
SKIP_INTERVAL = 0.6  # seconds between two presses of "Ohita"


def hearts_left(driver):
    """(hearts left, hearts in all). (0, 0) if the page has no battle."""
    hearts = driver.find_elements(*HEARTS)
    left = [h for h in hearts if LOST_HEART not in (h.get_attribute("class") or "")]
    return len(left), len(hearts)


def usable_actions(driver):
    """The ids of the action buttons that exist and are not disabled."""
    usable = []
    for button_id in ACTION_IDS:
        found = driver.find_elements(By.ID, button_id)
        if found and DISABLED not in (found[0].get_attribute("class") or ""):
            usable.append(button_id)
    return usable


def wait_for(condition, timeout):
    """Poll until the condition is true. Returns whether it became true in time."""
    end = time.monotonic() + timeout
    while True:
        if condition():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.2)


def popup_visible(driver):
  """True while the fight animation shows. The box may stay in the page, hidden, afterwards."""
  return any(box.is_displayed() for box in driver.find_elements(*FIGHT_POPUP))


def skip_fight_popup(driver):
  """Skip the fight animation. Returns True if there was one.

  One press of "Ohita" is not always enough, so it is pressed again until the animation
  is gone or hidden, or it has taken POPUP_CLOSE_WAIT seconds.
  """
  if not wait_for(lambda: popup_visible(driver), POPUP_WAIT):
    return False

  end = time.monotonic() + POPUP_CLOSE_WAIT
  while popup_visible(driver):
    skips = driver.find_elements(*SKIP_BUTTON)
    if skips:
      driver.execute_script("arguments[0].click();", skips[0])
    if time.monotonic() >= end:
      logger.warning("Taisteluanimaatio ei sulkeutunut Ohita-napilla %d s kuluessa", POPUP_CLOSE_WAIT)
      break
    time.sleep(SKIP_INTERVAL)
  sleep()
  return True


def play_dragon_battle(driver, rng=random):
    """Play rounds with a random action until the hearts run out.

    Returns the number of rounds played. Does nothing, and returns 0, if the page has no
    battle or no hearts are left.
    """
    left, total = hearts_left(driver)
    if total == 0:
        return 0
    if left == 0:
        logger.info("Lohikäärmeen sydämet ovat loppu: taistelua ei pelata")
        return 0

    rounds = 0
    stalls = 0
    while left > 0 and rounds < MAX_ROUNDS:
        options = usable_actions(driver)
        if not options:
            logger.info("Taistelun toimintoja ei ole käytettävissä: lopetetaan")
            break

        action = rng.choice(options)
        button = driver.find_elements(By.ID, action)[0]
        logger.info("Taistelu: %s (sydämiä %d/%d)", action, left, total)
        driver.execute_script("arguments[0].click();", button)
        rounds += 1

        popup_seen = skip_fight_popup(driver)
        close_popup_if_present(driver)  # the reward comes as a popup when the gauge is full

        new_left, _ = hearts_left(driver)
        stalls = 0 if popup_seen or new_left != left else stalls + 1
        left = new_left
        if stalls >= MAX_STALLS:
            logger.warning("Taistelu ei edennyt %d kierrokseen: lopetetaan", stalls)
            break

    logger.info("Taistelu päättyi: %d kierrosta, sydämiä jäljellä %d", rounds, left)
    return rounds