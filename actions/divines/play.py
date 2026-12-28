# Target: actions/care/play.py
"""Playing with a horse: the play tab, its slider and the care round of the toy divines.

The play tab opens with the "Leiki" button (boutonJouer). Its slider (#centerPlaySlider) has
one step per hour (data-number counts half hours: 2 = one hour). Steps the horse has no
energy for are marked `disabled`, but a step can be allowed that costs a little more than
the horse has, and then the page shows an error. So a refused play is retried shorter.
"""

import logging
import time
from dataclasses import dataclass

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By

from actions.care.care_utils import reload_horse_page
from utils.random_time import sleep
from utils.waits import click_when_ready

from ..care.care_actions import feeding, give_carrot, give_water, grooming, stroke
from ..care.care_utils import click_button_by_id, get_energy

logger = logging.getLogger(__name__)

PLAY_BUTTON_ID = "boutonJouer"
SLIDER_STEPS = (By.CSS_SELECTOR, "#centerPlaySlider li.slider-list")
# The "Vahvista" button that starts the play after the slider is set
PLAY_SUBMIT = (By.ID, "formCenterPlaySubmit")
# A play that is not allowed shows a red text in the play form itself (not a popup), for
# example "Et voi suorittaa kyseistä toimintoa, koska tamman on mentävä nukkumaan ..."
FORM_ERRORS = (By.CSS_SELECTOR, "#formCenterPlay .fieldErrorText")
# The energy one hour of play takes (a negative number such as -9.54), set by the page
ENERGY_PER_HOUR = (By.ID, "playEnergyPerHour")


@dataclass(frozen=True)
class Slider:
  """A form with a duration slider: the play form and the sleigh ride form work the same way."""

  name: str  # for the log
  open_button: str  # id of the button that shows the form
  steps: tuple  # locator of the slider steps
  submit: tuple  # locator of the confirm button
  errors: tuple  # locator of the red error text of the form


PLAY_SLIDER = Slider("Leikki", PLAY_BUTTON_ID, SLIDER_STEPS, PLAY_SUBMIT, FORM_ERRORS)
# The reindeer's sleigh ride: first "boutonBalade-traineau" shows the form
SLEIGH_SLIDER = Slider(
  "Rekiajelu",
  "boutonBalade-traineau",
  (By.CSS_SELECTOR, "#walktraineauSlider li.slider-list"),
  (By.ID, "walk-traineau-submit"),
  (By.CSS_SELECTOR, "#formbaladeTraineau .fieldErrorText"),
)
STEP_WAIT = 3  # seconds for the slider to show the chosen step as selected
PLAY_TRIES = 3  # how many refused plays are tried, longest first
ENERGY_WAIT = 5  # seconds for the energy figure to change after a play
FOAL_MIN_ENERGY = 20  # the last play of a foal leaves at least this much energy (%)


def step_classes(step):
  return (step.get_attribute("class") or "").split()


def enabled_steps(driver, at_most=None, slider=PLAY_SLIDER):
  """The numbers of the slider steps that are not disabled, longest first (0 left out)."""
  numbers = [
    step_number(s) for s in driver.find_elements(*slider.steps) if "disabled" not in step_classes(s)
  ]
  return sorted((n for n in numbers if n > 0 and (at_most is None or n <= at_most)), reverse=True)


def step_number(step):
  return int(step.get_attribute("data-number") or 0)


def choose_step(driver, number, slider=PLAY_SLIDER):
  """Click the step of the slider and wait until the slider shows it as selected."""
  for step in driver.find_elements(*slider.steps):
    if step_number(step) == number:
      driver.execute_script("arguments[0].click();", step)
      break
  else:
    return False

  end = time.monotonic() + STEP_WAIT
  while True:
    for step in driver.find_elements(*slider.steps):
      if step_number(step) == number and "selected" in step_classes(step):
        return True
    if time.monotonic() >= end:
      return False
    time.sleep(0.2)


def form_error(driver, slider=PLAY_SLIDER):
  """The text of the error shown in the form, or None if there is none."""
  for element in driver.find_elements(*slider.errors):
    text = (element.text or "").strip()
    if text and element.is_displayed():
      return text
  return None


def energy_per_hour(driver):
  """The energy (%) one hour of play costs, from the page. None if it cannot be read."""
  found = driver.find_elements(*ENERGY_PER_HOUR)
  try:
    return abs(float(found[0].get_attribute("value"))) if found else None
  except (TypeError, ValueError):
    return None


