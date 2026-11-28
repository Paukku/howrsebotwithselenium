"""The COMPETE action (target: actions/training/compete.py)."""

from actions.care.care_actions import do_task, equip_classic_gear, get_specialization
from actions.competitions.competitions import competition
from actions.care.care_utils import get_horse_age
from actions.training.horse_decision import choose_competition
from actions.training.state_readers import (
    can_compete_for_skills,
    get_competition_gains,
    get_stable_gear_style,
    is_equipped,
)

COMPETITIONS_PER_HORSE = 5


def run_compete(driver, times=COMPETITIONS_PER_HORSE):
    """Prepare the horse, then compete if that gives skill points, otherwise do the task."""
    if prepare_for_competitions(driver) and can_compete_for_skills(driver):
        compete(driver, times)
    else:
        do_task(driver)


def prepare_for_competitions(driver):
    """Specialise and equip the horse when needed.

    Returns False if the horse cannot be prepared (only classic is supported).
    """
    specialization = get_specialization(driver)

    if specialization == "western":
        print("Länsierikoistunutta hevosta ei vielä tueta.")
        return False

    if specialization == "classic" and is_equipped(driver):
        return True

    # Not specialised yet, or specialised but without gear
    if get_stable_gear_style(driver) != "classic":
        print("Tallin varusteita ei tunnistettu klassisiksi: ohitetaan.")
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
    best = choose_competition(get_competition_gains(driver))
    if best is None:
        return 0

    done = competition(driver, times, [f"a.competition-{best}"], best, max_wait=10)
    print(f"Kisoja tehty {done}/{times} ({best})")
    return done