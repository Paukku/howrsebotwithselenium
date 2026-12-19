import logging
from collections import Counter
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from utils.items import has_item
from utils.random_time import sleep, task_sleep
from utils.waits import click_when_ready, try_click

logger = logging.getLogger(__name__)


REGISTRATION_LINK = (By.CSS_SELECTOR, "a[href*='centreInscription']")
RESERVED_TAB = (By.CSS_SELECTOR, "#tab-box-reserve a")
OWNER_LINKS = (By.CSS_SELECTOR, "a[class*='usergroup_']")

# A row of the reserved list has one button per rental time, left to right. A button shows
# its price in equus, or "Vapaana" when the place is free. The prices (60, 200, 600, 1 200)
# are 20 equus a day.
DURATIONS = (3, 10, 30, 60)  # days

# The own stable is free and is always booked for this long
OWN_STABLE_DAYS = 60

class PlaceUnavailable(RuntimeError):
  """The owner has no place that can be booked: none is free, or none is within the price limit.

  This is the situation where another stable can be tried. Other problems, for example a
  page that does not look as expected, are plain RuntimeErrors.
  """

def owner_row(owner):
  """XPath of the rows of the reserved list that belong to the owner.

  Only the owner's name is matched. The link also has a class that depends on the
  owner's user group, and the name is enough to find the rows.
  """
  return f"//tr[.//a[normalize-space()='{owner}']]"


def check_stable_offer(owner, days, max_price):
  """Check what the bot is allowed to book. Raises ValueError for a bad setting."""
  if not owner:
    raise ValueError("Tallin omistajan nimi puuttuu: tarkista omistaja configista.")
  if days not in DURATIONS:
    raise ValueError(f"Päivien määrän pitää olla jokin näistä {DURATIONS}, nyt {days!r}.")
  if isinstance(max_price, bool) or not isinstance(max_price, int) or max_price < 0:
    raise ValueError(
      f"Enimmäishinnan (equusta) pitää olla kokonaisluku, vähintään 0, nyt {max_price!r}."
    )


def check_done_stable(done_stable, name="training.done_stable"):
  """Check the training.done_stable setting before a run starts."""
  missing = [key for key in ("owner", "days", "max_price") if key not in done_stable]
  if missing:
    raise ValueError(f"{name}: puuttuvat asetukset: {', '.join(missing)}")
  check_stable_offer(done_stable["owner"], done_stable["days"], done_stable["max_price"])
  budget = done_stable.get("budget")
  if budget is not None and (
    isinstance(budget, bool) or not isinstance(budget, int) or budget < 0
  ):
    raise ValueError(f"{name}.budget pitää olla kokonaisluku >= 0, nyt {budget!r}.")


def find_owner_rows(driver, owner, timeout=10):
  """Wait for the owner's rows in the reserved list. Raises TimeoutException if there are none."""
  return WebDriverWait(driver, timeout).until(
    lambda d: d.find_elements(By.XPATH, owner_row(owner)) or False
  )


def duration_buttons(row):
  """The buttons of a row that choose a rental time: they show a price or "Vapaana"."""
  buttons = []
  for button in row.find_elements(By.TAG_NAME, "button"):
    text = "".join(button.text.split())  # "1 200" -> "1200"
    if text == "Vapaana" or text.isdigit():
      buttons.append(button)
  return buttons


def price_of(button):
    text = "".join(button.text.split())
    return 0 if text == "Vapaana" else int(text)


def choose_place(rows, days, max_price):
  """Pick the button for the wanted number of days in the first row that has them all.

  Returns (button, price). Raises RuntimeError, without clicking anything, if the
  layout is not the expected one or the price is above max_price.
  """
  first_row_texts = None
  for row in rows:
    buttons = duration_buttons(row)
    texts = [button.text.strip() for button in buttons]
    if first_row_texts is None:
      first_row_texts = texts
    if len(buttons) != len(DURATIONS):
      continue

    prices = [price_of(button) for button in buttons]
    if prices != sorted(prices):
      raise RuntimeError(f"Hinnat eivät nouse kestojen mukana, joten en tiedä mikä painike on mikä: {texts}")

    price = prices[DURATIONS.index(days)]
    if price > max_price:
      raise PlaceUnavailable(
        f"{days} päivän paikka maksaa {price} equusta, enimmäishinta on {max_price}. "
        f"Painikkeet: {texts}"
      )
    return buttons[DURATIONS.index(days)], price

  raise PlaceUnavailable(
    f"Yhdessäkään rivissä ei ollut {len(DURATIONS)} kestopainiketta. "
    f"Ensimmäisen rivin painikkeet: {first_row_texts}"
  )


