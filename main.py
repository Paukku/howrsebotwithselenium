import argparse
import json
import logging
import sys

from actions.blup.blup import run_blup
from actions.care.care import take_care_horses
from actions.training.train_horses import run_training
from login import log_in
from utils.logging_setup import save_screenshot, setup_logging
from utils.random_time import sleep

logger = logging.getLogger(__name__)

def load_config(path):
  try:
    with open(path, encoding="utf-8") as f:
      return json.load(f)
  except FileNotFoundError:
    raise SystemExit(
      f"Config file not found: {path}. "
      "Copy config.example.json to config.json first."
    )
  except json.JSONDecodeError as e:
    raise SystemExit(f"Invalid JSON in {path}: {e}")


def run_blup_task(driver, config):
  blup = config["blup"]
  run_blup(driver,blup["amount"],
    blup["horse_id"], 
    blup["feeding"], 
    blup["own_stable_owner"])


def run_care_task(driver, config):
  for account in config["accounts"]:
    logger.info("Hoidetaan tilin hevoset: %s", account["name"])
    feeding = account.get("feeding")
    for horse in account["horses"]:
      take_care_horses(
        driver,
        feeding,
        horse,
        owner=account["owner"],
        skip_feeding=horse.get("skip_feeding", False),
        fallback=account.get("fallback_stable"),
        wind_stable_max_price=account.get("wind_stable_max_price"),
      )

def run_quick_care_task(driver, config):
  quick_care = config["quick_care"]
  take_care_horses(
      driver,
      quick_care.get("feeding"),
      {"id": quick_care["horse_id"], "amount": quick_care["amount"]},
      owner=quick_care["owner"],
      skip_feeding=quick_care.get("skip_feeding", False),
      fallback=quick_care.get("fallback_stable"),
      wind_stable_max_price=quick_care.get("wind_stable_max_price"),
    )
        


def run_training_task(driver, config):
  training = config["training"]
  run_training(
    driver,
    training["amount"],
    training["horse_id"],
    training.get("feeding"),
    training["done_stable"],
    training["stable_max_price"],
  )

def run_testing_task(driver, config):
  testing = config["testing"]
  driver.get("https://www.howrse.fi/elevage/chevaux/")
  sleep()
  
  driver.get(f"https://www.howrse.fi/elevage/chevaux/cheval?id={testing['horse_id']}")
  run_training(driver)


# Order matters: tasks always run in this order
TASKS = {
  "care": run_care_task,
  "blup": run_blup_task,
  "training": run_training_task,
  "testing": run_testing_task,
  "quick_care": run_quick_care_task,
}


def is_enabled(config, task):
  if task == "care":
    return bool(config.get("accounts"))
  return config.get(task, {}).get("enabled", False)


def parse_args(argv=None):
  parser = argparse.ArgumentParser(description="Howrse browser automation bot.")
  parser.add_argument(
    "-t",
    "--task",
    nargs="+",
    choices=list(TASKS),
    help="tasks to run (default: every task enabled in the config)",
  )
  parser.add_argument(
    "-c", "--config", default="config.json", help="path to the config file"
  )
  parser.add_argument(
      "-v", "--verbose", action="store_true", help="show debug messages on the console"
  )
  return parser.parse_args(argv)


def main(argv=None):
  args = parse_args(argv)
  config = load_config(args.config)
  setup_logging(verbose=args.verbose)

  if args.task:
    tasks = [t for t in TASKS if t in args.task]
  else:
    tasks = [t for t in TASKS if is_enabled(config, t)]

  if not tasks:
    logger.warning("No tasks to run. Enable tasks in the config or use --task.")
    return 0
  
  logger.info("=== Ajo alkaa: %s ===", ", ".join(tasks))

  driver = log_in()
  try:
    for name in tasks:
      logger.info("Tehtävä alkaa: %s", name)
      TASKS[name](driver, config)
      logger.info("Tehtävä valmis: %s", name)
  except KeyboardInterrupt:
    logger.warning("Ajo keskeytettiin")
    raise
  except Exception:
    logger.exception("Tehtävä epäonnistui")
    save_screenshot(driver)
    raise
  finally:
    driver.quit()
  return 0


if __name__ == "__main__":
  sys.exit(main())