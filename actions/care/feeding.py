import logging
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from utils.waits import click_when_ready
from utils.random_time import sleep

logger = logging.getLogger(__name__)

FEED_BUTTON = (By.ID, "feed-button")
VIEW_TIMEOUT = 10

def wait_for_feeding_view(driver, timeout=VIEW_TIMEOUT):
  """The feeding view opens a moment after the feeding button is clicked: wait for it.

  Raises TimeoutException if it does not open, so that the caller can reload the page
  and start the feeding again.
  """
  WebDriverWait(driver, timeout).until(EC.element_to_be_clickable(FEED_BUTTON))


def press_feed_button(driver, timeout=VIEW_TIMEOUT):
  """Click the feed button and wait until the view closes, which means the horse is fed."""
  click_when_ready(driver, FEED_BUTTON, timeout=timeout, pause=None)
  WebDriverWait(driver, timeout).until(EC.invisibility_of_element_located(FEED_BUTTON))


def automated_feed(driver):
  wait_for_feeding_view(driver)
  press_feed_button(driver)


def feed_horse(driver, full_oats=False):
  """Set the hay and the oats to what the horse needs and feed. Returns True if it fed.

  If the horse needs nothing the feed button is not pressed.
  """
  wait_for_feeding_view(driver)

  hay_current, hay_target = get_feed_values(driver, "fourrage")
  oat_current, oat_target = get_feed_values(driver, "avoine")
  changed = False

  if hay_current < hay_target:
    select_slider_value(driver, "haySlider", hay_target)
    changed = True
  sleep()

  oat_amount = 15 if full_oats else oat_target + 1

  if oat_current < oat_target or full_oats:
    logger.info("Kauraa: %s", oat_amount)
    select_slider_value(driver, "oatsSlider", oat_amount)
    changed = True
  sleep()

  if changed:
    press_feed_button(driver)
  return changed

def get_feed_values(driver, section):
  current = int(driver.find_element(
      By.CSS_SELECTOR,
      f".section-{section}-quantity"
  ).text.split("/")[0].strip())

  target = int(driver.find_element(
      By.CSS_SELECTOR,
      f".section-{section}-target"
  ).text)

  return current, target

def select_slider_value(driver, slider_id, amount):
  slider_index = amount + 1
  slider = driver.find_element(
    By.ID,
    slider_id
  )

  slider.find_element(
    By.CSS_SELECTOR,
    f"li:nth-child({slider_index})"
  ).click()