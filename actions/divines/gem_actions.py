# Target: actions/care/gem_actions.py
"""Actions of the gemstone divines (group "Gemstone")."""

import logging
import time

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By

from utils.random_time import sleep
from utils.waits import wait_clickable

from .divines_functions import click_outside_popup

logger = logging.getLogger(__name__)

# The reward ufo of the gemstone horses is always the first one
GEM_UFO_ID = "Ufo_0"
UFO_GONE_WAIT = 10  # seconds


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