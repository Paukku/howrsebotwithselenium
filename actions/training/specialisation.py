"""Making a training horse western (target: actions/training/specialisation.py).

The bot never asks anything. A situation it cannot handle is logged as a warning, and the
horse is just not used for competitions (only the daily task is done for it).
"""

import logging

from selenium.common.exceptions import TimeoutException

from actions.care.care_actions import (
    equip_classic_gear,
    equip_western_gear,
    get_specialization,
    specialise_western,
)
from actions.care.care_utils import change_specialization, get_horse_age
from actions.training.specialisation_plan import (
    Step,
    classify_gear,
    describe_gear,
    next_step,
)
from actions.training.state_readers import get_stable_gear_items, is_equipped

logger = logging.getLogger(__name__)

# A route needs at most three steps. The limit is a safety net: a bug must never make the
# bot click in a loop in the live game.
MAX_STEPS = 6

AUTOMATED = {
    Step.EQUIP_CLASSIC: equip_classic_gear,
    Step.CHANGE_TO_WESTERN: change_specialization,
    Step.SPECIALISE_WESTERN: specialise_western,
    Step.EQUIP_WESTERN: equip_western_gear,
}


def reload_horse_page(driver):
    """Reload so that the page shows the new specialisation and gear."""
    driver.refresh()
    get_horse_age(driver)  # waits until the page is ready


def make_western(driver):
    """Make the horse western with its gear on, one step at a time.

    The state is read again after every step. Returns True when the horse is ready to
    compete, and False when it should not compete (then only the task is done).

    A situation that comes up a second time stops the loop, and so does the step limit.
    """
    seen = set()
    for _ in range(MAX_STEPS):
        specialization = get_specialization(driver)
        equipped = is_equipped(driver)
        items = get_stable_gear_items(driver)
        gear = classify_gear(items)
        situation = (specialization, equipped, gear)
        decision = next_step(specialization, equipped, gear)

        if decision.ready:
            return True

        if decision.question:
            logger.warning(
                "Epäselvä tilanne, hevonen ei kisaa: %s (erikoistuminen: %s, varusteet päällä: %s, "
                "tallin varusteet: %s)",
                decision.question,
                specialization or "ei ole",
                "kyllä" if equipped else "ei",
                describe_gear(items),
            )
            return False

        if situation in seen:
            logger.warning("Askel %s ei muuttanut tilannetta: hevonen ei kisaa", decision.step.value)
            return False
        seen.add(situation)

        action = AUTOMATED.get(decision.step)
        if action is None:
            logger.warning(
                "Askelta %s ei ole vielä automatisoitu: hevonen ei kisaa", decision.step.value
            )
            return False

        logger.info("Länkkäerikoistuminen: %s", decision.step.value)
        try:
            action(driver)
        except (TimeoutException, RuntimeError):
            # The page was not as expected. One horse is not worth stopping the whole run for.
            logger.error(
                "Askel %s epäonnistui: hevonen ei kisaa", decision.step.value, exc_info=True
            )
            return False
        reload_horse_page(driver)

    logger.warning("Erikoistuminen ei valmistunut %d askeleessa: hevonen ei kisaa", MAX_STEPS)
    return False
