import logging
import re

from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from utils.random_time import sleep
from utils.waits import click_when_ready, try_click

logger = logging.getLogger(__name__)



def click_button_by_id(driver, button_id, timeout=3):
  """Click a button that may legitimately be missing, for example when the action is done.

  Returns True if the button was clicked and False if it did not become clickable in
  time. Any other error is not hidden. Use click_required_button_by_id for a button
  that has to be there.
  """
  clicked = try_click(driver, (By.ID, button_id), timeout=timeout, use_js=True)
  if not clicked:
    logger.warning(f"Painiketta ei voitu klikata: {button_id}")
  return clicked

def click_required_button_by_id(driver, button_id, timeout=3):
  """Click a button that has to be there. Raises TimeoutException naming the button."""
  try:
    click_when_ready(driver, (By.ID, button_id), timeout=timeout, use_js=True)
  except TimeoutException as error:
    raise TimeoutException(
      f"Painike {button_id!r} ei tullut klikattavaksi {timeout} sekunnissa"
    ) from error

def change_specialization(driver):
  """Change the horse's specialisation to western. Every step has to work."""
  # 1. Open the action menu
  click_when_ready(driver, (By.CSS_SELECTOR, "div.options-button button"))

  # 2. Open "Muokkaa profiilia"
  if not click_link_by_text(driver, "Muokkaa profiilia"):
    raise RuntimeError("Linkkiä 'Muokkaa profiilia' ei löytynyt: lajinvaihto ei onnistu")

  # 3. Choose western riding
  click_required_button_by_id(driver, "horseNameRespecialisationWestern")

  # 4. Confirm the change
  click_when_ready(driver, (By.CSS_SELECTOR, "#horseName button[type='submit']"))

def click_button_by_text(driver, text):
  try:
    button = driver.find_element(
      By.XPATH,
      f"//button[.//span[contains(normalize-space(), '{text}')]]"
    )

    driver.execute_script("arguments[0].click();", button)
    sleep()
    return True

  except NoSuchElementException:
    return False

def click_link_by_text(driver, text, timeout=3):
    locator = (By.XPATH, f"//a[contains(normalize-space(), '{text}')]")
    return try_click(driver, locator, timeout=timeout, use_js=True)

def click_if_enabled(driver, button_id):
  """Click the button unless it is missing or marked as disabled."""
  buttons = driver.find_elements(By.ID, button_id)
  if not buttons:
    return False

  button = buttons[0]
  # The page marks disabled buttons with a CSS class, not the disabled attribute
  if "action-disabled" in (button.get_attribute("class") or ""):
    return False

  driver.execute_script("arguments[0].click();", button)
  sleep()
  return True

def set_automates(driver, automate, enabled):
  title = driver.find_element(By.ID, f"{automate}-head-title")

  button = title.find_element(
    By.CSS_SELECTOR,
    "a.widget-action.config.vip"
  )

  is_enabled = "on" in button.get_attribute("class").split()

  if is_enabled == enabled:
    return

  button.click()
  sleep()

def get_energy(driver):
  energy = driver.find_element(By.ID, "energie").text
  return int(energy)

AGE_CELL = (By.XPATH, "//strong[text()='Ikä:']/parent::td")


def parse_age(text):
  """'1 vuosi 6 kuukautta' -> '1y6m', '6 kuukautta' -> '0y6m', 'muutama tunti' -> 'foal'."""
  if "muutama tunti" in text:
    return "foal"
  years = re.search(r"(\d+)\s+vu(?:osi|otta)", text)
  months = re.search(r"(\d+)\s+kuukau(?:si|tta)", text)
  if not (years or months):
    raise ValueError(f"Ikää ei voitu lukea: {text}")
  return f"{int(years[1]) if years else 0}y{int(months[1]) if months else 0}m"

def get_horse_age(driver):
  cell = WebDriverWait(driver, 10).until(EC.visibility_of_element_located(AGE_CELL))
  return parse_age(cell.text)

def reload_horse_page(driver):
  """Reload the page and wait until the horse's page is ready again."""
  driver.refresh()
  get_horse_age(driver)