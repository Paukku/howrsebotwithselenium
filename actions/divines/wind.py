# Target: actions/care/wind.py
"""The wind horses (group "Wind").

A wind horse collects wind power (a gauge in percent) by riding the walk that has a plus in
its tooltip. When the gauge is full the horse is sent into a storm, and it comes back the
next day with its reward, which comes by itself. Nothing else can be done after the storm
is started, so it is the last thing of the visit.

A horse is left alone (and still counted as handled by the care loop) when it is too old
or a walk gives too few points.
"""

import logging
import math
import re

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By

from utils.random_time import sleep
from utils.waits import click_when_ready

from ..care.care_utils import AGE_CELL, parse_age, set_automates
from ..care.center import PlaceUnavailable, is_in_stable, search_right_stable
from .divines_care import default_care
from .divines_functions import check_right_special_walk, take_right_special_walk
from ..care.play import Slider, run_slider

logger = logging.getLogger(__name__)

MAX_AGE_YEARS = 3100  # this old or older: not cared for
MIN_GAIN_PER_HOUR = 5  # a walk must give at least this many percentage points an hour
FULL = 100  # the gauge is full at this many percent
MANUAL_MAX_HOURS = (
  2  # a wind horse can walk 1 or 2 hours at a time: more needed means the automation
)
WALK_PASSES = 3  # how many times the walks are checked again in one round
STABLE_SEARCH = "tuulihevoset"
STABLE_DAYS_COLUMN = 8  # the 30 day column of the search results

WIND_POWER = (By.CSS_SELECTOR, "#vent-wrapper strong")
WIND_GAIN = (By.CSS_SELECTOR, "#girouette-body-content strong")
STORM_BUTTON = (By.ID, "doTempete")


def years_of(age):
  """The whole years of an age such as '3100y0m' (from parse_age). A foal is 0."""
  if age == "foal":
    return 0
  return int(age.split("y")[0])


def parse_number(text):
  """A number such as '80.0', '+7' or '80,5'. None if there is none."""
  match = re.search(r"[-+]?\d+(?:[.,]\d+)?", text or "")
  return float(match.group().replace(",", ".")) if match else None


def read_age_years(driver):
  """The age of the horse in years, or None if it cannot be read."""
  cells = driver.find_elements(*AGE_CELL)
  if not cells:
    return None
  try:
    return years_of(parse_age(cells[0].text))
  except ValueError:
    logger.warning("Tuulihevosen ikää ei voitu lukea: %r", cells[0].text)
    return None


def read_wind_power(driver):
  """The wind power of the horse in percent. None if the gauge is not on the page."""
  found = driver.find_elements(*WIND_POWER)
  return parse_number(found[0].text) if found else None


def read_gain_per_hour(driver):
  """The percentage points one hour of the right walk gives. None if it is not shown."""
  found = driver.find_elements(*WIND_GAIN)
  return parse_number(found[0].text) if found else None


def hours_needed(power, gain):
  """Whole hours of walking that fill the gauge. 0 if it is full already or gain is unknown."""
  if gain is None or gain <= 0 or power >= FULL:
    return 0
  return math.ceil((FULL - power) / gain)


def walk_slider(walk):
  """The slider of the walk "oceans", "montagnes" or "plaines" (the form is named the same way)."""
  return Slider(
    f"Tuulilenkki {walk}",
    f"boutonBalade-{walk}",
    (By.CSS_SELECTOR, f"#walk{walk}Slider li.slider-list"),
    (By.ID, f"walk-{walk}-submit"),
    (By.CSS_SELECTOR, f"#formbalade{walk.capitalize()} .fieldErrorText"),
  )


def find_stable(driver, max_price, wallet=None):
  """Put a horse that is not in a stable into one from the search "tuulihevoset", 30 days.

  The places cost equus, so the price is capped by max_price (and by what the wallet has
  left). Without max_price nothing is booked. Returns the price paid.
  """
  if is_in_stable(driver):
    return 0
  if max_price is None:
    logger.warning("Tuulihevonen ei ole tallissa, mutta wind_stable_max_price puuttuu: ei haeta")
    return 0

  cap = max_price if wallet is None else wallet.cap(max_price)
  try:
    price = search_right_stable(driver, STABLE_SEARCH, STABLE_DAYS_COLUMN, cap) or 0
  except PlaceUnavailable as error:
    logger.warning("Tuulihevoselle ei löytynyt tallipaikkaa rajojen sisällä: %s", error)
    return 0
  if wallet is not None:
    wallet.spend(price)
  return price


def walk_round(driver):
  """Walk the walks that give plus points until the gauge is full or nothing more can be done.

  Looks again after every walk which walk gives plus points. A lot of points to get: the
  walk automation does the walking. A few: the walk is taken by hand, as long as needed.
  """
  for _ in range(WALK_PASSES):
    power = read_wind_power(driver)
    gain = read_gain_per_hour(driver)
    if power is None:
      logger.warning("Tuulivoiman mittaria ei löytynyt: lenkkejä ei tehdä")
      return
    needed = hours_needed(power, gain)
    if needed == 0:
      return

    if needed > MANUAL_MAX_HOURS:
      set_automates(driver, "walk", enabled=True)
      take_right_special_walk(driver)
      return

    walk = check_right_special_walk(driver)
    if not walk:
      return
    set_automates(driver, "walk", enabled=False)
    if not run_slider(driver, walk_slider(walk), at_most=needed * 2):
      return  # no energy or no allowed step: nothing more to do


def start_storm(driver):
  """Start the storm. The horse is back the next day with its reward. Returns True if started."""
  try:
    click_when_ready(driver, STORM_BUTTON, use_js=True)
  except (TimeoutException, WebDriverException) as error:
    logger.warning("Myrskyn aloitus epäonnistui: %s", type(error).__name__)
    return False
  logger.info("Myrsky aloitettu")
  sleep()
  return True


def care_wind_horse(driver, feed, wind_stable_max_price=None, wallet=None):
  """Care for a wind horse. Returns False if the horse was left alone."""
  age = read_age_years(driver)
  if age is not None and age >= MAX_AGE_YEARS:
    logger.info("Tuulihevonen on %d vuotta: ei hoideta", age)
    return False

  gain = read_gain_per_hour(driver)
  if gain is None or gain < MIN_GAIN_PER_HOUR:
    logger.info(
      "Tuulihevonen: lenkistä saa %s pistettä tunnissa (alle %d): ei hoideta",
      gain,
      MIN_GAIN_PER_HOUR,
    )
    return False

  find_stable(driver, wind_stable_max_price, wallet)

  power = read_wind_power(driver)
  if power is not None and power >= FULL:
    logger.info("Tuulivoiman mittari on täynnä: myrsky")
    start_storm(driver)
    return True

  walk_round(driver)
  default_care(driver, feed, full_oats=True)
  walk_round(driver)

  power = read_wind_power(driver)
  if power is not None and power >= FULL:
    logger.info("Tuulivoiman mittari täyttyi: myrsky")
    start_storm(driver)
  return True
