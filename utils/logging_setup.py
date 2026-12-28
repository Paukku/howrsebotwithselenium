"""Logging setup and error screenshots (target: utils/logging_setup.py)."""

import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from selenium.common.exceptions import WebDriverException

LOG_DIR = Path("logs")
LOG_FILE = "howrsebot.log"

logger = logging.getLogger(__name__)


def setup_logging(verbose=False, log_dir=LOG_DIR):
  """Log to the console and to a file.

  The console shows INFO and above (DEBUG as well when verbose is set). The file
  logs/howrsebot.log always gets everything down to DEBUG, so a long run can be
  investigated afterwards. The file is rotated, so it never grows without limit.
  Calling this again replaces the handlers instead of doubling the output.
  """
  log_dir = Path(log_dir)
  log_dir.mkdir(parents=True, exist_ok=True)

  root = logging.getLogger()
  root.setLevel(logging.DEBUG)
  for handler in [h for h in root.handlers if getattr(h, "howrsebot", False)]:
    root.removeHandler(handler)
    handler.close()

  console = logging.StreamHandler()
  console.setLevel(logging.DEBUG if verbose else logging.INFO)
  console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))

  file = RotatingFileHandler(
    log_dir / LOG_FILE, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
  )
  file.setLevel(logging.DEBUG)
  file.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))

  for handler in (console, file):
    handler.howrsebot = True  # marks our handlers, so that they can be replaced
    root.addHandler(handler)

  # Selenium and urllib3 are very talkative at DEBUG level
  for name in ("selenium", "urllib3"):
    logging.getLogger(name).setLevel(logging.WARNING)


def save_screenshot(driver, log_dir=LOG_DIR):
  """Save a screenshot of the page into the log folder.

  Returns the path, or None if the screenshot could not be saved.
  """
  path = Path(log_dir) / f"error_{datetime.now():%Y%m%d_%H%M%S}.png"
  try:
    path.parent.mkdir(parents=True, exist_ok=True)
    driver.save_screenshot(str(path))
  except (WebDriverException, OSError):
    logger.warning("Kuvakaappausta ei voitu tallentaa", exc_info=True)
    return None
  logger.info("Kuvakaappaus tallennettu: %s", path)
  return path