def describe_reserved_list(driver, owner):
  """What the reserved list shows, for the error message when no rows are found."""
  owners = Counter(link.text.strip() for link in driver.find_elements(*OWNER_LINKS))
  owner_links = driver.find_elements(By.XPATH, f"//a[normalize-space()='{owner}']")
  link_classes = Counter(link.get_attribute("class") for link in owner_links)
  rows = driver.find_elements(By.XPATH, owner_row(owner))
  buttons = Counter(
    button.text.strip() or "(tyhjä)"
    for row in rows
    for button in row.find_elements(By.TAG_NAME, "button")
  )
  return (
    f"Omistajat ja rivien määrä: {dict(owners)}. "
    f"Omistajan {owner!r} rivejä: {len(rows)}, linkin luokat: {dict(link_classes)}, "
    f"rivien painikkeet: {dict(buttons)}"
  )


def confirm_registered(driver, price):
  """After a paid booking, check that the horse is in a stable now."""
  try:
    WebDriverWait(driver, 10).until(lambda d: not d.find_elements(*REGISTRATION_LINK))
  except TimeoutException as error:
      raise RuntimeError(
        f"Maksullinen paikka ({price} equusta) klikattiin, mutta hevonen ei näytä päässeen "
        "talliin. Tarkista pelistä, onnistuiko varaus, ennen kuin ajat uudelleen."
      ) from error


def change_to_reserved_stable(driver, owner, days, max_price):
  """Register the horse in a reserved stable of the owner for the given number of days.

  The bot pays at most max_price equus for the place (0 means free places only) and
  stops with an error instead of clicking anything more expensive. Does nothing if the
  horse is already in a stable. Returns the price paid in equus.
  """
  check_stable_offer(owner, days, max_price)

  if not try_click(driver, REGISTRATION_LINK):
    logger.info("Hevonen on jo tallissa. Talliin laitto ohitetaan")
    return 0

  click_when_ready(driver, RESERVED_TAB)
  logger.info(
    "Haetaan varattua tallia: %r, %d päivää, enimmäishinta %d equusta", owner, days, max_price
  )

  try:
    rows = find_owner_rows(driver, owner)
  except TimeoutException as error:
    raise PlaceUnavailable(
      f"Omistajan {owner!r} rivejä ei löytynyt. {describe_reserved_list(driver, owner)}"
    ) from error

  button, price = choose_place(rows, days, max_price)
  logger.info("Valittu %d päivän paikka, hinta %d equusta", days, price)
  button.click()
  sleep()

  if price > 0:
    confirm_registered(driver, price)
  return price

def change_to_own_stable(driver, owner):
  """Register the horse in the owner's reserved stable. It is free and booked for 60 days."""
  return change_to_reserved_stable(driver, owner, days=OWN_STABLE_DAYS, max_price=0)

def change_to_own_stable_or_fallback(driver, owner, fallback):
  """The own stable first. If it has no place left, the fallback stable of the config.

  The own stable is free and booked for 60 days. The fallback is a stable setting like
  training.done_stable (owner, days, max_price): the bot books it only within those limits.
  Returns the price paid in equus. Raises PlaceUnavailable if neither has a place.
  """
  try:
    return change_to_own_stable(driver, owner)
  except PlaceUnavailable as error:
    logger.warning(
      "Oman tallin paikkoja ei ole jäljellä (%s): kokeillaan varatallia %r",
      error,
      fallback["owner"],
    )
  return change_to_reserved_stable(
    driver, fallback["owner"], fallback["days"], fallback["max_price"]
  )



