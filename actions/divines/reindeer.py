# Target: actions/divines/reindeer.py
"""The care round of the reindeer (group "Reindeer"): sleigh rides on the slider."""

import logging

from ..care.care_actions import feeding, give_carrot, give_mash, give_water, grooming, stroke
from ..care.care_utils import set_automates
from ..care.play import SLEIGH_SLIDER, run_slider

logger = logging.getLogger(__name__)

# The automation that would take its own rides while the reindeer are cared for by hand
AUTOMATE = "walk"
FIRST_RIDE = 4  # step 4 = 2 hours


class WalkAutomation:
  """Keeps the automation off while reindeer are cared for, and puts it back after them."""

  def __init__(self):
    self.turned_off = False

  def off(self, driver):
    if not self.turned_off:
      set_automates(driver, AUTOMATE, enabled=False)
      self.turned_off = True

  def restore(self, driver):
    """Turn the automation on again. Does nothing if it was not turned off here."""
    if self.turned_off:
      set_automates(driver, AUTOMATE, enabled=True)
      self.turned_off = False


WALK_AUTOMATION = WalkAutomation()


def sleigh_ride(driver, at_most=None):
  """Take the longest sleigh ride that goes through. Returns the step that was done, or 0."""
  return run_slider(driver, SLEIGH_SLIDER, at_most)


def reindeer_care(driver, horse, feed):
  """Groom, turn the automation off, a 2 h ride, feed with full oats, the longest ride,
  stroke twice, water, carrot, mash, and the longest ride again."""
  grooming(driver)
  WALK_AUTOMATION.off(driver)
  sleigh_ride(driver, at_most=FIRST_RIDE)
  feeding(driver, feed, full_oats=True)
  sleigh_ride(driver)
  stroke(driver)
  stroke(driver)
  give_water(driver)
  give_carrot(driver)
  give_mash(driver)
  sleigh_ride(driver)
