"""The COMPETE action (target: actions/training/compete.py)."""

import logging
from actions.care.care_actions import do_task, equip_classic_gear, get_specialization
from actions.competitions.competitions import competition
from actions.care.care_utils import get_horse_age
from actions.training.horse_decision import choose_competition
from actions.training.state_readers import (
    can_compete_for_skills,
    get_stable_gear_items,
    is_equipped,
    usable_competition_gains,
)

logger = logging.getLogger(__name__)


COMPETITIONS_PER_HORSE = 5


def run_compete(driver, times=COMPETITIONS_PER_HORSE):
    """Prepare the horse, then compete if that gives skill points, otherwise do the task.

    The task is also done when not a single entry went through, for example when Howrse
    says that no competition is active.
    """
    if prepare_for_competitions(driver) and can_compete_for_skills(driver):
        if compete(driver, times) == 0:
            do_task(driver)
    else:
        do_task(driver)


def prepare_for_competitions(driver):
    """Specialise and equip the horse when needed.

    A western horse is used as it is: its gear cannot be changed yet, so it competes
    only if it already has gear on. A horse that is not specialised is made classic.
    Returns False if the horse cannot be prepared.
    """
    specialization = get_specialization(driver)

    if specialization == "western":
        if is_equipped(driver):
            return True
        logger.warning("Länsihevosen varustamista ei vielä tueta: ohitetaan kisat.")
        return False

    if specialization == "classic" and is_equipped(driver):
        return True

    # Not specialised yet, or specialised but without gear
    if get_stable_gear_items(driver) != "classic":
        logger.info("Tallin varusteita ei tunnistettu klassisiksi: ohitetaan.")
        return False

    # Specialises to classic if that is still needed, then equips the stable's gear
    equip_classic_gear(driver)
    reload_horse_page(driver)
    return True


def reload_horse_page(driver):
    """Reload so that the page shows the new specialisation and gear."""
    driver.refresh()
    get_horse_age(driver)  # waits until the page is ready


def compete(driver, times):
    """Click the best quick competition up to `times` times. Returns how many were done."""
    best = choose_competition(usable_competition_gains(driver))
    if best is None:
        return 0

    done = competition(driver, times, [f"a.competition-{best}"], best, max_wait=10)
    logger.info(f"Kisoja tehty {done}/{times} ({best})")
    return done