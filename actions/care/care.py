import logging
import json
import random
from pathlib import Path

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from actions.care.center import Wallet, center_automated, check_done_stable
from utils.random_time import random_wait, sleep

from actions.care.care_actions import do_task, feeding, grooming, sleeping
from actions.care.care_utils import set_automates
from actions.divines.reindeer import WALK_AUTOMATION
from actions.divines.wind import care_wind_horse
from actions.divines.divines_actions import (
  DIVINE_GROUPS,
  DivineGroup,
  run_horse_after_grooming,
  run_horse_extra,
  run_horse_first,
)
from actions.divines.divines_functions import close_popup_if_present, divine_competition

logger = logging.getLogger(__name__)


BASE_DIR = Path(__file__).resolve().parent.parent.parent

with open(BASE_DIR / "data" / "divines.json", encoding="utf-8") as f:
  DIVINES = json.load(f)


def take_care_horses(
  driver, feeding, horse, owner, skip_feeding, fallback, wind_stable_max_price=None
):
  if fallback:  # without a fallback only the own stable is used
    check_done_stable(fallback, name="fallback_stable")
  wallet = Wallet(fallback.get("budget") if fallback else None)
  count = 0
  is_it_break = 0
  break_after = randomNumberOfHorses()
  driver.get("http://www.howrse.fi/elevage/chevaux/")
  sleep()

  driver.get(f"https://www.howrse.fi/elevage/chevaux/cheval?id={horse['id']}")
  sleep()
  set_automates(driver, "competition", enabled=True)

  try:
    while count < horse["amount"]:
      take_care_one_horse(
        driver, feeding, owner, skip_feeding, fallback, wallet, wind_stable_max_price
      )

      count += 1
      is_it_break += 1
      logger.info(count)
      break_after = check_break(break_after, is_it_break)
      driver.find_element(By.ID, "nav-next").click()
      sleep()
  finally:
    WALK_AUTOMATION.restore(driver)  # the run is over: the walk automation goes back on


def take_care_one_horse(
  driver, feed, owner, skip_feeding, fallback, wallet=None, wind_stable_max_price=None
):
  horse_name = get_horse_name(driver)

  handle_random_ufo(driver)

  horse = DIVINES.get(horse_name)
  group = get_group(horse)
  run_horse_first(driver, horse)  # for example the ufo of gypse comes before everything else
  if not (horse and horse["group"] == "Reindeer"):
    WALK_AUTOMATION.restore(driver)  # no more reindeer: the automation goes back on

  if group and group.finds_own_stable:
    # Wind horses find their own stable, and an old horse or a poor walk means no care at all
    care_wind_horse(driver, feed, wind_stable_max_price, wallet)
    return

  center_automated(driver, owner=owner, fallback=fallback, wallet=wallet)

  if horse:
    divine_type = horse["group"]
    logger.info(divine_type)
    do_divine_action(driver, group)

    rules = horse.get("rules", [])

    if "skip_normal_care" in rules:
      if "skip_divine_care" not in rules:
        if group.care:
          group.care(driver, horse, feed)
        return
    if group.competes:
      divine_competition(driver)

  do_task(driver)
  grooming(driver)
  run_horse_after_grooming(driver, horse)
  sleeping(driver)
  feeding(driver, feed, skip_feeding=skip_feeding)
  run_horse_extra(driver, horse)


def get_group(horse):
  """The DivineGroup of a divines.json horse, or None for an ordinary horse."""
  if not horse:
    return None
  group = DIVINE_GROUPS.get(horse["group"])
  if group is None:
    logger.warning("Tuntematon ryhmä %r: hoidetaan tavallisesti", horse["group"])
    return DivineGroup()
  return group


def do_divine_action(driver, group):
  if group.action:
    group.action(driver)
  if group.reward:
    claimed = group.reward(driver)

    if claimed:
      close_popup_if_present(driver)


def randomNumberOfHorses():
  horse = random.randint(18, 170)
  return horse


def check_break(break_after, is_it_break):
  if is_it_break == break_after:
    logger.info("tauko 5-50 sekuntia")
    random_wait()
    break_after = randomNumberOfHorses()
    return break_after
  else:
    return break_after


def get_horse_name(driver):
  horse_name = driver.find_element(By.CSS_SELECTOR, "h1.horse-name a").text
  return horse_name


def get_divine_type(horse_name):
  return DIVINES.get(horse_name)


def handle_random_ufo(driver):
  try:
    # Odotetaan hetki ilmestyykö UFO
    ufo = WebDriverWait(driver, 2).until(
      EC.presence_of_element_located((By.CSS_SELECTOR, ".ufo--moving_classic-ufo"))
    )

    logger.info("Random UFO löytyi.")

    driver.execute_script("arguments[0].click();", ufo)
    logger.info("UFO klikattu. Odotetaan popupia.")

    # Odotetaan että popup ilmestyy
    WebDriverWait(driver, 3).until(EC.visibility_of_element_located((By.ID, "ufoBoxPopup")))
    logger.info("UFO-popup löytyi. Suljetaan.")

    # Suljetaan popup ruksista
    driver.execute_script("""
      const btn = document.querySelector("#ufoBoxPopup .popupview__close");
      if (btn) btn.click();
    """)
    logger.info("Popupin sulkemista odotetaan.")

    WebDriverWait(driver, 3).until(EC.invisibility_of_element_located((By.ID, "ufoBoxPopup")))

    logger.info("Random UFO käsitelty.")

  except TimeoutException:
    # UFOa ei tullut, jatketaan normaalisti
    pass
  except Exception as e:
    logger.warning(f"Random UFO epäonnistui: {e}")