# Used by the training flow: stable name from plan_horse -> (saved search, days column)
STABLE_SEARCHES = {
  "forest": ("varsat metsä 30pv", 8),
  "mountain": ("varsat vuoret 30pv", 8),
  "gear": ("varsat metsä 30pv", 8),  # both searches require the gear; forest chosen
}


def move_to_stable(driver, stable, *, done_stable):
  """Move the horse to the stable that plan_horse asked for. Returns the price paid in equus.

  done_stable is the training.done_stable setting: owner, days and max_price.
  """
  if stable == "done":  # a fully trained horse goes to the owner's reserved stable
    return change_to_reserved_stable(
      driver, done_stable["owner"], done_stable["days"], done_stable["max_price"]
    )
  search_name, days = STABLE_SEARCHES[stable]
  search_right_stable(driver, search_name, days)
  return 0

def center_automated(driver, owner, fallback):
  if(has_item(driver, "hypnosin peite")):
     pass
  else:
    try:
      change_to_own_stable_or_fallback(driver, owner, fallback)
      task_sleep()
    except WebDriverException:
      pass

def center_not_automated(driver):
  if(has_item(driver, "hypnosin peite")):
    pass
  else:
    try:
      driver.find_element(By.XPATH, "html/body/div[@id='container']/main/section/section/div[@id='console']/div[@id='sortable']/div[@id='col-left']/div[3]/div/div/div/div/div/div/div[@id='cheval-inscription']/a").click()
      task_sleep()
      driver.find_element(By.XPATH, "html/body/div[@id='container']/main/section/section/ul/li[@id='tab-box-reserve']/div/a").click()
      task_sleep()
      driver.find_element(By.XPATH, "html/body/div[@id='container']/main/section/section/div[@id='boxContent']/table/tbody/tr[3]/td[10]/button").click()
      task_sleep()
    except WebDriverException:
      pass

def change_to_mountain_stable(driver):
  cancel_current_stable(driver)
  search_right_stable(driver, "*bluppivuori klassinen", 6)

def select_right_stable(driver):
  forest_skills = forest_skills_left(driver)
  if forest_skills:
    search_right_stable(driver, "varsat metsä 30pv", 8)
  else:
    search_right_stable(driver, "varsat vuoret 30pv", 8)

# Help functions for stable management
def cancel_current_stable(driver):
  # 1. Peruuta nykyinen majoitus 
  driver.find_element( By.XPATH, "//button[.//span[normalize-space()='Peru majoitus']]" ).click() 
  # 2. Chromen oma vahvistusikkuna 
  alert = driver.switch_to.alert 
  alert.accept() 
  sleep()

def is_in_stable(driver):
  return not bool(driver.find_elements(
    By.CSS_SELECTOR,
    "a[href*='centreInscription']"
  ))

def open_registration(driver):
  driver.find_element(
    By.CSS_SELECTOR,
    "a[href*='centreInscription']"
  ).click()
  sleep()

def open_vip_search(driver):
  driver.find_element(By.CSS_SELECTOR, "div.select-vip").click()
  sleep()

def select_stable(driver, search_name):
  driver.find_element(
      By.XPATH,
      f"//span[contains(@class,'vip-search-label') and normalize-space()='{search_name}']"
  ).click()
  sleep()

def register_first_stable(driver, days):
    row = driver.find_element(
        By.XPATH,
        "//table[@id='table-0']/tbody/tr[1]"
    )

    cells = row.find_elements(By.TAG_NAME, "td")

    button = cells[days].find_element(By.TAG_NAME, "button")   # 30 pv sarake

    button.click()
    sleep()

def search_right_stable(driver, search_name, days):

  if is_in_stable(driver):
    return

  open_registration(driver)
  open_vip_search(driver)
  select_stable(driver, search_name)
  register_first_stable(driver, days)

def forest_skills_left(driver):
  forest_walk = driver.find_element(By.ID, "boutonBalade-foret")

  tooltip = forest_walk.get_attribute("data-tooltip")

  if "gains" in tooltip:
    return True
  else:
    return False