def try_slider(driver, number, slider=PLAY_SLIDER):
  """Choose the step and confirm the form.

  Returns True if the play went through (the energy dropped), False if it was started but
  refused, and None if the step was skipped without starting anything.

  The page shows a red error in the play form when a play is not allowed, for example when
  the mare would not get to sleep before midnight. It shows up at once for such a step, so
  the step is skipped without starting anything. The slider also lets through a play that
  costs a little more than the horse has (99.3 % energy, a play that costs 99.4 %): the
  error comes only after the confirm button, and the energy does not change.
  """
  if not choose_step(driver, number, slider):
    logger.warning("%s: liukuri ei valinnut askelta %d", slider.name, number)
    return None

  error = form_error(driver, slider)
  if error:
    logger.info("%s (%s h) ei ole sallittu: %s", slider.name, number / 2, error)
    return None

  before = get_energy(driver)
  try:
    click_when_ready(driver, slider.submit, use_js=True)
  except (TimeoutException, WebDriverException) as error:
    logger.warning("%s: aloitus epäonnistui: %s", slider.name, type(error).__name__)
    return False

  if wait_for_energy_change(driver, before) != before:
    return True

  logger.warning(
    "%s (%s h) ei mennyt läpi: %s",
    slider.name,
    number / 2,
    form_error(driver, slider) or "energia ei muuttunut",
  )
  return False


def run_slider(driver, slider, at_most=None):
  """Open the form and do the longest duration that goes through.

  at_most limits the step (2 = one hour). It can also be a function of the driver, which is
  called once the form is open (the play form shows the energy cost of an hour). Steps the
  form marks as not allowed are skipped for free. A step that is started but refused is
  retried with the next shorter one, at most PLAY_TRIES times.

  Returns the step that was done, or 0 if nothing could be done. A failure is logged and
  never raised. The open form would block the other actions when nothing was done, so the
  page is reloaded then.
  """
  if not click_button_by_id(driver, slider.open_button):
    logger.warning("%s: nappia %s ei löytynyt", slider.name, slider.open_button)
    return 0

  if callable(at_most):
    at_most = at_most(driver)

  refused = 0
  for number in enabled_steps(driver, at_most, slider):
    result = try_slider(driver, number, slider)
    if result:
      logger.info("%s tehty: %s tuntia", slider.name, number / 2)
      sleep()
      return number
    if result is False:
      refused += 1
      if refused >= PLAY_TRIES:
        break

  logger.info("%s: ei tehty", slider.name)
  try:
    reload_horse_page(driver)
  except (TimeoutException, WebDriverException) as error:
    logger.warning("Sivun lataus epäonnistui: %s", type(error).__name__)
  return 0


def play_longest(driver, at_most=None):
  """Play the longest play that goes through. See run_slider."""
  return run_slider(driver, PLAY_SLIDER, at_most)


def toy_care(driver, horse, feed):
  """Care round of a toy divine: groom, play, stroke twice, water, carrot, feed, play again.

  Both plays use all the energy the horse has. No competition and no daily task.
  """
  grooming(driver)
  play_longest(driver)
  stroke(driver)
  stroke(driver)
  give_water(driver)
  give_carrot(driver)
  feeding(driver, feed)
  play_longest(driver)


def wait_for_energy_change(driver, before, timeout=None):
  """The energy once it differs from `before`, or the unchanged figure after the wait."""
  end = time.monotonic() + (ENERGY_WAIT if timeout is None else timeout)
  while True:
    energy = get_energy(driver)
    if energy != before or time.monotonic() >= end:
      return energy
    time.sleep(0.2)


def hours_for_energy(energy, cost_per_hour, keep=FOAL_MIN_ENERGY):
  """How many whole hours of play leave at least `keep` % energy. 0 if unknown or none."""
  if cost_per_hour <= 0:
    return 0
  return max((energy - keep) // cost_per_hour, 0)


def last_play_limit(driver, measured_cost):
  """The longest step for the last play of a foal: it leaves FOAL_MIN_ENERGY % energy.

  The cost of an hour comes from the open play tab. If it cannot be read, the cost measured
  from the first play is used. 0 means no play: that also happens if neither is known.
  """
  cost = energy_per_hour(driver) or measured_cost
  if not cost or cost <= 0:
    logger.warning("Tunnin leikin energiakulua ei tiedetä: viimeistä leikkiä ei tehdä")
    return 0
  hours = int(hours_for_energy(get_energy(driver), cost))
  if hours < 1:
    logger.info("Energiaa ei ole leikkiin ilman että se jää alle %d %%", FOAL_MIN_ENERGY)
  return hours * 2


def foal_care(driver, horse, feed):
  """Care round of a foal.

  Play one hour, feed, play the longest play twice (the energy may drop below 20 %),
  stroke, water, carrot, and play once more so that at least 20 % energy is left.
  """
  energy_before = get_energy(driver)
  played = play_longest(driver, at_most=2)
  measured_cost = 0
  if played:
    measured_cost = (energy_before - wait_for_energy_change(driver, energy_before)) / (played / 2)

  feeding(driver, feed)
  play_longest(driver)
  play_longest(driver)
  stroke(driver)
  give_water(driver)
  give_carrot(driver)
  play_longest(driver, at_most=lambda d: last_play_limit(d, measured_cost))
