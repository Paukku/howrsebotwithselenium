# Target: actions/care/gem_actions.py
"""Actions of the gemstone divines (group "Gemstone")."""

import logging
import time

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By

from utils.random_time import sleep
from utils.waits import wait_clickable

from actions.divines.divines_functions import click_outside_popup

logger = logging.getLogger(__name__)

# The reward ufo of the gemstone horses is always the first one
GEM_UFO_ID = "Ufo_0"
UFO_GONE_WAIT = 10  # seconds

# The sapphire waits on the page of a player who changes every day:
# <li class="grid-row"> ... <b>Safiiri</b> odottaa sinua pelaajan sivulla <b><a href="/joueur/fiche/?id=..">
PLAYER_LINK = (
  By.XPATH,
  "//li[contains(@class,'grid-row')][contains(., 'odottaa sinua pelaajan sivulla')]"
  "//a[contains(@href,'/joueur/fiche/')]",
)
HORSE_NAME = (By.CSS_SELECTOR, "h1.horse-name a")


def wait_until_gone(driver, locator, timeout):
  """Poll until the element is gone or hidden. Returns whether it was in time."""
  end = time.monotonic() + timeout
  while True:
    found = driver.find_elements(*locator)
    if not found or not found[0].is_displayed():
      return True
    if time.monotonic() >= end:
      return False
    time.sleep(0.2)


def take_ufo(driver, ufo_id=GEM_UFO_ID):
  """Catch the ufo and close its popup. Returns True if the ufo was caught.

  A missing ufo is not an error: the reward ufo shows up only sometimes, so this logs a
  warning and the care goes on.
  """
  locator = (By.ID, ufo_id)
  try:
    ufo = wait_clickable(driver, locator)
    driver.execute_script("arguments[0].click();", ufo)
  except (TimeoutException, WebDriverException) as error:
    logger.warning("Ufoa %s ei saatu klikattua: %s", ufo_id, type(error).__name__)
    return False

  if not wait_until_gone(driver, locator, UFO_GONE_WAIT):
    logger.warning("Ufo %s ei kadonnut klikkauksen jälkeen", ufo_id)
    return False
  sleep()
  click_outside_popup(driver)
  sleep()
  return True


def visit_player_page(driver):
  """Visit the page of the player the sapphire waits at, then come back to the horse page.

  The link is not there when the visit is already done, which is only logged. The horse page
  is opened again by its address, so the horse is the same whatever the player page did.
  Returns True if the player page was visited.
  """
  if not driver.find_elements(*PLAYER_LINK):
    logger.info("Pelaajalinkkiä ei ole: vierailu on jo tehty tai ei tarvita")
    return False

  horse_url = driver.current_url
  visited = False
  try:
    wait_clickable(driver, PLAYER_LINK).click()
    sleep()
    visited = True
  except (TimeoutException, WebDriverException) as error:
    logger.warning("Pelaajan sivulle ei päästy: %s", type(error).__name__)

  if driver.current_url != horse_url:
    driver.get(horse_url)
    try:
      wait_clickable(driver, HORSE_NAME)
    except TimeoutException:
      logger.warning("Hevosen sivu ei avautunut pelaajan sivun jälkeen: %s", horse_url)
      return False
    sleep()
  return visited
