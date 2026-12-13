import logging
from actions.care.care_actions import (
  equip_classic_gear,
  feeding,
  give_carrot,
  give_mash,
  give_water,
  grooming,
  stroke,
)
from actions.care.care_utils import change_specialization
from actions.care.center import change_to_mountain_stable, change_to_own_stable
from utils.random_time import short_sleep as sleep

from ..competitions.competitions import (
  cross_competition,
  dressage_competition,
  jumping_competition,
)
from ..training.training import (
  beach_walk,
  forest_walk,
  mountain_walk,
  select_auto_training,
)
from .blup_utils import age_up, get_blup_days, get_horse_age, get_new_foal_id

logger = logging.getLogger(__name__)


# Tasks that take only the driver
SIMPLE_TASKS = {
    "metsä": forest_walk,
    "vuori": mountain_walk,
    "ranta": beach_walk,
    "tallinvaihto": change_to_mountain_stable,
    "varusteet": equip_classic_gear,
    "lajinvaihto": change_specialization,
    "silitä": stroke,
    "ape": give_mash,
}

# Tasks that also need the owner of the reserved stable (blup.own_stable_owner in the config)
OWNER_TASKS = {
    "metsätalli": change_to_own_stable,
}

# Auto-training tasks: the task name is also the training type
TRAINING_TASKS = {"koulu", "laukka", "este", "ravi", "nopeus", "kestävyys"}

# Competitions are written as "<name> <amount>", e.g. "estekisat 3"
COMPETITION_TASKS = {
    "estekisat": jumping_competition,
    "koulukisat": dressage_competition,
    "maastokisat": cross_competition,
}

# Competitions that have to be filled in by hand
MANUAL_TASKS = {"RAVIKISAT", "MAASTOKISAT"}
BLUP_END_AGE = "10y0m"

def is_known_task(task):
  name = task.split()[0]
  return (
    name in SIMPLE_TASKS
    or name in OWNER_TASKS
    or name in TRAINING_TASKS
    or name in COMPETITION_TASKS
    or name in MANUAL_TASKS
  )


def run_task(driver, task, owner=None):
  name, *args = task.split()

  if name in SIMPLE_TASKS:
    SIMPLE_TASKS[name](driver)
  elif name in OWNER_TASKS:
    if not owner:
      raise ValueError(
        f"Tehtävä '{task}' tarvitsee tallin omistajan nimen: "
        "lisää own_stable_owner configin blup-osioon."
      )
    OWNER_TASKS[name](driver, owner)
  elif name in TRAINING_TASKS:
    select_auto_training(driver, name)
  elif name in COMPETITION_TASKS:
    COMPETITION_TASKS[name](driver, int(args[0]))
  elif name in MANUAL_TASKS:
    input("Täytä kisat käsin ja paina Enter jatkaaksesi...")
  else:
    raise ValueError(f"Tuntematon BLUP-tehtävä: {task}")

def run_blup(driver, amount, start_horse_id, feed, owner):
  horse_id = start_horse_id
  amount = int(amount)
  driver.get("https://www.howrse.fi/elevage/chevaux/")
  sleep()
  driver.get(f"https://www.howrse.fi/elevage/chevaux/cheval?id={horse_id}")

  for i in range(amount):

    logger.info(f"=== BLUP {i + 1}/{amount} ===")
    logger.info(f"Hevonen: {horse_id}")

    blup_horse(driver, horse_id, feed, owner)

    logger.info(f"Hevonen {horse_id} BLUPATTU!")

    breed_horse(driver, horse_id)

    horse_id = get_new_foal_id(driver)

    logger.info(f"Seuraava BLUP-hevonen: {horse_id}")

def breed_horse(driver, horse_id):
  input("Astuta ja saa uusi bluppi, mene uuden blupin sivuille ja ikäännytä 1v6kk. Sitten paina enter")

def prepare_foal(driver):

  while True:

    age = get_horse_age(driver)

    logger.info(f"Varsan ikä: {age}")

    if age == "0y6m":
      logger.info("Varsan alkuvaihe valmis.")
      return

    if age not in ["foal", "0y2m", "0y4m"]:
      return

    grooming(driver)
    age_up(driver)

def blup_horse(driver, horse_id, feed, owner):
  prepare_foal(driver)
  while True:
    age = get_horse_age(driver) 
    
    blup_days = get_blup_days(driver)

    if age == BLUP_END_AGE:
      logger.info("Hevonen saavutti 10 vuoden iän.")
      breed_horse(driver, horse_id)
      return

    if age not in blup_days:
      logger.info(f"Ikää {age} ei löydy BLUP_DAYS-listasta.")
      return    

    blup_day(driver, blup_days, feed, owner)

def blup_day(driver, blup_days, feed, owner):
  age = get_horse_age(driver) 

  if age not in blup_days:
    logger.info(f"Ikää {age} ei löydy BLUP_DAYS-listasta.")
    return

  # Hoito tehdään aina ensimmäisenä
  grooming(driver)
  give_carrot(driver)

  # Päivän tehtävät oikeassa järjestyksessä
  for task in blup_days[age]:
    logger.info(f"Tehdään: {task}")

    run_task(driver, task, owner)
  give_water(driver)
  feeding(driver, feed=feed)
  sleep()

  # Päivä loppuun
  age_up(driver)