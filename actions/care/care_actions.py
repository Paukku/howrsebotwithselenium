import logging
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By

from actions.care.feeding import automated_feed, feed_horse
from utils.random_time import short_sleep as sleep
from utils.waits import click_when_ready, try_click

from .care_utils import click_button_by_id, reload_horse_page

logger = logging.getLogger(__name__)

SPECIALISE_WESTERN = (By.CSS_SELECTOR, "#specialisationWestern button[type='submit']")
# The gear ids on the equip page differ only in this word, for example modele-selle-classique-3x
# and modele-selle-western-3x
GEAR_WORDS = {"classic": "classique", "western": "western"}

def grooming(driver):
  return click_button_by_id(driver, "boutonPanser")

def sleeping(driver):
  return click_button_by_id(driver, "boutonCoucher")

def give_water(driver):
  return click_button_by_id(driver, "boutonBoire")

def give_carrot(driver):
  return click_button_by_id(driver, "boutonCarotte")

def stroke(driver):
  return click_button_by_id(driver, "boutonCaresser")

def give_mash(driver):
  return click_button_by_id(driver, "boutonMash")

FEEDING_ATTEMPTS = 3


def feed_by_mode(driver, feed, full_oats):
    """The second part of feeding: the feeding view is open, now choose the food."""
    if full_oats:
        feed_horse(driver, full_oats=True)
    elif feed == "normal":
        feed_horse(driver)
    elif feed == "automated":
        automated_feed(driver)
    else:
        raise ValueError(f"Tuntematon ruokintatapa: {feed!r}")


def feeding(driver, feed, full_oats=False, skip_feeding=False):
  """Feed the horse. Returns True when it was fed or there was nothing to do, False if it failed.

  The feeding view is sometimes slow to open, or the whole page reloads in between, and then
  the second step does not find what it is looking for. The page is then reloaded and the
  feeding is started again from the beginning, at most FEEDING_ATTEMPTS times. A horse that
  cannot be fed is logged as an error, and the run goes on with the next horse.

  Without a feeding mode (feed is None) nothing is fed: the horse is fed by hand.
  """
  if skip_feeding or (feed is None and not full_oats):
    return True

  for attempt in range(1, FEEDING_ATTEMPTS + 1):
    try:
      if not click_button_by_id(driver, "boutonNourrir"):
        logger.info("Ruokintanappi ei ole klikattavissa: ruokinta ohitetaan")
        return True
      sleep()
      feed_by_mode(driver, feed, full_oats)
      return True
    except WebDriverException as error:
      logger.warning(
        "Ruokinta epäonnistui (yritys %d/%d): %s", attempt, FEEDING_ATTEMPTS, error.msg or error
      )
      if attempt < FEEDING_ATTEMPTS:
        reload_horse_page(driver)  # closes a view that was left open, too

  logger.error("Hevosta ei saatu ruokittua %d yrityksellä", FEEDING_ATTEMPTS)
  return False

def element_exists(driver, by, value):
  return len(driver.find_elements(by, value)) > 0

# Locators (put these near the top of care_actions.py)
SPECIALISATION_SUBMIT = (
    By.CSS_SELECTOR,
    "#specialisationClassique button[type='submit']",
)
EQUIP_LINK = (By.XPATH, "//a[.//span[normalize-space()='Varusta hevonen']]")
SADDLE_TAB = (By.XPATH, "//div[contains(@class, 'type')][normalize-space()='Satula']")
BRIDLE_TAB = (By.XPATH, "//div[contains(@class, 'type')][normalize-space()='Suitset']")
CONFIRM_GEAR = (By.XPATH, "//button[normalize-space()='Vahvista varusteet']")

def equip_gear(driver, style):
  """Equip the free gear of the stable: saddle pad, saddle and bridle of the given style."""
  word = GEAR_WORDS[style]

  # If the link never appears, the horse is probably already equipped
  if not try_click(driver, EQUIP_LINK):
      logger.info("Hevonen on mahdollisesti jo varustettu")
      return

  # From here on every step is required: a missing element raises
  # TimeoutException instead of confirming incomplete gear.
  click_when_ready(driver, (By.ID, f"modele-tapis-{word}-1x"), use_js=True)

  click_when_ready(driver, SADDLE_TAB)
  click_when_ready(driver, (By.ID, f"modele-selle-{word}-3x"), use_js=True)

  click_when_ready(driver, BRIDLE_TAB)
  click_when_ready(driver, (By.ID, f"modele-bride-{word}-3x"), use_js=True)

  click_when_ready(driver, CONFIRM_GEAR)


def equip_classic_gear(driver):
  # Optional step: only a horse that is not specialised yet has this form
  try_click(driver, SPECIALISATION_SUBMIT)
  equip_gear(driver, "classic")


def specialise_western(driver):
  """Specialise a horse that is not specialised yet in western riding."""
  click_when_ready(driver, SPECIALISE_WESTERN)


def equip_western_gear(driver):
  equip_gear(driver, "western")

def get_specialization(driver):
  western = driver.find_elements(
    By.CSS_SELECTOR,
    "#competition a.competition-barrel"
  )

  classic = driver.find_elements(
    By.CSS_SELECTOR,
    "#competition a.competition-trot"
  )

  if western:
    return "western"

  if classic:
    return "classic"

  return None

MISSION_BUTTON_IDS = ["boutonMissionEquus", "boutonMissionForet", "boutonMissionMontagne"]
MISSION_BUTTONS = (By.CSS_SELECTOR, ", ".join(f"#{i}" for i in MISSION_BUTTON_IDS))

def do_task(driver):
    """Start the task available in the horse's current stable, if any."""
    return try_click(driver, MISSION_BUTTONS)